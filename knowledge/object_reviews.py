"""Exact-input review of individual mapping occurrences and event candidates."""
from datetime import datetime
from industry_core.date_policy import SHANGHAI, instant
from industry_core.errors import InputError
from industry_core.run_context import canonical_bytes, digest_bytes, read_json
from industry_core.schemas import ReviewRecord
from industry_core.snapshot_store import atomic_json


def mapping_candidates(sentence, dictionary, source, chunk, issuer=None):
    from .entity_linker import find_mentions
    linked, unresolved = find_mentions(sentence['text'], dictionary, issuer_id=issuer)
    result = []
    for mention in [*linked, *unresolved]:
        if mention.get('method') == 'issuer_self_reference':
            continue
        entity = mention.get('entity_id') or mention['candidate_entity_id']
        row = {'object_kind': 'entity_mapping', 'sentence_id': sentence['sentence_id'], 'chunk_id': chunk['chunk_id'],
               'document_id': source.document_id, 'document_version': source.document_version, 'source_sha256': source.sha256,
               'dictionary_version': dictionary.version, 'dictionary_entry': dictionary.rows[entity],
               'text': sentence['text'], 'locator': chunk['locator'], 'entity_id': entity,
               'char_start': mention['char_start'], 'char_end': mention['char_end'], 'surface': mention['surface'],
               'program_status': 'linked' if 'entity_id' in mention else 'unresolved'}
        row['object_id'] = 'mapping_' + digest_bytes(canonical_bytes([source.document_id, source.document_version,
                            sentence['sentence_id'], row['char_start'], row['char_end'], entity]))[:28]
        result.append(row)
    return result


def event_candidates(events, evidence, chunks, sources):
    by_id = {e['evidence_id']: e for e in evidence}
    rows = []
    for event in events:
        value = event.to_dict() if hasattr(event, 'to_dict') else dict(event)
        value.pop('review_status', None)
        support = []
        for eid in value['evidence_ids']:
            entry = by_id[eid]
            source = sources[(entry['document_id'], entry['document_version'])]
            support.append({'evidence': {k: v for k, v in entry.items() if k != 'run_id'},
                            'locator': chunks[entry['chunk_id']]['locator'], 'source_sha256': source.sha256})
        rows.append({'object_kind': 'event', 'object_id': value['event_id'], 'event': value, 'support': support})
    return rows


def input_hash(row):
    return digest_bytes(canonical_bytes({k: v for k, v in row.items() if k not in {'review_status', 'applied_review_ids'}}))


def load_records(path):
    data = read_json(path)
    if data.get('schema_version') != '2.0.0':
        raise InputError('Unsupported review contract')
    records = [ReviewRecord.from_dict(r) for r in data.get('knowledge_review_records', [])]
    if len({r.review_record_id for r in records}) != len(records):
        raise InputError('Duplicate knowledge review record ID')
    for record in records:
        allowed = {'human_approved', 'rejected'} if record.reviewer_type == 'human' else {'model_supports', 'model_disputes'}
        if record.label not in allowed or not record.comment.strip() or not record.object_id or not record.review_record_id:
            raise InputError('Invalid knowledge review label or missing comment')
    return records


def apply_records(rows, records):
    result, log = [], []
    for row in rows:
        digest = input_hash(row)
        history = [r for r in records if r.object_id == row['object_id']]
        humans = sorted((r for r in history if r.reviewer_type == 'human'), key=lambda r: instant(r.reviewed_at, 'time'))
        if len(humans) > 1 and instant(humans[-1].reviewed_at, 'time') == instant(humans[-2].reviewed_at, 'time') and humans[-1] != humans[-2]:
            raise InputError('Conflicting knowledge reviews at the same time')
        latest = humans[-1] if humans else None
        matched = latest is not None and latest.input_hash == digest
        result.append({**row, 'review_status': latest.label if matched else 'candidate',
                       'applied_review_ids': [latest.review_record_id] if matched else []})
        log.append({'object_id': row['object_id'], 'input_hash': digest, 'status': result[-1]['review_status'],
                    'stale_review_ids': [r.review_record_id for r in humans if r.input_hash != digest],
                    'model_review_ids': [r.review_record_id for r in history if r.reviewer_type == 'model_review']})
    return result, log


def append_record(path, row, *, label, reviewer_type, reviewer_id, comment):
    allowed = {'human_approved', 'rejected'} if reviewer_type == 'human' else {'model_supports', 'model_disputes'}
    if reviewer_type not in {'human', 'model_review'} or label not in allowed or not comment.strip():
        raise InputError('A valid individual review and comment are required')
    load_records(path)
    data = read_json(path)
    stamp = datetime.now(SHANGHAI).isoformat()
    digest = input_hash(row)
    rid = 'review_' + digest_bytes(canonical_bytes([row['object_id'], digest, reviewer_id, stamp]))[:24]
    record = ReviewRecord(rid, row['object_id'], digest, label, reviewer_type, reviewer_id, comment, stamp)
    data['knowledge_review_records'] = [*data.get('knowledge_review_records', []), record.to_dict()]
    atomic_json(path, data)
    return record
