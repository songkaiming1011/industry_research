"""R7 QA contracts (T16-T20). All chunks/values are synthetic_fixture; the LLM here is a mock transport."""
import json
from decimal import Decimal
from pathlib import Path

import pytest

from industry_core.schemas import Claim
from industry_finance.calculations import Calculator, FactIndex
from industry_reporting.claim_validator import CanonicalStore, ClaimValidator, numbers_in, summarize
from industry_reporting.llm_cache import LLMCache
from industry_reporting.llm_client import LLMError, LLMSettings, OpenAICompatibleClient, parse_response
from industry_reporting.qa_engine import ResearchQAEngine, parse_periods, route
from retrieval.embedding_provider import LexicalFallbackProvider
from retrieval.search_engine import SearchEngine
from retrieval.stages import chunk_entity_map
from tests.industry.test_r5_finance import CATALOG, fact
from tests.industry.test_r6_retrieval import CHUNKS, DICTIONARY, SOURCES, context

ROOT = Path(__file__).resolve().parents[2]
RUN = 'r6_fixture'
RISK_CHUNK = {**CHUNKS[0], 'chunk_id': 'c_catl_risk', 'text': '原材料价格波动风险：锂资源价格大幅波动可能影响公司盈利能力，公司通过长协采购应对。'}
ALL_CHUNKS = [*CHUNKS, RISK_CHUNK]
FACTS = [fact('CATL', 'gross_margin', '0.2591', year=2023, cumulative=4, available='2024-03-16'),
         fact('BYD', 'gross_margin', '0.2004', year=2023, cumulative=4, available='2024-03-27'),
         fact('CATL', 'revenue', '4009.17', year=2023, cumulative=4, available='2024-03-16'),
         fact('CATL', 'revenue', '5000', year=2024, cumulative=4, available='2025-03-15')]
RELATIONS = [{'relation_id': 'rel_ok', 'subject_id': 'CATL', 'relation_type': 'SERVES', 'object_id': 'ORG_CUSTOMER', 'review_status': 'human_approved',
              'available_at': '2024-03-16', 'evidence_ids': ['ev_c_catl_product']},
             {'relation_id': 'rel_candidate', 'subject_id': 'CATL', 'relation_type': 'SERVES', 'object_id': 'ORG_OTHER', 'review_status': 'candidate',
              'available_at': '2024-03-16', 'evidence_ids': ['ev_c_catl_product']}]


def build(*, mode='offline', llm=None, cache=None, facts=FACTS, relations=()):
    ctx = context('2024-12-31')
    provider = LexicalFallbackProvider()
    vectors = provider.fit_encode([c['text'] for c in ALL_CHUNKS])
    search = SearchEngine(context=ctx, chunks=ALL_CHUNKS, sources=SOURCES, dictionary=DICTIONARY, provider=provider, chunk_vectors=vectors,
                          chunk_entities=chunk_entity_map(ALL_CHUNKS, DICTIONARY), relations=relations)
    calculator = Calculator(FactIndex(facts, CATALOG, cutoff=ctx.research_cutoff))
    store = CanonicalStore(run_id=RUN, cutoff=ctx.research_cutoff, chunks=ALL_CHUNKS, sources=SOURCES, relations=relations,
                           calculator=calculator, dictionary=DICTIONARY)
    return ResearchQAEngine(context=ctx, search_engine=search, validator_store=store, calculator=calculator, llm_client=llm,
                            llm_cache=cache, requested_mode=mode)


def claim(**overrides):
    data = dict(claim_id='c1', run_id=RUN, claim_type='text_fact', text='宁德时代主要产品为动力电池系统', subject_ids=('CATL',), metric_code=None,
                stated_value=None, unit=None, currency=None, period=None, scope=None, evidence_ids=('ev_c_catl_product',), formula_id=None, input_fact_ids=())
    data.update(overrides)
    return Claim(**data)


def validator(facts=FACTS, relations=RELATIONS):
    ctx = context('2024-12-31')
    return ClaimValidator(CanonicalStore(run_id=RUN, cutoff=ctx.research_cutoff, chunks=ALL_CHUNKS, sources=SOURCES, relations=relations,
                                         calculator=Calculator(FactIndex(facts, CATALOG, cutoff=ctx.research_cutoff)), dictionary=DICTIONARY))


