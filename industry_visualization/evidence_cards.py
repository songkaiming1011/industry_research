"""Unified V2 evidence adapter and Streamlit cards. Legacy records require explicit source mapping."""
import streamlit as st


def locator_text(locator):
    pages = locator.get('physical_pages') or sorted({p['physical_page'] for p in locator.get('parts', ()) if 'physical_page' in p})
    if not pages and locator.get('physical_page_start') is not None:
        pages = list(range(locator['physical_page_start'], locator.get('physical_page_end', locator['physical_page_start']) + 1))
    if pages:
        return '物理页 ' + ', '.join(map(str, pages))
    parts = locator.get('parts') or [locator]
    labels = []
    for part in parts:
        if part.get('css_selector'):
            labels.append('段落 ' + part['css_selector'])
        elif part.get('row_start') is not None:
            labels.append(f'行 {part["row_start"]}–{part.get("row_end", part["row_start"])}')
    if not labels and locator.get('paragraph_ids'):
        labels = ['段落 ' + ', '.join(locator['paragraph_ids'])]
    return '; '.join(dict.fromkeys(labels)) or '定位尚未提供'


def adapt_evidence(record, *, run_id, cutoff, chunks, sources, check_status=None):
    """One boundary for canonical, graph/event, report and explicitly mapped legacy evidence."""
    from industry_core.date_policy import instant, require_available
    from industry_core.errors import InputError, IntegrityError
    from industry_core.schemas import CHECK_STATUSES, Evidence
    if isinstance(record, Evidence):
        record = record.to_dict()
    if record.get('run_id', run_id) != run_id:
        raise IntegrityError('Evidence belongs to a different run')
    chunk = chunks.get(record.get('chunk_id'))
    if chunk is None or chunk.get('run_id', run_id) != run_id:
        raise IntegrityError('Evidence chunk is absent from the selected run')
    source = sources.get((chunk['document_id'], chunk['document_version']))
    if source is None:
        raise IntegrityError('Evidence source version is absent from the selected run')
    require_available(chunk['available_at'], cutoff, published_at=source['published_at'], date_precision=source['date_precision'])
    if record.get('source_document') is not None:
        from industry_core.legacy_adapter import adapt_legacy_evidence
        from retrieval.search_engine import _ref
        record = adapt_legacy_evidence(record, run_id=run_id, source_ref=_ref(source, chunk)).to_dict()
    ref = record.get('source_ref') or {}
    if ref:
        for key, expected in [('document_id', chunk['document_id']), ('version', chunk['document_version']), ('published_at', source['published_at'])]:
            if ref.get(key) != expected:
                raise IntegrityError('Evidence source metadata was changed')
        if instant(ref['available_at']) != instant(chunk['available_at']):
            raise IntegrityError('Evidence availability was changed')
        if ref.get('source_url') != (source['original_url'] or source['source_url']):
            raise IntegrityError('Evidence source URL was changed')
    if record.get('document_id', chunk['document_id']) != chunk['document_id']:
        raise IntegrityError('Evidence document was changed')
    if record.get('document_version', chunk['document_version']) != chunk['document_version']:
        raise IntegrityError('Evidence document version was changed')
    text = record.get('text_or_value', record.get('quote', record.get('text', chunk['text'])))
    text = str(text)
    if not text.strip() or ' '.join(text.split()) not in ' '.join(chunk['text'].split()):
        raise IntegrityError('Evidence quote differs from the selected canonical chunk')
    locator = ref.get('locator') or record.get('locator') or chunk.get('locator') or {
        'type': chunk['locator_type'], 'paragraph_ids': chunk['paragraph_ids'],
        'physical_page_start': chunk.get('page_start'), 'physical_page_end': chunk.get('page_end')}
    from retrieval.search_engine import _ref
    expected = _ref(source, chunk).to_dict()['locator']
    if locator != expected and locator != chunk.get('locator'):
        original_parts = {p['paragraph_id']: p for p in (chunk.get('locator') or {}).get('parts', ())}
        parts = locator.get('parts', ())
        if not parts or any(p.get('paragraph_id') not in original_parts or
                            any(original_parts[p['paragraph_id']].get(k) != v for k, v in p.items()) for p in parts):
            raise IntegrityError('Evidence locator differs from the canonical chunk')
        if locator.get('physical_pages') is not None and locator['physical_pages'] != sorted({p['physical_page'] for p in parts if 'physical_page' in p}):
            raise IntegrityError('Evidence page summary differs from original blocks')
    score = (record.get('score_details') or {}).get('final_score', record.get('relevance'))
    status = check_status or record.get('verification_status', 'not_checked')
    if status not in CHECK_STATUSES:
        raise InputError('Unsupported evidence check status')
    return {'evidence_id': record.get('evidence_id', 'ev_' + chunk['chunk_id']), 'run_id': run_id, 'chunk_id': chunk['chunk_id'],
            'document_id': chunk['document_id'], 'version': chunk['document_version'], 'title': source['title'],
            'text': text, 'locator': locator, 'location': locator_text(locator), 'published_at': source['published_at'],
            'available_at': chunk['available_at'], 'source_url': source['original_url'] or source['source_url'],
            'relevance': score, 'verification_status': status}


def display_cards(records, *, run_id, cutoff, chunks, sources, statuses=None):
    labels = {'passed': '机器检查通过', 'failed': '检查失败', 'not_checked': '未检查', 'insufficient': '资料不足',
              'requires_review': '待人工确认', 'not_applicable': '不适用'}
    for record in records:
        item = record.to_dict() if hasattr(record, 'to_dict') else record
        card = adapt_evidence(item, run_id=run_id, cutoff=cutoff, chunks=chunks, sources=sources,
                              check_status=(statuses or {}).get(item.get('evidence_id')))
        with st.expander(f'{card["document_id"]} · {card["location"]}', expanded=True):
            st.text(card['text'])
            st.write(f'文档 ID：{card["document_id"]}；版本：{card["version"]}；定位：{card["location"]}')
            st.write(f'披露日期：{card["published_at"]}；可用时间：{card["available_at"]}')
            score = 'N/A（未参与检索）' if card['relevance'] is None else f'{card["relevance"]:.4f}'
            st.write(f'检索相关性：{score}；检查状态：{labels[card["verification_status"]]}')
            st.caption(f'证据 ID：{card["evidence_id"]}；chunk_id：{card["chunk_id"]}；run_id：{card["run_id"]}')
            st.text(card['source_url'])
            with st.expander('完整定位'):
                st.json(card['locator'])


class EvidenceCardDisplay:
    def __init__(self, **context):
        self.context = context

    def display_evidence_cards(self, evidences):
        display_cards(evidences, **self.context)

    def display_single_card(self, evidence, index=1):
        display_cards([evidence], **self.context)


if __name__ == "__main__":
    print("证据卡片模块已加载")
