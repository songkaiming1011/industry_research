"""All financial values and human-shaped verification flags are synthetic fixtures."""
from dataclasses import replace
from decimal import Decimal
import pytest

from industry_core.errors import InputError
from industry_core.schemas import MetricRequest
from industry_finance.calculations import compare_companies
from tests.industry.test_r5_finance import fact
from tests.industry.test_r7_qa import build


def annual(current='110', base='100', quality='verified', code='revenue'):
    return [fact('CATL', code, base, year=2022, cumulative=4, quality=quality),
            fact('CATL', code, current, year=2023, cumulative=4, quality=quality)]


def test_same_company_two_periods_is_not_missing_a_second_company():
    answer = build(facts=annual()).answer('宁德时代2023年和2022年营业收入比较')
    assert not answer.missing_conditions
    assert len(answer.facts) == 2 and all(f['ranking'] is None for f in answer.facts)
    assert {c.stated_value for c in answer.claims} == {Decimal('10000000000'), Decimal('11000000000')}
    assert all(c.unit == 'CNY' and c.currency == 'CNY' for c in answer.claims)


def test_yoy_claim_recomputes_growth_and_binds_both_inputs():
    engine = build(facts=annual())
    answer = engine.answer('宁德时代2023年营业收入同比是多少？')
    metric = next(c for c in answer.claims if c.claim_type == 'metric')
    assert metric.stated_value == Decimal('0.100000') and metric.unit == 'ratio'
    assert metric.formula_id == 'yoy_relative_growth' and metric.check_status == 'passed'
    assert len(metric.input_fact_ids) == 2
    row = answer.facts[0]['rows'][0]
    assert row['base_period'] == '2022' and len(row['inputs']) == 2 and row['expression']
    assert engine.validator.validate(replace(metric, stated_value='0.9')).check_status == 'failed'
    assert engine.validator.validate(replace(metric, input_fact_ids=(metric.input_fact_ids[0],))).check_status == 'failed'


def test_margin_growth_is_percentage_points():
    answer = build(facts=annual(current='0.23', base='0.20', code='gross_margin')).answer('宁德时代2023年毛利率同比变化')
    metric = next(c for c in answer.claims if c.claim_type == 'metric')
    assert metric.stated_value == 3 and metric.unit == 'percentage_point'
    assert metric.formula_id == 'yoy_percentage_point' and metric.check_status == 'passed'


def test_qoq_uses_adjacent_single_quarters():
    values = [fact('CATL', 'revenue', '100', year=2023, quarter=1, quality='verified'),
              fact('CATL', 'revenue', '110', year=2023, quarter=2, quality='verified')]
    engine = build(facts=values)
    answer = engine.answer('宁德时代2023年第二季度营业收入环比变化')
    metric = next(c for c in answer.claims if c.claim_type == 'metric')
    assert metric.stated_value == Decimal('0.100000') and metric.formula_id == 'qoq_relative_growth'
    assert metric.check_status == 'passed'
    assert engine.validator.validate(replace(metric, text=metric.text.replace('环比', '同比'))).check_status == 'failed'
    assert answer.facts[0]['rows'][0]['base_period'] == '2023Q1'


@pytest.mark.parametrize('base,current,status', [('0', '110', 'undefined'), ('-100', '-50', 'negative_base'), ('100', '-10', 'sign_reversal')])
def test_growth_undefined_or_sign_changes_do_not_become_zero_rates(base, current, status):
    answer = build(facts=annual(current=current, base=base)).answer('宁德时代2023年营业收入同比变化')
    assert not [c for c in answer.claims if c.claim_type == 'metric']
    assert answer.facts[0]['rows'][0]['status'] == status and answer.facts[0]['rows'][0]['value'] is None


def test_unverified_growth_inputs_do_not_pass_numeric_review():
    answer = build(facts=annual(quality='unverified')).answer('宁德时代2023年营业收入同比变化')
    assert all(c.check_status == 'insufficient' for c in answer.claims)


def test_unknown_comparison_transform_fails():
    engine = build(facts=annual())
    with pytest.raises(InputError):
        compare_companies(engine.calculator, MetricRequest(company_ids=('CATL',), metric_code='revenue', period='2023',
                          scope='consolidated_group', currency='CNY'), transform='unsupported_fixture')
