"""Empty annotation packets and raw table drafts; never write MetricFacts or gold labels."""
import re
from industry_core.date_policy import instant, publication_available
from industry_core.run_context import canonical_bytes, digest_bytes


def extraction_packet(view, evaluation, *, blind=False):
    if evaluation['run_id'] != view.context.run_id or evaluation['corpus_sha256'] != view.manifest['artifacts']['processed/chunks.json']['sha256']:
        from industry_core.errors import IntegrityError
        raise IntegrityError('Annotation packet must bind the exact frozen sample')
    chunks = {c['chunk_id']: c for c in view.payload('processed/chunks.json')}
    records = []
    for row in evaluation['records']:
        source = row['source']
        item = {'sample_id': row['sentence_id'], 'sentence_id': row['sentence_id'], 'stratum': row['stratum'],
                'source': source, 'locator': chunks[source['chunk_id']]['locator'],
                'annotator_type': None, 'annotator_id': None, 'labeled_at': None,
                'gold_entities': None, 'gold_relations': None, 'gold_events': None, 'label_status': 'unlabeled'}
        if not blind:
            item['predictions_for_reference_only'] = {k: row[k] for k in ('predicted_entities', 'predicted_relations', 'predicted_events', 'unresolved')}
        records.append(item)
    return {'run_id': view.context.run_id, 'corpus_sha256': evaluation['corpus_sha256'],
            'sample_manifest_sha256': digest_bytes(canonical_bytes([{'id': r['sample_id'], 'source': r['source'], 'stratum': r['stratum']} for r in records])),
            'status': 'pending_human_labels', 'blind': blind, 'sampling': evaluation['sampling'],
            'sample_count': len(records), 'records': records}


def financial_drafts(view, catalog):
    sources = {(s['document_id'], s['document_version']): s for s in view.payload('processed/sources.json')}
    paragraphs = view.payload('processed/paragraphs.json')
    cutoff, drafts = instant(view.context.research_cutoff), []
    for table in view.payload('processed/tables.json'):
        source = sources[(table['document_id'], table['document_version'])]
        if source['date_precision'] == 'unknown' or source['published_at'] is None or publication_available(source['published_at'], source['date_precision']) > cutoff:
            continue
        rows = table.get('rows', [])
        table_paragraphs = [p for p in paragraphs if p.get('table_id') == table['table_id']
                            and (p['document_id'], p['document_version']) == (source['document_id'], source['document_version'])]
        for index, row in enumerate(rows):
            cells = list(row.values()) if isinstance(row, dict) else list(row)
            text = ' '.join(str(c or '') for c in cells)
            if not re.search(r'\d', text):
                continue
            codes = [code for code, meta in catalog.metrics.items() if meta['name'] in text]
            if not codes:
                continue
            record = {'document_id': source['document_id'], 'document_version': source['document_version'],
                      'source_sha256': source['sha256'], 'published_at': source['published_at'],
                      'company_ids': source['company_ids'], 'table_id': table['table_id'], 'row_index_1based': index + 1,
                      'locator': table.get('locator') or (table_paragraphs[min(index, len(table_paragraphs) - 1)]['locator'] if table_paragraphs else None),
                      'raw_cells': row, 'raw_header_context': rows[:min(index, 5)],
                      'metric_code_candidates': codes, 'content_period_start': table.get('content_period_start'),
                      'content_period_end': table.get('content_period_end'), 'quality_status': 'unverified',
                      'period': None, 'unit': None, 'currency': None, 'statement_scope': None, 'value': None,
                      'ambiguities': ['须逐格确认期间、币种、单位、口径与表格错位；公司报告期间不代表每个单元格期间'],
                      'reviewer_id': None, 'reviewed_at': None}
            record['draft_id'] = 'draft_' + digest_bytes(canonical_bytes(record))[:28]
            drafts.append(record)
    return {'run_id': view.context.run_id, 'status': 'raw_table_drafts_not_metric_facts', 'records': drafts,
            'records_created_in_financial_table': 0, 'verified_count': 0}
