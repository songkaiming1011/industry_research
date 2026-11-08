"""V2 finance stage: catalogued, source-bound facts in; traceable comparisons out."""
from __future__ import annotations

from pathlib import Path

from industry_core.errors import GateError
from industry_core.run_context import file_hash, read_json, within
from industry_core.schemas import MetricFact, MetricRequest

from .calculations import CALCULATION_VERSION, Calculator, FactIndex, compare_companies
from .competitive_score import research_scores
from .metric_catalog import MetricCatalog

SCORE_CONFIG = Path(__file__).resolve().parents[1] / 'config/industry/research_score_v1.json'
CURRENCY = 'CNY'


def _payload(store, run_id, relative):
    return read_json(store._staging(run_id) / relative)['payload']


def finance_stage(context, config, store):
    root = config['data_root']
    if file_hash(within(root, config['metrics'])) != context.financial_data_hash:
        raise GateError('Financial data changed after RunContext creation')
    catalog_path = within(root, config['metric_catalog'])
    catalog = MetricCatalog.load(catalog_path)
    # Facts were source-bound (and downgraded to unverified) during ingest.
    facts = [MetricFact.from_dict(row) for row in _payload(store, context.run_id, 'processed/metrics.json')]
    binding = _payload(store, context.run_id, 'processed/metric_source_quality.json')
    for fact in facts:
        meta = catalog.metric(fact.metric_code)
        value, unit, currency, rule = catalog.normalize(fact.metric_code, fact.value_raw, fact.unit_raw, fact.currency_raw)
        if (fact.value_normalized, fact.unit_normalized, fact.currency_normalized) != (value, unit, currency):
            raise GateError(f'{fact.metric_id}: normalized value disagrees with catalog rule {rule}')
        if fact.value_type not in meta['value_types']:
            raise GateError(f'{fact.metric_id}: value type conflicts with catalog definition')
    calculator = Calculator(FactIndex(facts, catalog, cutoff=context.research_cutoff))
    scope = context.comparison_scope
    comparisons, common = [], []
    for period in context.report_periods:
        for code in catalog.first_batch():
            request = MetricRequest(company_ids=context.company_ids, metric_code=code, period=period, scope=scope,
                                    currency=CURRENCY if catalog.unit_system(code).get('requires_currency') else None)
            table = compare_companies(calculator, request)
            comparisons.append(table)
            if all(r['status'] == 'computed' for r in table['rows']):
                common.append({'metric_code': code, 'period': period})
            if not period.endswith('H1'):
                comparisons.append(compare_companies(calculator, request, transform='yoy'))
    score_config = read_json(SCORE_CONFIG)
    scores = [research_scores(calculator, score_config, company_ids=context.company_ids, period=p, scope=scope, currency=CURRENCY)
              for p in context.report_periods if not p.endswith('H1')]
    store.write_artifact(context.run_id, 'processed/metric_catalog.json', {**catalog.describe(), 'catalog_sha256': file_hash(catalog_path)}, artifact_type='metric_catalog')
    store.write_artifact(context.run_id, 'processed/financial_comparisons.json', {
        'calculation_version': CALCULATION_VERSION, 'scope': scope, 'currency': CURRENCY,
        'source_binding_status': binding['status'], 'skipped_at_cutoff': calculator.index.skipped, 'tables': comparisons,
    }, artifact_type='financial_comparisons')
    store.write_artifact(context.run_id, 'processed/research_scores.json', {
        'score_config_sha256': file_hash(SCORE_CONFIG), 'periods': scores,
    }, artifact_type='research_scores')
    common_codes = sorted({c['metric_code'] for c in common})
    status_counts = {}
    for table in comparisons:
        for row in table['rows']:
            status_counts[row['status']] = status_counts.get(row['status'], 0) + 1
    store.write_artifact(context.run_id, 'logs/finance_summary.json', {
        'catalog_version': catalog.version, 'calculation_version': CALCULATION_VERSION, 'facts': len(facts),
        'verified_facts': sum(f.quality_status == 'verified' for f in facts),
        'first_batch_metrics': catalog.first_batch(), 'common_comparable_metrics': common_codes,
        'common_comparable_cells': common, 'row_status_counts': dict(sorted(status_counts.items())),
        'ranked_scores': sum(s['ranking'] is not None for s in scores),
    }, artifact_type='finance_summary')
    minimum = _payload(store, context.run_id, 'logs/acceptance_config.json')['profiles'][context.acceptance_profile]['minimum_common_metrics']
    if len(common_codes) < minimum:
        raise GateError(f'Only {len(common_codes)} commonly comparable metrics; profile requires {minimum}')
    return {'status': 'succeeded'}
