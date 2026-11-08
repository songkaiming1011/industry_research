"""R5 financial contracts (T09-T12). All values here are synthetic_fixture numbers, not company data."""
import json
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from industry_core.errors import InputError
from industry_core.schemas import MetricFact, MetricRequest
from industry_finance.calculations import Calculator, FactIndex, compare_companies, fact_period, parse_period
from industry_finance.competitive_score import CompetitiveScore, research_scores
from industry_finance.metric_calculator import MetricCalculator
from industry_finance.metric_catalog import MetricCatalog

ROOT = Path(__file__).resolve().parents[2]
CATALOG = MetricCatalog.load(ROOT / 'data/industry/financials/metric_catalog_v1.json')
SCORE_CONFIG = json.loads((ROOT / 'config/industry/research_score_v1.json').read_text(encoding='utf-8'))
CUTOFF = '2025-08-30'
QUARTERS = {1: ('01-01', '03-31'), 2: ('04-01', '06-30'), 3: ('07-01', '09-30'), 4: ('10-01', '12-31')}
CUMULATIVE = {1: ('quarter_cumulative', '03-31'), 2: ('half_year', '06-30'), 3: ('quarter_cumulative', '09-30'), 4: ('annual', '12-31')}
_counter = iter(range(10 ** 6))


def fact(company, code, value, *, year, quarter=None, cumulative=None, balance=None, unit=None, currency='CNY',
         scope='consolidated_group', segment='group', available=None, quality='unverified', value_type=None):
    meta = CATALOG.metric(code)
    if quarter is not None:
        start, end = (f'{year}-{d}' for d in QUARTERS[quarter])
        period_type, default_type = 'quarter', 'period_flow'
    elif balance is not None:
        start = end = f'{year}-{QUARTERS[balance][1]}'
        period_type, default_type = 'annual' if balance == 4 else ('half_year' if balance == 2 else 'quarter_cumulative'), 'point_balance'
    else:
        period_type, month_day = CUMULATIVE[cumulative]
        start, end = f'{year}-01-01', f'{year}-{month_day}'
        default_type = 'cumulative_flow' if cumulative != 4 else 'period_flow'
    if meta['unit_system'] in {'ratio', 'share'}:
        unit, currency, default_type = unit or 'ratio', None, 'ratio'
    unit = unit or '亿元'
    normalized, base_unit, normalized_currency, rule = CATALOG.normalize(code, value, unit, currency)
    return MetricFact(metric_id=f'fx_{next(_counter)}', company_id=company, metric_code=code, metric_name=meta['name'],
                      value_raw=value, unit_raw=unit, currency_raw=currency, value_normalized=normalized,
                      unit_normalized=base_unit, currency_normalized=normalized_currency, period_start=start, period_end=end,
                      period_type=period_type, value_type=value_type or default_type, statement_scope=scope,
                      business_segment=segment, accounting_basis='synthetic_fixture', published_at=available or f'{year + 1}-03-20',
                      available_at=available or f'{year + 1}-03-20', source_document_id='fixture_doc', source_document_version='v1',
                      source_locator={'type': 'csv', 'row_start': 2, 'column': 'value'}, quality_status=quality,
                      comparison_status='not_checked', normalization_rule_id=rule)


def calc(facts, cutoff=CUTOFF):
    return Calculator(FactIndex(facts, CATALOG, cutoff=cutoff))


PLAN_FIXTURE = [  # V2 R5 exit criterion: 2023Q1=100, 2023Q4=200, 2024Q1=110 (single quarters)
    fact('CATL', 'revenue', '100', year=2023, quarter=1, available='2023-04-20'),
    fact('CATL', 'revenue', '200', year=2023, quarter=4, available='2024-03-15'),
    fact('CATL', 'revenue', '110', year=2024, quarter=1, available='2024-04-20'),
]


# ---------- catalog / T09 ----------

def test_catalog_has_six_first_batch_metrics_with_explicit_definitions():
    assert set(CATALOG.first_batch()) == {'revenue', 'net_profit_parent', 'gross_margin', 'rd_expense', 'operating_cash_flow', 'debt_to_asset_ratio'}
    assert '归属于母公司' in CATALOG.metric('net_profit_parent')['definition']
    assert '研发投入' in CATALOG.metric('rd_expense')['definition']
    assert CATALOG.metric('gross_margin')['formula']['expression'] == '(revenue - operating_cost) / revenue'
    assert CATALOG.metric('debt_to_asset_ratio')['direction'] == 'lower_is_better'