def metric_claim(value, **overrides):
    base = dict(claim_type='metric', text=f'CATL 2023 毛利率 {value}', metric_code='gross_margin', stated_value=value, unit='ratio', currency=None,
                period='2023', scope='consolidated_group', evidence_ids=())
    base.update(overrides)
    return claim(**base)


# ---------- T16 routing / answers ----------

@pytest.mark.parametrize('question, intent', [
    ('动力电池行业有哪些风险？', 'risk'), ('宁德时代面临哪些风险', 'risk'), ('比亚迪和宁德时代的毛利率对比', 'comparison'),
    ('宁德时代的主要客户有哪些？', 'relation'), ('宁德时代的主要产品有哪些？', 'fact'), ('宁德时代2023年营业收入是多少', 'metric'),
    ('宁德时代和比亚迪的竞争优势比较', 'comparison_text')])
def test_specific_intent_beats_generic_wording(question, intent):
    assert route(question)[0] == intent


def test_compound_question_keeps_all_intents():
    primary, matched, metrics = route('比较宁德时代和比亚迪的毛利率并说明风险')
    assert primary == 'risk' and {'risk', 'comparison', 'metric'} <= set(matched) and metrics == ['gross_margin']


def test_period_parsing():
    assert parse_periods('2023年毛利率') == ['2023'] and parse_periods('2024年第一季度') == ['2024Q1'] and parse_periods('2025年上半年') == ['2025H1']


def test_comparison_uses_program_computed_metrics_and_sources():
    result = build().answer('比亚迪和宁德时代2023年毛利率对比')
    assert result.intent == 'comparison'
    fact_row = result.facts[0]
    assert {r['company_id']: r['value'] for r in fact_row['rows']} == {'BYD': '0.2004', 'CATL': '0.2591'}
    assert [r['company_id'] for r in fact_row['ranking']] == ['CATL', 'BYD']
    metric_claims = [c for c in result.claims if c.claim_type == 'metric']
    assert len(metric_claims) == 2 and all(c.input_fact_ids for c in metric_claims)
    # Fixture inputs are source-linked but unverified, so checks cannot be fully passed.
    assert all(c.check_status == 'insufficient' for c in metric_claims)
    assert '0.2591' in result.answer and 'CATL > BYD' in result.answer


def test_comparison_without_two_companies_states_missing_condition():
    result = build().answer('宁德时代毛利率对比')
    assert result.answer_status == 'missing_conditions' and '比较至少需要两家公司' in result.missing_conditions


def test_relation_question_uses_only_reviewed_relations():
    result = build(relations=RELATIONS).answer('宁德时代的主要客户有哪些？')
    assert [f['fact_id'] for f in result.facts] == ['rel_ok']
    assert [c.check_status for c in result.claims if c.claim_type == 'relation'] == ['passed']
    empty = build().answer('宁德时代的主要客户有哪些？')
    assert not empty.facts and any('没有已审核的相关关系' in n for n in empty.uncertainties)


def test_risk_answer_uses_risk_paragraphs():
    result = build().answer('宁德时代面临哪些风险？')
    assert result.intent == 'risk'
    assert [e.chunk_id for e in result.evidence] == ['c_catl_risk']
    assert all(c.claim_type == 'risk' for c in result.claims)


def test_no_relevant_content_is_insufficient():
    result = build().answer('火星基地量子引擎的进展')
    assert result.answer_status == 'insufficient' and '资料不足' in result.answer


def test_period_after_cutoff_is_explained():
    result = build().answer('宁德时代2026年第一季度营业收入')
    assert result.answer_status in {'period_after_cutoff', 'missing_conditions', 'insufficient'}
    assert any('晚于研究截止日' in m for m in result.missing_conditions) or result.answer_status == 'period_after_cutoff'


def test_every_answer_has_execution_versions_and_timings():
    result = build().answer('宁德时代的主要产品有哪些？')
    assert result.execution['effective_mode'] == 'local_template' and result.execution['requested_mode'] == 'offline'
    assert result.versions['validator'] and result.timings_ms['total'] >= 0 and result.run_id == 'r6_fixture'


# ---------- T17 citation forgery ----------

def test_valid_text_claim_passes():
    assert validator().validate(claim()).check_status == 'passed'


