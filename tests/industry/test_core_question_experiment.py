"""Synthetic fixture question scopes and judgement records; no real human reviews."""
from copy import deepcopy
from dataclasses import replace
from types import SimpleNamespace

import pytest

from industry_core.errors import IndustryError
from industry_core.schemas import SearchRequest
from industry_evaluation.qa_experiment import scoped_engine, run_question_set, review_template, score_judgements
from industry_evaluation.retrieval import corpus_binding
from tests.industry.test_r7_qa import build, FACTS, RELATIONS

CODE = 'sha256:' + '0' * 64


def facts():
    return [replace(f, source_document_id=('byd_2023' if f.company_id == 'BYD' else ('catl_2024' if f.period_end.startswith('2024') else 'catl_2023')))
            for f in FACTS]


def view(engine):
    return SimpleNamespace(context=engine.context, manifest={'artifacts': {
        name: {'sha256': 'a' * 64} for name in ('reports/report.json', 'processed/chunks.json', 'processed/metrics.json', 'processed/relations.json')}},
        payload=lambda name: [f.to_dict() for f in facts()] if name == 'processed/metrics.json' else None)


def questions(engine):
    return {'question_set_version': 'synthetic_fixture_scope', 'split': 'acceptance', 'corpus_binding': corpus_binding(engine.search), 'questions': [
        {'question_id': 'q_fixture', 'query': '宁德时代的主要产品有哪些？', 'company_ids': ['CATL'],
         'source_types': ['annual_report'], 'cutoff': '2024-03-20', 'label_status': 'human_labeled_no_answer',
         'should_answer': False, 'relevant_chunk_ids': [], 'annotator_type': 'human',
         'annotator_id': 'synthetic_fixture_identity', 'labeled_at': '2026-10-28T12:00:00+08:00'}]}


def test_text_and_wide_risk_search_keep_source_company_and_cutoff():
    base = build()
    scoped = scoped_engine(base, SearchRequest(query='宁德时代产品', company_ids=('CATL',), source_types=('annual_report',), cutoff='2024-03-20'), facts())
    for question in ('宁德时代的主要产品有哪些？', '宁德时代有哪些风险？'):
        answer = scoped.answer(question, company_ids=('CATL',))
        assert answer.evidence
        assert all(e.source_ref.document_id == 'catl_2023' for e in answer.evidence)
        assert answer.retrieval_log['filters']['source_types'] == ['annual_report']
        assert answer.retrieval_log['filters']['company_ids'] == ['CATL']
    assert base.context.research_cutoff != scoped.context.research_cutoff
    assert base.search.context == base.context


def test_metric_path_cannot_bypass_source_filter():
    base = build(facts=facts())
    scoped = scoped_engine(base, SearchRequest(query='宁德时代2023年营业收入', source_types=('interim_disclosure',)), facts())
    answer = scoped.answer('宁德时代2023年营业收入是多少？')
    assert not [c for c in answer.claims if c.claim_type == 'metric']
    assert all(row['status'] != 'computed' for f in answer.facts for row in f['rows'])
    allowed = scoped_engine(base, SearchRequest(query='宁德时代2023年营业收入', source_types=('annual_report',)), facts())
    assert any(c.claim_type == 'metric' for c in allowed.answer('宁德时代2023年营业收入是多少？').claims)


def test_relations_with_excluded_support_cannot_bypass_source_filter():
    base = build(relations=RELATIONS)
    excluded = scoped_engine(base, SearchRequest(query='宁德时代客户', source_types=('interim_disclosure',)), facts())
    assert not excluded.answer('宁德时代的主要客户有哪些？').facts
    allowed = scoped_engine(base, SearchRequest(query='宁德时代客户', source_types=('annual_report',)), facts())
    assert [r['fact_id'] for r in allowed.answer('宁德时代的主要客户有哪些？').facts] == ['rel_ok']


@pytest.mark.parametrize('scope_request', [SearchRequest(query='产品', cutoff='2026-01-01'), SearchRequest(query='产品', company_ids=('ABSENT',))])
def test_scope_cannot_widen_frozen_context(scope_request):
    with pytest.raises(IndustryError): scoped_engine(build(), scope_request, facts())