def test_catalog_contains_no_values():
    data = json.loads((ROOT / 'data/industry/financials/metric_catalog_v1.json').read_text(encoding='utf-8'))
    assert all('value' not in row and 'value_raw' not in row for row in data['metrics'])


def test_units_are_separate_systems_and_amounts_need_currency():
    assert CATALOG.normalize('revenue', '1.5', '亿元', 'CNY')[:3] == (Decimal('150000000.0'), 'CNY', 'CNY')
    assert CATALOG.normalize('gross_margin', '25', '%', None)[:3] == (Decimal('0.25'), 'ratio', None)
    with pytest.raises(InputError):
        CATALOG.normalize('revenue', '1', '%', 'CNY')
    with pytest.raises(InputError):
        CATALOG.normalize('gross_margin', '25', '亿元', 'CNY')
    with pytest.raises(InputError):
        CATALOG.normalize('revenue', '1', '亿元', None)


def test_tolerance_follows_disclosed_precision():
    assert CATALOG.disclosure_tolerance('revenue', '4009.17', '亿元') == Decimal('500000')
    assert CATALOG.disclosure_tolerance('revenue', '4009', '亿元') == Decimal('50000000')


def test_catalog_rejects_formula_inputs_that_are_not_catalogued():
    data = json.loads((ROOT / 'data/industry/financials/metric_catalog_v1.json').read_text(encoding='utf-8'))
    data['metrics'][7]['formula']['numerator'] = 'not_a_metric'
    with pytest.raises(InputError):
        MetricCatalog(data)


def test_period_parsing_rejects_misaligned_periods():
    assert parse_period('2024Q1-Q3') == (2024, 'C3')
    assert parse_period('2025H1') == (2025, 'C2')
    bad = fact('CATL', 'revenue', '1', year=2024, cumulative=3)
    with pytest.raises(InputError):
        fact_period(MetricFact.from_dict({**bad.to_dict(), 'period_type': 'annual'}))
    with pytest.raises(InputError):
        fact_period(MetricFact.from_dict({**bad.to_dict(), 'period_start': '2024-04-01', 'period_type': 'quarter'}))


# ---------- T10 YoY ----------

def test_yoy_compares_same_period_last_year():
    result = calc(PLAN_FIXTURE).yoy('CATL', 'revenue', 'consolidated_group', '2024Q1')
    assert result['status'] == 'computed'
    assert Decimal(result['value']) == Decimal('0.1')
    assert result['base_period'] == '2023Q1'
    assert result['display'] == '10.00%'
    assert [i['period'] for i in result['inputs']] == ['2024Q1', '2023Q1']
    assert all(i['source_locator']['type'] == 'csv' for i in result['inputs'])
    assert result['inputs_verified'] is False


def test_yoy_never_mixes_annual_and_quarter():
    facts = [fact('CATL', 'revenue', '400', year=2023, cumulative=4), fact('CATL', 'revenue', '110', year=2024, quarter=1)]
    result = calc(facts).yoy('CATL', 'revenue', 'consolidated_group', '2024Q1')
    assert result['status'] == 'insufficient' and result['value'] is None
    assert calc(facts).yoy('CATL', 'revenue', 'consolidated_group', '2024')['status'] == 'insufficient'


@pytest.mark.parametrize('base, current, status', [('0', '50', 'undefined'), ('-20', '30', 'negative_base'), ('40', '-10', 'sign_reversal')])
def test_zero_negative_base_and_sign_reversal_report_change_only(base, current, status):
    facts = [fact('CATL', 'net_profit_parent', base, year=2023, cumulative=4), fact('CATL', 'net_profit_parent', current, year=2024, cumulative=4)]
    result = calc(facts).yoy('CATL', 'net_profit_parent', 'consolidated_group', '2024')
    assert result['status'] == status
    assert result['value'] is None
    assert Decimal(result['change']) == (Decimal(current) - Decimal(base)) * 100000000