@pytest.mark.parametrize('evidence_id, issue', [('ev_nonexistent', 'not in run'), ('ev_c_catl_future', 'not available at the research cutoff')])
def test_forged_or_future_evidence_is_rejected(evidence_id, issue):
    checked = validator().validate(claim(evidence_ids=(evidence_id,)))
    assert checked.check_status == 'failed' and any(issue in i for i in checked.issues)


def test_cross_run_claim_is_rejected():
    assert validator().validate(claim(run_id='other_run')).check_status == 'failed'


def test_unrelated_evidence_for_subject_is_rejected():
    checked = validator().validate(claim(evidence_ids=('ev_c_byd_product',)))
    assert checked.check_status == 'failed' and any('not' in i for i in checked.issues)


def test_tampered_quote_does_not_match_canonical_text():
    v = validator()
    assert v.check_quote('ev_c_catl_product', '宁德时代主要产品为动力电池系统')['status'] == 'passed'
    assert v.check_quote('ev_c_catl_product', '宁德时代主要产品为氢燃料电池')['status'] == 'failed'


def test_claim_without_evidence_is_insufficient_not_passed():
    assert validator().validate(claim(evidence_ids=())).check_status == 'insufficient'


# ---------- T18 numbers ----------

def test_wrong_value_999999_is_rejected():
    checked = validator().validate(metric_claim('999999'))
    assert checked.check_status == 'failed' and any('differs from recomputed' in i for i in checked.issues)


def test_correct_value_still_flags_unverified_inputs():
    checked = validator().validate(metric_claim('0.2591'))
    assert checked.check_status == 'insufficient'
    assert {i['check']: i['status'] for i in checked.check_items}['metric_value'] == 'passed'


def test_verified_inputs_pass_and_amount_tolerance_follows_precision():
    verified = [fact('CATL', 'revenue', '4009.17', year=2023, cumulative=4, available='2024-03-16', quality='verified')]
    ok = validator(verified).validate(claim(claim_type='metric', text='CATL 2023 营业收入', metric_code='revenue', stated_value='400917000000',
                                            unit='CNY', currency='CNY', period='2023', scope='consolidated_group', evidence_ids=()))
    assert ok.check_status == 'passed'
    off = validator(verified).validate(claim(claim_type='metric', text='CATL 2023 营业收入', metric_code='revenue', stated_value='400918000000',
                                             unit='CNY', currency='CNY', period='2023', scope='consolidated_group', evidence_ids=()))
    assert off.check_status == 'failed'


@pytest.mark.parametrize('overrides', [{'unit': 'CNY', 'currency': 'CNY'}, {'period': '2024'}, {'scope': 'segment:power_battery'},
                                       {'subject_ids': ('BYD',)}])
def test_wrong_unit_period_scope_or_company_is_not_passed(overrides):
    checked = validator().validate(metric_claim('0.2591', **overrides))
    assert checked.check_status in {'failed', 'insufficient'} and checked.check_status != 'passed'


def test_tampered_formula_inputs_are_rejected():
    checked = validator().validate(metric_claim('0.2591', input_fact_ids=('fx_fake',)))
    assert checked.check_status == 'failed' and any('formula inputs' in i for i in checked.issues)


def test_future_metric_is_not_visible_at_cutoff():
    checked = validator().validate(claim(claim_type='metric', text='CATL 2024 营业收入', metric_code='revenue', stated_value='500000000000',
                                         unit='CNY', currency='CNY', period='2024', scope='consolidated_group', evidence_ids=()))
    assert checked.check_status == 'insufficient'


def test_free_numbers_in_text_are_detected_but_years_are_not():
    assert numbers_in('2023年营业收入4009.17亿元，第3节') == [('4009.17', '亿元')]
    checked = validator().validate(claim(text='宁德时代主要产品为动力电池系统，市场份额 37.9%'))
    assert checked.check_status == 'failed' and any('Unverified numbers' in i for i in checked.issues)


def test_interpretation_needs_review():
    assert validator().validate(claim(claim_type='interpretation')).check_status == 'requires_review'


def test_unreviewed_relation_claim_is_insufficient():
    v = validator()
    assert v.validate(claim(claim_type='relation', evidence_ids=(), input_fact_ids=('rel_candidate',))).check_status == 'insufficient'
    assert v.validate(claim(claim_type='relation', evidence_ids=(), input_fact_ids=('rel_forged',))).check_status == 'failed'


