"""Controlled counterexamples against the actual canonical Claim validator."""
from copy import deepcopy
from dataclasses import replace

from industry_core.schemas import Claim
from industry_core.run_context import canonical_bytes
from industry_reporting.claim_validator import ClaimValidator, CanonicalStore


def failure_injection(qa):
    store = qa.validator.store
    chunks = list(store.chunks.values())
    if not chunks:
        return {'records': [], 'rejection_rate': None, 'status': 'failed_no_canonical_chunks'}
    c = chunks[0]
    base = Claim(claim_id='injected_fixture', claim_type='text_fact', text=c['text'], run_id=store.run_id,
                 subject_ids=(), evidence_ids=('ev_' + c['chunk_id'],), metric_code=None, stated_value=None,
                 unit=None, currency=None, period=None, scope=None, formula_id=None, input_fact_ids=())
    records = []
    cases = [('missing_evidence', replace(base, evidence_ids=('ev_not_in_this_run',))),
             ('cross_run_claim', replace(base, run_id='another_fixture_run')),
             ('unbound_numeric_value', replace(base, text='999999999999999999999999999999999999 元')),
             ('unknown_relation', replace(base, claim_type='relation', evidence_ids=(), input_fact_ids=('forged_relation',))),
             ('unknown_metric', replace(base, claim_type='metric', metric_code='forged_metric', stated_value='999999',
                                         subject_ids=(qa.context.company_ids[0],), period=qa.context.report_periods[0],
                                         scope=qa.context.comparison_scope, unit='元', currency='CNY'))]
    for name, claim in cases:
        checked = qa.validator.validate(claim)
        records.append({'case_id': name, 'fixture_kind': 'synthetic_fixture', 'injected_claim_json': canonical_bytes(claim.to_dict()).decode('utf-8'),
                        'actual_json': canonical_bytes(checked.to_dict()).decode('utf-8'), 'check_status': checked.check_status,
                        'rejected': checked.check_status == 'failed'})
    future = deepcopy(c)
    future['available_at'] = '2099-01-01T23:59:59.999999+08:00'
    copied = CanonicalStore(run_id=store.run_id, cutoff=qa.context.research_cutoff, chunks=[future],
                            sources=list(store.sources.values()), calculator=store.calculator)
    checked = ClaimValidator(copied).validate(base)
    records.append({'case_id': 'future_evidence', 'fixture_kind': 'synthetic_fixture', 'injected_chunk': future,
                    'actual': checked.to_dict(), 'rejected': checked.check_status == 'failed'})
    checked_quote = qa.validator.check_quote('ev_' + c['chunk_id'], 'fabricated quote 999999999999999999999999')
    records.append({'case_id': 'fabricated_quote', 'fixture_kind': 'synthetic_fixture',
                    'actual': checked_quote, 'rejected': checked_quote['status'] == 'failed'})
    n = sum(r['rejected'] for r in records)
    return {'status': 'passed' if n == len(records) else 'failed', 'rejected': n, 'total': len(records),
            'rejection_rate': n / len(records), 'records': records}