def test_ratio_change_is_percentage_points_and_keeps_raw_ratios():
    facts = [fact('CATL', 'gross_margin', '0.22', year=2023, cumulative=4), fact('CATL', 'gross_margin', '0.25', year=2024, cumulative=4)]
    result = calc(facts).yoy('CATL', 'gross_margin', 'consolidated_group', '2024')
    assert result['unit'] == 'percentage_point' and Decimal(result['value']) == Decimal('3')
    assert (result['current_value'], result['base_value']) == ('0.25', '0.22')


def test_restatement_known_later_is_not_backfilled():
    original = fact('CATL', 'revenue', '100', year=2023, quarter=1, available='2023-04-20')
    restated = fact('CATL', 'revenue', '105', year=2023, quarter=1, available='2024-04-20')
    current = fact('CATL', 'revenue', '110', year=2024, quarter=1, available='2024-04-20')
    early = calc([original, restated], cutoff='2023-12-31').period_value('CATL', 'revenue', 'consolidated_group', '2023Q1')
    assert Decimal(early['value']) == Decimal('100') * 100000000
    late = calc([original, restated, current]).yoy('CATL', 'revenue', 'consolidated_group', '2024Q1')
    assert late['inputs'][1]['metric_id'] == restated.metric_id
    assert calc([original, restated]).period_value('CATL', 'revenue', 'consolidated_group', '2023Q1')['superseded_versions'] == [original.metric_id]


def test_conflicting_values_at_same_time_are_not_silently_picked():
    a = fact('CATL', 'revenue', '100', year=2023, quarter=1, available='2023-04-20')
    b = fact('CATL', 'revenue', '101', year=2023, quarter=1, available='2023-04-20')
    assert calc([a, b]).period_value('CATL', 'revenue', 'consolidated_group', '2023Q1')['status'] == 'conflict'


def test_fact_after_cutoff_is_invisible():
    late = fact('CATL', 'revenue', '110', year=2024, quarter=1, available='2025-09-01')
    calculator = calc([late])
    assert calculator.period_value('CATL', 'revenue', 'consolidated_group', '2024Q1')['status'] == 'insufficient'
    assert calculator.index.skipped == [{'metric_id': late.metric_id, 'reason': 'available_after_cutoff'}]


# ---------- T11 QoQ / single quarter ----------

def test_qoq_requires_adjacent_comparable_quarters():
    result = calc(PLAN_FIXTURE).qoq('CATL', 'revenue', 'consolidated_group', '2024Q1')
    assert result['status'] == 'computed' and result['base_period'] == '2023Q4'
    assert Decimal(result['value']) == Decimal('-0.45')
    gap = calc([PLAN_FIXTURE[0], PLAN_FIXTURE[2]]).qoq('CATL', 'revenue', 'consolidated_group', '2024Q1')
    assert gap['status'] == 'insufficient' and gap['value'] is None


def test_qoq_is_not_defined_for_annual_periods():
    assert calc(PLAN_FIXTURE).qoq('CATL', 'revenue', 'consolidated_group', '2024')['status'] == 'not_applicable'


def test_cumulative_to_single_quarter_and_q4_from_annual():
    facts = [fact('CATL', 'revenue', '100', year=2023, cumulative=1), fact('CATL', 'revenue', '230', year=2023, cumulative=2),
             fact('CATL', 'revenue', '380', year=2023, cumulative=3), fact('CATL', 'revenue', '580', year=2023, cumulative=4)]
    calculator = calc(facts)
    values = {q: calculator.single_quarter('CATL', 'revenue', 'consolidated_group', 2023, q) for q in (1, 2, 3, 4)}
    assert [Decimal(values[q]['value']) / 100000000 for q in (1, 2, 3, 4)] == [100, 130, 150, 200]
    assert values[4]['formula_id'] == 'annual_minus_q1_q3_cumulative' and values[4]['expression'] == '2023 - 2023Q1-Q3'
    assert len(values[4]['inputs']) == 2


def test_missing_q3_cumulative_does_not_guess_q4():
    facts = [fact('CATL', 'revenue', '230', year=2023, cumulative=2), fact('CATL', 'revenue', '580', year=2023, cumulative=4)]
    result = calc(facts).single_quarter('CATL', 'revenue', 'consolidated_group', 2023, 4)
    assert result['status'] == 'insufficient' and result['value'] is None
    assert '不能由年度值推算 Q4' in result['reason']


