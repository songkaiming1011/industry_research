"""Controlled migration; absence and ambiguous dates are never guessed."""
from dataclasses import dataclass

from .date_policy import iso_instant
from .errors import InputError
from .schemas import Evidence, SourceRef, Contract, freeze


@dataclass(frozen=True)
class MigrationResult(Contract):
    payload: dict
    issues: tuple[str, ...]
    status: str = 'legacy_unverified'

    def __post_init__(self):
        object.__setattr__(self, 'payload', freeze(self.payload))


def migrate_legacy_as_of_date(record, *, meaning=None):
    if meaning not in {None, 'research_cutoff', 'report_period'}:
        raise InputError('Unknown explicit legacy date meaning')
    value = record.get('as_of_date')
    payload = {'legacy_as_of_date': value, 'research_cutoff': None, 'content_period_end': None, 'published_at': None}
    if value is None:
        return MigrationResult(payload, ('Legacy date is missing',))
    if meaning is None:
        return MigrationResult(payload, ('Legacy as_of_date meaning requires review',))
    if meaning == 'research_cutoff':
        payload['research_cutoff'] = iso_instant(value)
    else:
        iso_instant(value)
        payload['content_period_end'] = value
    return MigrationResult(payload, ('Disclosure date remains unverified',))


def adapt_legacy_evidence(record, *, run_id, source_ref):
    if not isinstance(source_ref, SourceRef) or source_ref.provenance_kind not in {'legacy_unverified', 'synthetic_fixture'}:
        raise InputError('Legacy evidence cannot be promoted to a verified original source')
    if record.get('source_document') != source_ref.document_id:
        raise InputError('Legacy source does not match the explicit source mapping')
    chunk_id = record.get('chunk_id')
    if not chunk_id or not record.get('text'):
        raise InputError('Legacy evidence is missing its ID/content')
    # confidence is an extraction/old-model field, not retrieval relevance.
    scores = {target: record[key] for key, target in [('bm25_score', 'bm25_raw'), ('vector_score', 'vector_raw'), ('score', 'final_score')] if key in record}
    return Evidence(
        evidence_id=chunk_id, evidence_kind='chunk', run_id=run_id,
        text_or_value=record['text'], source_ref=source_ref, score_details=scores,
        match_reason='Explicit legacy migration; authenticity remains unverified',
        verification_status='not_checked', chunk_id=chunk_id,
    )