# ---------- T19 statistics ----------

def test_zero_denominators_are_na_not_100_percent():
    assert summarize([]) == {'claims': 0, 'evidence_link_coverage': None, 'check_coverage': None, 'checked_pass_rate': None,
                             'not_checked': 0, 'insufficient': 0, 'failed': 0, 'requires_review': 0}
    only_insufficient = summarize([validator().validate(claim(evidence_ids=()))])
    assert only_insufficient['checked_pass_rate'] is None and only_insufficient['insufficient'] == 1


def test_unchecked_claim_stays_not_checked():
    raw = claim()
    assert raw.check_status == 'not_checked'
    with pytest.raises(Exception):
        claim(check_status='passed')


# ---------- T20 LLM / cache (mock transport) ----------

SETTINGS = LLMSettings(provider='mock', base_url='https://mock.invalid/v1', model='mock-model', api_key_env='R7_TEST_KEY',
                       timeout_seconds=1, max_retries=1, total_timeout_seconds=2)


def envelope(content):
    return {'id': 'resp_1', 'model': 'mock-model', 'choices': [{'message': {'content': content}}], 'usage': {'total_tokens': 10}}


def good(evidence_id='ev_c_catl_product', answer='宁德时代主要产品为动力电池系统和储能系统。'):
    return json.dumps({'answer': answer, 'claims': [{'text': answer, 'citation_ids': [evidence_id], 'claim_type': 'text_fact', 'fact_ids': []}],
                       'citation_ids': [evidence_id], 'uncertainties': [], 'follow_up_questions': ['储能业务占比？']}, ensure_ascii=False)


class Transport:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, url, headers, body, timeout):
        self.calls.append({'url': url, 'body': body, 'timeout': timeout, 'has_auth': headers['Authorization'].startswith('Bearer ')})
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


@pytest.fixture
def key(monkeypatch):
    monkeypatch.setenv('R7_TEST_KEY', 'synthetic-test-value')


def llm_engine(transport, *, mode='research_full', cache=None):
    return build(mode=mode, llm=OpenAICompatibleClient(SETTINGS, transport=transport), cache=cache)


def test_valid_structured_response_is_used_and_marked_cloud(key, tmp_path):
    transport = Transport(envelope(good()))
    result = llm_engine(transport).answer('宁德时代的主要产品有哪些？')
    assert result.execution['effective_mode'] == 'cloud' and result.execution['effective_model'] == 'mock-model'
    assert result.answer.startswith('宁德时代主要产品') and transport.calls[0]['has_auth']
    sent = json.loads(transport.calls[0]['body']['messages'][1]['content'])
    assert [e['id'] for e in sent['evidence']] == [e.evidence_id for e in result.evidence]
    assert 'synthetic-test-value' not in json.dumps(result.to_dict(), ensure_ascii=False)


@pytest.mark.parametrize('response, reason', [
    (envelope('not json'), 'model call failed'),
    (envelope(json.dumps({'answer': 'x'})), 'model call failed'),
    (envelope(good(evidence_id='ev_forged')), 'citation outside'),
    (envelope(good(evidence_id='ev_c_byd_product')), 'citation outside'),
    (envelope(good(answer='宁德时代主要产品为动力电池系统，市场份额 37.9%。')), 'Unverified numbers'),
])
def test_invalid_outputs_fall_back_to_local(key, response, reason):
    result = llm_engine(Transport(response, response)).answer('宁德时代的主要产品有哪些？')
    assert result.execution['effective_mode'] == 'local_template'
    assert reason in result.execution['fallback_reason']
    assert '相关原文片段' in result.answer


def test_timeout_retries_once_then_falls_back(key):
    transport = Transport(TimeoutError(), TimeoutError())
    result = llm_engine(transport).answer('宁德时代的主要产品有哪些？')
    assert len(transport.calls) == 2 and result.execution['effective_mode'] == 'local_template'
    assert [a['status'] for a in result.execution['attempts']] == ['transport_error', 'transport_error']


def test_retry_recovers_after_one_service_error(key):
    transport = Transport(LLMError('Model service returned HTTP 503'), envelope(good()))
    assert llm_engine(transport).answer('宁德时代的主要产品有哪些？').execution['effective_mode'] == 'cloud'