def test_balances_and_ratios_are_not_differenced():
    facts = [fact('CATL', 'total_liabilities', '600', year=2023, balance=3), fact('CATL', 'total_liabilities', '650', year=2023, balance=4),
             fact('CATL', 'debt_to_asset_ratio', '0.70', year=2023, cumulative=3), fact('CATL', 'debt_to_asset_ratio', '0.72', year=2023, cumulative=4)]
    calculator = calc(facts)
    balance = calculator.single_quarter('CATL', 'total_liabilities', 'consolidated_group', 2023, 4)
    assert Decimal(balance['value']) == Decimal('650') * 100000000 and balance['inputs'][0]['derivation'] == 'point_balance_at_quarter_end'
    ratio = calculator.single_quarter('CATL', 'debt_to_asset_ratio', 'consolidated_group', 2023, 4)
    assert ratio['status'] != 'computed' and ratio['value'] is None


def test_single_quarter_ratio_recomputed_from_quarter_inputs():
    facts = [fact('CATL', 'revenue', '100', year=2024, cumulative=1), fact('CATL', 'revenue', '250', year=2024, cumulative=2),
             fact('CATL', 'operating_cost', '80', year=2024, cumulative=1), fact('CATL', 'operating_cost', '190', year=2024, cumulative=2)]
    result = calc(facts).single_quarter('CATL', 'gross_margin', 'consolidated_group', 2024, 2)
    assert result['formula_id'] == 'gross_margin_v1' and Decimal(result['value']) == Decimal('0.2667')
    assert len(result['inputs']) == 4


def test_ratio_without_formula_is_not_differenced():
    facts = [fact('CATL', 'power_battery_installation_share', '0.40', year=2023, cumulative=3, scope='segment', segment='power_battery'),
             fact('CATL', 'power_battery_installation_share', '0.42', year=2023, cumulative=4, scope='segment', segment='power_battery')]
    result = calc(facts).single_quarter('CATL', 'power_battery_installation_share', 'segment:power_battery', 2023, 4)
    assert result['status'] == 'insufficient' and '比率不能由累计比率相减' in result['reason']


# ---------- comparability ----------

def test_scope_and_currency_mismatch_are_not_ranked():
    facts = [fact('CATL', 'revenue', '400', year=2024, cumulative=4),
             fact('BYD', 'revenue', '300', year=2024, cumulative=4, scope='segment', segment='power_battery'),
             fact('CALB', 'revenue', '50', year=2024, cumulative=4, currency='HKD')]
    request = MetricRequest(company_ids=('CATL', 'BYD', 'CALB'), metric_code='revenue', period='2024', scope='consolidated_group', currency='CNY')
    table = compare_companies(calc(facts), request)
    statuses = {r['company_id']: r['status'] for r in table['rows']}
    assert statuses == {'CATL': 'computed', 'BYD': 'not_comparable', 'CALB': 'not_comparable'}
    assert table['ranking'] is None and table['ranking_reason']


def test_complete_comparable_table_ranks_with_direction():
    facts = [fact(c, 'debt_to_asset_ratio', v, year=2024, cumulative=4) for c, v in (('A', '0.30'), ('B', '0.80'), ('C', '0.55'))]
    request = MetricRequest(company_ids=('A', 'B', 'C'), metric_code='debt_to_asset_ratio', period='2024', scope='consolidated_group', currency=None)
    assert [r['company_id'] for r in compare_companies(calc(facts), request)['ranking']] == ['A', 'C', 'B']


def test_neutral_level_metric_is_not_ranked():
    facts = [fact(c, 'revenue', v, year=2024, cumulative=4) for c, v in (('A', '1'), ('B', '2'))]
    request = MetricRequest(company_ids=('A', 'B'), metric_code='revenue', period='2024', scope='consolidated_group', currency='CNY')
    table = compare_companies(calc(facts), request)
    assert table['ranking'] is None and '中性' in table['ranking_reason']


# ---------- T12 score ----------

