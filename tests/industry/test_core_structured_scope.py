"""Synthetic fixture structured evidence; human-shaped labels are test data only."""
from dataclasses import replace
import pytest

from industry_core.errors import InputError
from industry_core.schemas import SearchRequest
from industry_evaluation.retrieval import check_question_set, corpus_binding
from tests.industry.test_r7_qa import build, FACTS, RELATIONS


def search():
    base = build(relations=RELATIONS)
    metric = replace(FACTS[2], quality_status='verified', source_document_id='catl_2023')
    base.search.metrics = [metric.to_dict()]
    return base.search, metric.metric_id


def dataset(engine, kind, evidence_id, **scope):
    return {'question_set_version': 'synthetic_fixture', 'split': 'acceptance', 'corpus_binding': corpus_binding(engine), 'questions': [
        {'question_id': 'q_fixture', 'query': '宁德时代客户营业收入', 'label_status': 'human_labeled', 'evidence_kind': kind,
         'relevant_' + ('metric_ids' if kind == 'metric' else 'relation_ids'): [evidence_id], 'annotator_type': 'human',
         'annotator_id': 'synthetic_fixture_identity', 'labeled_at': '2026-10-28T12:00:00+08:00', **scope}]}


def test_source_types_filter_all_three_evidence_paths():
    engine, _ = search()
    excluded = engine.search(SearchRequest(query='宁德时代客户营业收入', source_types=('interim_disclosure',)))
    assert not excluded['relation_evidence'] and not excluded['metric_evidence']
    assert all(e.source_ref.document_id == 'eve_h1' for e in excluded['text_evidence'])
    included = engine.search(SearchRequest(query='宁德时代客户营业收入', source_types=('annual_report',)))
    assert included['relation_evidence'] and included['metric_evidence']


@pytest.mark.parametrize('kind', ['metric', 'relation'])
@pytest.mark.parametrize('scope', [{'source_types': ['policy']}, {'company_ids': ['BYD']}, {'cutoff': '2024-03-01'}])
def test_structured_gold_cannot_exceed_question_scope(kind, scope):
    engine, metric_id = search()
    with pytest.raises(InputError):
        check_question_set(dataset(engine, kind, metric_id if kind == 'metric' else 'rel_ok', **scope), engine)


@pytest.mark.parametrize('kind', ['metric', 'relation'])
def test_valid_structured_gold_with_provenance_is_accepted(kind):
    engine, metric_id = search()
    check_question_set(dataset(engine, kind, metric_id if kind == 'metric' else 'rel_ok', source_types=['annual_report']), engine)


def test_any_excluded_relation_support_blocks_a_compound_fact():
    engine, _ = search()
    engine.relations = [{**RELATIONS[0], 'evidence_ids': ['ev_c_catl_product', 'ev_c_eve_storage']}]
    assert not engine.search(SearchRequest(query='宁德时代客户', source_types=('annual_report',)))['relation_evidence']


def test_unknown_support_cannot_enter_source_filtered_relations():
    engine, _ = search()
    engine.relations = [{**RELATIONS[0], 'evidence_ids': ['synthetic_fixture_missing']}]
    assert not engine.search(SearchRequest(query='宁德时代客户', source_types=('annual_report',)))['relation_evidence']
