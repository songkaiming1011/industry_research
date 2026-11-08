"""Actual review records and their application to relation candidates.

A review binds to the exact candidate content via input_hash. If extraction
later changes the relation or its evidence, the old decision no longer applies
and the relation returns to candidate. Nothing here ever approves in bulk.
"""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime
import hashlib

from industry_core.date_policy import SHANGHAI, instant
from industry_core.errors import GateError, InputError
from industry_core.run_context import canonical_bytes, read_json
from industry_core.schemas import SCHEMA_VERSION, ReviewRecord
from industry_core.snapshot_store import atomic_json
from industry_core.state_policy import require_transition

REVIEW_LABELS = frozenset({'human_approved', 'rejected'})
MODEL_REVIEW_LABELS = frozenset({'model_supports', 'model_disputes'})


def review_input_hash(relation, evidence_rows):
    """Hash of what a reviewer actually saw: the relation and its evidence text."""
    payload = {
        'relation_type': relation.relation_type, 'subject_id': relation.subject_id,
        'object_id': relation.object_id, 'modality': relation.modality,
        'inference_kind': relation.inference_kind,
        'evidence': sorted((row['evidence_id'], row['document_id'], row['document_version'], row['text']) for row in evidence_rows),
    }
    return hashlib.sha256(canonical_bytes(payload)).hexdigest()


def load_review_records(path):
    data = read_json(path)
    if not isinstance(data, dict) or data.get('schema_version') != SCHEMA_VERSION:
        raise GateError('Review records have no supported V2 contract')
    records = []
    seen = set()
    for row in data.get('review_records', []):
        record = ReviewRecord.from_dict(row)
        if record.review_record_id in seen:
            raise InputError('Duplicate review record ID')
        seen.add(record.review_record_id)
        if record.reviewer_type == 'human' and record.label not in REVIEW_LABELS:
            raise InputError('Human review label must be human_approved or rejected')
        if record.reviewer_type == 'model_review' and record.label not in MODEL_REVIEW_LABELS:
            raise InputError('model_review can only support or dispute, never approve')
        records.append(record)
    return records


def apply_reviews(relations, evidence_by_relation, records):
    """Return (relations, application log). Model reviews never change status."""
    by_object = {}
    for record in records:
        by_object.setdefault(record.object_id, []).append(record)
    updated, log = [], []
    for relation in relations:
        current_hash = review_input_hash(relation, evidence_by_relation[relation.relation_id])
        history = sorted(by_object.get(relation.relation_id, []), key=lambda r: instant(r.reviewed_at, 'time'))
        human = [r for r in history if r.reviewer_type == 'human']
        matching = [r for r in human if r.input_hash == current_hash]
        stale = [r.review_record_id for r in human if r.input_hash != current_hash]
        model = [r.review_record_id for r in history if r.reviewer_type == 'model_review']
        status = relation.review_status
        record_ids = ()
        if matching:
            latest = matching[-1]
            require_transition('relation', relation.review_status, latest.label)
            status = latest.label
            record_ids = tuple(r.review_record_id for r in matching)
        updated.append(replace(relation, review_status=status, review_record_ids=record_ids))
        log.append({'relation_id': relation.relation_id, 'input_hash': current_hash, 'status': status, 'applied_review_ids': list(record_ids), 'stale_review_ids': stale, 'model_review_ids': model})
    unknown = sorted(set(by_object) - {r.relation_id for r in relations})
    return updated, log, unknown


def append_review(path, *, relation, evidence_rows, label, reviewer_type, reviewer_id, comment):
    """Record one decision for one relation. The caller is the actual reviewer."""
    if reviewer_type == 'human' and label not in REVIEW_LABELS:
        raise InputError('Unknown human review label')
    if reviewer_type == 'model_review' and label not in MODEL_REVIEW_LABELS:
        raise InputError('model_review cannot approve or reject')
    data = read_json(path)
    if data.get('schema_version') != SCHEMA_VERSION:
        raise GateError('Review records have no supported V2 contract')
    reviewed_at = datetime.now(SHANGHAI).isoformat()
    input_hash = review_input_hash(relation, evidence_rows)
    record_id = 'review_' + hashlib.sha256(canonical_bytes([relation.relation_id, input_hash, reviewer_id, reviewed_at])).hexdigest()[:24]
    record = ReviewRecord(record_id, relation.relation_id, input_hash, label, reviewer_type, reviewer_id, comment, reviewed_at)
    data['review_records'] = [*data.get('review_records', []), record.to_dict()]
    atomic_json(path, data)
    return record