def _score_facts(debt):
    rows = []
    for company, d in debt.items():
        for year in (2023, 2024):
            rows += [fact(company, 'revenue', '100' if year == 2023 else '120', year=year, cumulative=4),
                     fact(company, 'net_profit_parent', '10', year=year, cumulative=4)]
        rows += [fact(company, code, value, year=2024, cumulative=4) for code, value in
                 (('gross_margin', '0.2'), ('net_margin_parent', '0.08'), ('rd_intensity', '0.05'), ('ocf_to_revenue', '0.1'), ('debt_to_asset_ratio', d))]
    return rows


def _scores(facts):
    return research_scores(calc(facts), SCORE_CONFIG, company_ids=('A', 'B', 'C'), period='2024', scope='consolidated_group', currency='CNY')


def test_stability_score_direction():
    result = _scores(_score_facts({'A': '0.30', 'B': '0.80', 'C': '0.55'}))
    scores = {c['company_id']: c for c in result['companies']}
    assert Decimal(scores['A']['dimension_scores']['risk_control']) > Decimal(scores['B']['dimension_scores']['risk_control'])
    assert Decimal(scores['A']['total_score']) > Decimal(scores['B']['total_score'])


def test_missing_dimension_is_not_zero_and_low_coverage_blocks_ranking():
    result = _scores(_score_facts({'A': '0.30', 'B': '0.80', 'C': '0.55'}))
    company = result['companies'][0]
    assert company['dimension_scores']['market_position'] is None and 'market_position' in company['missing_dimensions']
    assert Decimal(company['effective_weight']) == Decimal('0.90')
    assert result['ranking'] is not None
    sparse = _scores([f for f in _score_facts({'A': '0.3', 'B': '0.8', 'C': '0.5'}) if f.metric_code == 'debt_to_asset_ratio'])
    assert sparse['ranking'] is None and not any(c['coverage_ok'] for c in sparse['companies'])


def test_score_values_keep_their_inputs():
    result = _scores(_score_facts({'A': '0.30', 'B': '0.80', 'C': '0.55'}))
    for row in result['indicators']:
        for company, value in row['values'].items():
            if value is not None:
                assert row['inputs'][company], (row['metric_code'], company)


# ---------- legacy calculator fixes ----------

LEGACY = pd.DataFrame(dict(company_id=['CATL'] * 3, metric_name=['营业收入'] * 3, period=['2023-03-31', '2023-12-31', '2024-03-31'],
                           value=[100., 200., 110.], period_type=['单季'] * 3, unit=['亿元'] * 3))


def test_legacy_yoy_and_qoq_follow_plan_fixture():
    calculator = MetricCalculator()
    assert calculator.calculate_yoy_growth(LEGACY, '营业收入', 'CATL') == 10.0
    assert calculator.calculate_qoq_growth(LEGACY, '营业收入', 'CATL') == -45.0
    assert calculator.calculate_qoq_growth(LEGACY.iloc[[0, 2]], '营业收入', 'CATL') is None
    assert calculator.calculate_qoq_growth(LEGACY.iloc[[0, 1]], '营业收入', 'CATL') is None


