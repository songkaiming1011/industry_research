"""Synthetic fixtures only: no real values, judgements or labels are registered."""
from dataclasses import replace
from decimal import Decimal
import json

import pytest

from industry_core.errors import IndustryError
from industry_core.input_bundle import build_inputs
from industry_core.run_context import file_hash, load_research_config, read_json
from industry_finance.calculations import comparison_delta
from scripts.prepare_industry_rebuild import prepare
from tests.industry.test_r6_retrieval import _project
from tests.industry.test_core_qa_growth import annual, build


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')


@pytest.mark.parametrize('broken', [None, 'hash', 'missing', 'escape'])
def test_rebuild_collects_optional_and_referenced_inputs_before_output(tmp_path, broken):
    root = tmp_path / 'source'
    root.mkdir()
    path = _project(root)
    config = read_json(path)
    label = root / 'labels/synthetic_fixture.json'
    write(label, {'questions': []})
    reviews = root / 'annotations/financial.json'
    write(reviews, {'records': []})
    entry = {'path': 'labels/synthetic_fixture.json', 'sha256': file_hash(label)}
    if broken == 'hash':
        entry['sha256'] = '0' * 64
    elif broken == 'missing':
        entry['path'] = 'labels/missing.json'
    elif broken == 'escape':
        entry['path'] = '../outside.json'
    write(root / 'annotations/evaluation.json', {'schema_version': '2.0.0', 'input_set_version': 'synthetic_fixture',
                                                'inputs': {'acceptance_questions': entry}})
    config.update(financial_reviews='annotations/financial.json', evaluation_inputs='annotations/evaluation.json')
    write(path, config)
    dest, out = tmp_path / 'rebuild', tmp_path / 'new_config.json'
    if broken:
        with pytest.raises(IndustryError):
            prepare(path, dest, out)
        assert not dest.exists() and not out.exists()
    else:
        result = prepare(path, dest, out)
        assert result['all_input_hashes_match']
        assert file_hash(dest / entry['path']) == entry['sha256']
        assert 'financial_reviews' in build_inputs(load_research_config(out))['files']
        assert not (dest / 'runs').exists()


@pytest.mark.parametrize('current,base', [('110', '100'), ('-50', '-100'), ('110', '0')])
def test_signed_difference_recomputes_both_inputs(current, base):
    engine = build(facts=annual(current=current, base=base))
    answer = engine.answer('宁德时代2023年营业收入与2022年相比增加多少？')
    delta = next(c for c in answer.claims if c.formula_id == 'comparison_difference')
    assert delta.stated_value == (Decimal(current) - Decimal(base)) * 100000000
    assert delta.check_status == 'passed' and len(delta.input_fact_ids) == 2
    assert engine.validator.validate(replace(delta, stated_value='99999999999')).check_status == 'failed'
    assert engine.validator.validate(replace(delta, input_fact_ids=(delta.input_fact_ids[0],))).check_status == 'failed'
    assert '公式：current - base' in answer.answer


def test_difference_rejects_incomparable_periods_and_missing_base():
    calc = build(facts=annual()).calculator
    assert comparison_delta(calc, 'CATL', 'revenue', 'consolidated_group', '2023', base_company_id='CATL', base_period='2022H1')['value'] is None


def test_comparison_percent_uses_explicit_periods_without_calling_it_yoy():
    answer = build(facts=annual()).answer('宁德时代2023年与2022年营业收入相比增长率多少？')
    delta = next(c for c in answer.claims if c.formula_id == 'comparison_relative_growth')
    assert delta.stated_value == Decimal('0.100000') and delta.check_status == 'passed'
    assert '同比' not in delta.text


def test_unverified_difference_does_not_pass_review():
    answer = build(facts=annual(quality='unverified')).answer('宁德时代2023年与2022年营业收入相差多少？')
    assert next(c for c in answer.claims if c.formula_id == 'comparison_difference').check_status == 'insufficient'


@pytest.mark.parametrize('question,sign', [('宁德时代2022年与2023年营业收入相比增加多少？', -1),
                                         ('宁德时代以2022年为基期，2023年营业收入增加多少？', 1)])
def test_difference_direction_follows_explicit_endpoints(question, sign):
    answer = build(facts=annual()).answer(question)
    assert next(c for c in answer.claims if c.formula_id == 'comparison_difference').stated_value == sign * Decimal('1000000000')


def test_cross_company_difference_recomputes_order_and_rejects_currency_mismatch():
    from tests.industry.test_r5_finance import fact
    values = [fact('CATL', 'revenue', '110', year=2023, cumulative=4, quality='verified'),
              fact('BYD', 'revenue', '100', year=2023, cumulative=4, quality='verified')]
    engine = build(facts=values)
    answer = engine.answer('宁德时代与比亚迪2023年营业收入相差多少？')
    delta = next(c for c in answer.claims if c.formula_id == 'comparison_difference')
    assert delta.subject_ids == ('CATL', 'BYD') and delta.stated_value == Decimal('1000000000')
    assert delta.check_status == 'passed'
    assert engine.validator.validate(replace(delta, subject_ids=('BYD', 'CATL'))).check_status == 'failed'
    other = fact('BYD', 'revenue', '100', year=2023, cumulative=4, quality='verified', currency='USD')
    row = comparison_delta(build(facts=[values[0], other]).calculator, 'CATL', 'revenue', 'consolidated_group', '2023',
                           base_company_id='BYD', base_period='2023')
    assert row['status'] == 'not_comparable' and row['value'] is None


def test_uncomputable_relative_change_is_not_answered_checked_just_because_levels_exist():
    answer = build(facts=annual(base='0')).answer('宁德时代2023年与2022年营业收入相比增长率多少？')
    assert answer.answer_status == 'partially_supported'
    assert answer.uncertainties and answer.facts[-1]['rows'][0]['status'] == 'undefined'
    assert not any(c.formula_id == 'comparison_relative_growth' for c in answer.claims)