def test_no_allowed_documents_returns_insufficiency():
    scoped = scoped_engine(build(), SearchRequest(query='宁德时代产品', source_types=('policy',)), facts())
    assert not scoped.answer('宁德时代主要产品').evidence


def test_industry_background_without_company_tags_is_not_lost():
    from retrieval.search_engine import SearchEngine
    from retrieval.embedding_provider import LexicalFallbackProvider
    from retrieval.stages import chunk_entity_map
    base = build()
    item = {**base.search.chunks[0], 'chunk_id': 'synthetic_fixture_industry', 'company_ids': [],
            'text': '动力电池行业发展研究：动力电池产业链技术持续发展。'}
    provider = LexicalFallbackProvider()
    vectors = provider.fit_encode([item['text']])
    base.search = SearchEngine(context=base.context, chunks=[item], sources=base.store.sources.values(), dictionary=base.search.dictionary,
                               provider=provider, chunk_vectors=vectors, chunk_entities=chunk_entity_map([item], base.search.dictionary))
    base.store.chunks = {item['chunk_id']: item}
    scoped = scoped_engine(base, SearchRequest(query='动力电池行业发展'), facts())
    assert scoped.answer('动力电池行业发展').evidence


def test_scoped_experiment_never_uses_base_cloud_client():
    def forbidden(*args, **kwargs): raise AssertionError('No cloud request is authorized in offline experiments')
    base = build(mode='research_full', llm=SimpleNamespace(complete=forbidden))
    packet = run_question_set(view(base), base, questions(base), execution_code_version=CODE)
    assert packet['records'][0]['answer']['execution']['effective_mode'] == 'local_template'


def test_question_packet_hash_is_stable_across_timing_measurements():
    base = build()
    data = questions(base)
    before = deepcopy(data)
    first = run_question_set(view(base), base, data, execution_code_version=CODE)
    second = run_question_set(view(base), base, data, execution_code_version=CODE)
    assert first['experiment_id'] == second['experiment_id']
    assert first['answers_sha256'] == second['answers_sha256']
    assert data == before
    assert first['records'][0]['request']['cutoff'].startswith('2024-03-20')
    assert score_judgements(first)['no_answer_false_answer_rate'] is None


def test_actual_human_shaped_fixture_judgement_can_score_narrow_scope():
    base = build()
    packet = run_question_set(view(base), base, questions(base), execution_code_version=CODE)
    reviews = review_template(packet)
    reviews['records'] = [{'question_id': 'q_fixture', 'answer_sha256': packet['records'][0]['answer_sha256'],
                            'reviewer_type': 'human', 'reviewer_id': 'synthetic_fixture_identity',
                            'reviewed_at': '2026-10-28T12:00:00+08:00', 'comment': 'synthetic_fixture judgement',
                            'makes_unsupported_answer': True}]
    result = score_judgements(packet, reviews)
    assert result['no_answer_judged_count'] == 1 and result['no_answer_false_answer_rate'] == 1
    reviews['experiment_id'] = 'different_fixture'
    with pytest.raises(IndustryError): score_judgements(packet, reviews)


@pytest.mark.parametrize('field', ['answer', 'request', 'question'])
def test_packet_tampering_cannot_be_scored(field):
    base = build()
    packet = run_question_set(view(base), base, questions(base), execution_code_version=CODE)
    if field == 'answer': packet['records'][0]['answer']['answer'] = 'synthetic_fixture altered answer'
    elif field == 'request': packet['records'][0]['request']['cutoff'] = '2026-01-01'
    else: packet['records'][0]['question']['label_status'] = 'unlabeled'
    with pytest.raises(IndustryError): score_judgements(packet)


@pytest.mark.parametrize('value', ['annual_report', ['annual_report', 'annual_report'], [None]])
def test_invalid_filter_shapes_fail_instead_of_silently_widening(value):
    base = build()
    data = questions(base)
    data['questions'][0]['source_types'] = value
    with pytest.raises(IndustryError): run_question_set(view(base), base, data, execution_code_version=CODE)