def _finance_project(tmp_path, metrics, *, profile='verification'):
    from industry_core.run_context import file_hash
    from industry_core.schemas import SCHEMA_VERSION
    html = tmp_path / 'sources/fixture.html'
    html.parent.mkdir(parents=True)
    html.write_text('<p>synthetic_fixture：宁德时代年度报告。</p>', encoding='utf-8')
    source = {
        'document_id': 'fixture_doc', 'document_version': 'v1', 'parent_document_id': None, 'source_document_key': 'synthetic_fixture_r5',
        'title': 'synthetic_fixture', 'source_type': 'annual_report', 'source_name': 'synthetic_fixture', 'source_url': 'https://example.invalid/r5',
        'original_url': '', 'published_at': '2024-03-20', 'date_precision': 'day', 'collected_at': '2024-07-01T12:00:00+08:00',
        'company_ids': ['CATL'], 'industry_id': 'battery', 'local_path': 'sources/fixture.html', 'media_type': 'text/html',
        'sha256': file_hash(html), 'source_status': 'validated', 'authenticity_status': 'verified', 'license_note': 'synthetic_fixture',
        'content_period_start': '2023-01-01', 'content_period_end': '2023-12-31', 'provenance_kind': 'synthetic_fixture',
    }
    data = json.loads((ROOT / 'config/industry/battery_research.json').read_text(encoding='utf-8'))
    data.update(research_cutoff='2024-06-30', data_root=str(tmp_path), company_ids=['CATL'], acceptance_profile=profile, report_periods=['2023'])
    dictionary = json.loads((ROOT / 'data/industry/dictionaries/battery_entities_v1.json').read_text(encoding='utf-8'))
    dictionary['entities'] = [e for e in dictionary['entities'] if e['entity_id'] not in {'BYD', 'CALB', 'EVE', 'GOTION'}]
    catalog = json.loads((ROOT / 'data/industry/financials/metric_catalog_v1.json').read_text(encoding='utf-8'))
    for field, payload in (('metrics', {'schema_version': SCHEMA_VERSION, 'metrics': metrics}), ('metric_catalog', catalog),
                           ('reviewed_relations', {'schema_version': SCHEMA_VERSION, 'review_records': []}), ('dictionary', dictionary),
                           ('manifest', {'schema_version': SCHEMA_VERSION, 'documents': [source]})):
        path = tmp_path / data[field]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding='utf-8')
    (tmp_path / 'research.json').write_text(json.dumps(data), encoding='utf-8')
    return tmp_path / 'research.json'


def _fixture_metric(**overrides):
    row = fact('CATL', 'revenue', '100', year=2023, cumulative=4, available='2024-03-20').to_dict()
    row.update(metric_id='fx_stage_revenue', published_at='2024-03-20', source_locator={'type': 'html', 'paragraph_id': 'p1'})
    row.update(overrides)
    return row


def test_finance_stage_writes_traceable_unverified_comparisons(tmp_path):
    from industry_core.pipeline import build as run_build
    from industry_core.run_context import load_research_config
    config = load_research_config(_finance_project(tmp_path, [_fixture_metric()]))
    result = run_build(config, run_id='r5_fixture', stage='finance')
    assert result['status'] == 'stage_succeeded' and result['published_snapshot'] is False
    stage = tmp_path / 'runs/.staging/r5_fixture'
    metrics = json.loads((stage / 'processed/metrics.json').read_text(encoding='utf-8'))['payload']
    assert [f['quality_status'] for f in metrics] == ['unverified']
    assert (stage / 'processed/metric_catalog.json').is_file() and (stage / 'processed/research_scores.json').is_file()
    tables = json.loads((stage / 'processed/financial_comparisons.json').read_text(encoding='utf-8'))['payload']['tables']
    revenue = next(t for t in tables if t['metric_code'] == 'revenue' and t['transform'] == 'level')
    assert revenue['rows'][0]['inputs'][0]['metric_id'] == 'fx_stage_revenue'
    yoy = next(t for t in tables if t['metric_code'] == 'revenue' and t['transform'] == 'yoy')
    assert yoy['rows'][0]['status'] == 'insufficient'
    summary = json.loads((stage / 'logs/finance_summary.json').read_text(encoding='utf-8'))['payload']
    assert summary['common_comparable_metrics'] == ['revenue'] and summary['verified_facts'] == 0


def test_finance_stage_rejects_normalization_that_disagrees_with_catalog(tmp_path):
    from industry_core.errors import GateError
    from industry_core.pipeline import build as run_build
    from industry_core.run_context import load_research_config
    config = load_research_config(_finance_project(tmp_path, [_fixture_metric(value_normalized='100')]))
    with pytest.raises(GateError):
        run_build(config, run_id='r5_bad_unit', stage='finance')


def test_legacy_score_reverses_debt_ratio_and_skips_missing_weight():
    df = pd.DataFrame(dict(company_id=['A', 'B'], metric_name=['资产负债率'] * 2, period=['2023-12-31'] * 2, value=[30., 80.]))
    scorer = CompetitiveScore()
    low = scorer.calculate_competitive_score(df, 'A', '2023-12-31', ['B'])
    high = scorer.calculate_competitive_score(df, 'B', '2023-12-31', ['A'])
    assert low['total_score'] > high['total_score']
    assert low['effective_weight'] == 0.1