def test_total_time_budget_bounds_attempts():
    ticks = iter([0, 0, 0, 5, 5])
    client = OpenAICompatibleClient(SETTINGS, transport=Transport(TimeoutError(), TimeoutError()), clock=lambda: next(ticks))
    import os
    os.environ['R7_TEST_KEY'] = 'synthetic-test-value'
    try:
        with pytest.raises(LLMError):
            client.complete([])
        assert len(client._transport.calls) == 1
    finally:
        del os.environ['R7_TEST_KEY']


def test_missing_credential_falls_back_without_calling(monkeypatch):
    monkeypatch.delenv('R7_TEST_KEY', raising=False)
    transport = Transport()
    result = llm_engine(transport).answer('宁德时代的主要产品有哪些？')
    assert not transport.calls and 'not set' in result.execution['fallback_reason']


def test_offline_mode_never_calls_model(key):
    transport = Transport(envelope(good()))
    result = llm_engine(transport, mode='offline').answer('宁德时代的主要产品有哪些？')
    assert not transport.calls and result.execution['effective_mode'] == 'local_template'


def test_demo_hybrid_requires_user_action(key):
    transport = Transport(envelope(good()))
    engine = llm_engine(transport, mode='demo_hybrid')
    assert engine.answer('宁德时代的主要产品有哪些？').execution['effective_mode'] == 'local_template' and not transport.calls
    assert engine.answer('宁德时代的主要产品有哪些？', user_action=True).execution['effective_mode'] == 'cloud'


def test_cache_hit_is_marked_cached_and_keeps_generation_mode(key, tmp_path):
    cache = LLMCache(tmp_path)
    first = llm_engine(Transport(envelope(good())), cache=cache).answer('宁德时代的主要产品有哪些？')
    transport = Transport()
    second = llm_engine(transport, cache=cache).answer('宁德时代的主要产品有哪些？')
    assert first.execution['effective_mode'] == 'cloud' and not transport.calls
    assert second.execution['effective_mode'] == 'cached' and second.execution['cache_hit'] and second.execution['generation'] == 'cloud'


def test_cache_misses_on_changed_evidence_prompt_or_run(key, tmp_path, monkeypatch):
    cache = LLMCache(tmp_path)
    llm_engine(Transport(envelope(good())), cache=cache).answer('宁德时代的主要产品有哪些？')
    import industry_reporting.qa_engine as qa
    monkeypatch.setattr(qa, 'PROMPT_VERSION', 'changed-prompt')
    transport = Transport(envelope(good()))
    assert llm_engine(transport, cache=cache).answer('宁德时代的主要产品有哪些？').execution['effective_mode'] == 'cloud' and transport.calls
    monkeypatch.setattr(qa, 'PROMPT_VERSION', 'qa-evidence-bound-v1')
    changed = build(mode='research_full', llm=OpenAICompatibleClient(SETTINGS, transport=Transport(envelope(good()))), cache=cache)
    changed.search.chunks[0] = {**changed.search.chunks[0], 'text': changed.search.chunks[0]['text'] + '新增'}
    assert changed.answer('宁德时代的主要产品有哪些？').execution['effective_mode'] == 'cloud'


def test_invalid_responses_are_not_cached(key, tmp_path):
    cache = LLMCache(tmp_path)
    llm_engine(Transport(envelope(good(evidence_id='ev_forged')), envelope(good(evidence_id='ev_forged'))), cache=cache).answer('宁德时代的主要产品有哪些？')
    assert not list(tmp_path.rglob('*.json'))


def test_tampered_cache_entry_is_detected(key, tmp_path):
    cache = LLMCache(tmp_path)
    llm_engine(Transport(envelope(good())), cache=cache).answer('宁德时代的主要产品有哪些？')
    path = next(tmp_path.rglob('*.json'))
    record = json.loads(path.read_text(encoding='utf-8'))
    record['response']['answer'] = '篡改'
    path.write_text(json.dumps(record, ensure_ascii=False), encoding='utf-8')
    with pytest.raises(Exception):
        llm_engine(Transport(), cache=cache).answer('宁德时代的主要产品有哪些？')


def test_parse_response_schema():
    with pytest.raises(LLMError):
        parse_response(json.dumps({'answer': 'x', 'claims': [{'text': 'x'}], 'citation_ids': [], 'uncertainties': [], 'follow_up_questions': []}))
    assert parse_response(good())['citation_ids'] == ['ev_c_catl_product']


# ---------- pipeline ----------

def test_qa_stage_writes_answers_from_run_artifacts(tmp_path):
    from industry_core.pipeline import build as run_build
    from industry_core.run_context import load_research_config
    from tests.industry.test_r6_retrieval import _project
    config = load_research_config(_project(tmp_path))
    result = run_build(config, run_id='r7_fixture_run', stage='qa')
    assert result['status'] == 'stage_succeeded' and result['published_snapshot'] is False
    stage = tmp_path / 'runs/.staging/r7_fixture_run'
    answers = json.loads((stage / 'qa/answers.json').read_text(encoding='utf-8'))['payload']['answers']
    by_id = {a['question_id']: a for a in answers}
    assert by_id['qa_fact_01']['claims'] and all(c['check_status'] == 'passed' for c in by_id['qa_fact_01']['claims'])
    assert by_id['qa_future_01']['answer_status'] == 'missing_conditions'
    assert all(a['execution']['effective_mode'] == 'local_template' and a['run_id'] == 'r7_fixture_run' for a in answers)
    summary = json.loads((stage / 'logs/qa_summary.json').read_text(encoding='utf-8'))['payload']
    assert summary['questions'] == len(answers) and summary['effective_modes'] == {'local_template': len(answers)}


@pytest.mark.online
def test_real_cloud_call_is_evidence_bound():
    """Runs only with -m online and QWEN_API_KEY set in the environment."""
    import os
    if not os.environ.get('QWEN_API_KEY'):
        pytest.skip('QWEN_API_KEY is not set; online test not executed')
    settings = LLMSettings(provider='dashscope_compatible', base_url='https://dashscope.aliyuncs.com/compatible-mode/v1',
                           model=os.environ.get('R7_ONLINE_MODEL', 'qwen-plus'), api_key_env='QWEN_API_KEY')
    engine = build(mode='research_full', llm=OpenAICompatibleClient(settings))
    result = engine.answer('宁德时代的主要产品有哪些？')
    record = {'execution': result.execution, 'answer': result.answer, 'claims': [c.to_dict() for c in result.claims]}
    from datetime import datetime, timezone
    from uuid import uuid4
    out = ROOT / 'docs/implementation_v2/R7/online' / (datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '_' + uuid4().hex + '.json')
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open('x', encoding='utf-8') as stream:
        json.dump(record, stream, ensure_ascii=False, indent=1, default=str)
    assert result.execution['effective_mode'] == 'cloud', 'Fallback is not a successful live cloud test'
    assert not result.execution.get('cache_hit')
    assert result.claims and result.evidence
    assert all(c.check_status == 'passed' for c in result.claims)


# ---------- legacy QA fixes (historical audit checks) ----------

def test_legacy_routing_and_fact_checker():
    import pandas as pd
    from industry_reporting.fact_checker import FactChecker
    from industry_reporting.research_qa import ResearchQA
    qa = ResearchQA(None, None, None, None)
    assert qa._identify_question_type('动力电池行业有哪些风险？') == 'risk'
    chunks = pd.DataFrame([{'chunk_id': 'c1', 'text': '宁德时代主要产品为动力电池系统。'}])
    metrics = pd.DataFrame([{'company_id': 'CATL', 'metric_name': '营业收入', 'value': 4009.17, 'period': '2023-12-31'}])
    checker = FactChecker(chunks_df=chunks, metrics_df=metrics)
    assert checker._check_citations('资料[1]', [{'chunk_id': 'audit_nonexistent', 'text': 'x'}])
    assert checker._check_citations('资料[1]', [{'chunk_id': 'c1', 'text': '宁德时代主要产品为氢能'}])
    assert not checker._check_citations('资料[1]', [{'chunk_id': 'c1', 'text': '宁德时代主要产品为动力电池系统'}])
    _, issues = checker.check_answer('2023年宁德时代营业收入999999亿元。', [{'chunk_id': 'c1', 'text': '宁德时代主要产品为动力电池系统。'}],
                                     [{'company_id': 'CATL', 'metric_name': '营业收入', 'value': 999999, 'period': '2023-12-31'}])
    assert any('数值不匹配' in i for i in issues)
