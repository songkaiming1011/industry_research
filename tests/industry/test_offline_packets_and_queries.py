"""All sources, decisions and gold labels in this file are synthetic fixtures."""
from dataclasses import replace
import math
from pathlib import Path
from types import SimpleNamespace

import pytest

from industry_core.errors import InputError, IntegrityError
from industry_core.pipeline import build as pipeline_build
from industry_core.run_context import file_hash, load_research_config, read_json
from industry_core.run_view import RunView
from industry_core.schemas import ReviewRecord
from industry_evaluation.retrieval import score_retrieval
from industry_evaluation.work_packets import extraction_packet, financial_drafts
from knowledge.entity_dictionary import CanonicalDictionary
from knowledge.entity_linker import find_mentions
from knowledge.event_extractor import extract_events
from knowledge.graph_queries import IndustryGraph
from knowledge.object_reviews import append_record, apply_records, input_hash, mapping_candidates
from knowledge.source_context import policy_candidates
from scripts.export_industry_delivery import export_delivery
from scripts.prepare_industry_reviews import prepare
from tests.industry.test_r3_extraction import fixture_source, sentence, COMPANIES
from tests.industry.test_r4_graph import build as graph_build, relation
from tests.industry.test_r6_retrieval import _project
from tests.industry.test_offline_completion import write

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def dictionary():
    return CanonicalDictionary.load(ROOT / 'data/industry/dictionaries/battery_entities_core_v2.json', research_company_ids=COMPANIES)


@pytest.mark.parametrize('text,kind', [
    ('2024年3月1日宁德时代营业收入增长。', 'earnings_change'),
    ('2024年3月1日宁德时代电池售价下调。', 'price_change'),
    ('2024年3月1日宁德时代技术路线转向磷酸铁锂电池。', 'technology_route'),
])
@pytest.mark.parametrize('modality', ['normal', 'negated', 'planned', 'ambiguous_date'])
def test_added_event_types_preserve_modality_and_dates(dictionary, text, kind, modality):
    if modality == 'negated':
        text = text.replace('增长', '未增长').replace('下调', '未下调').replace('转向', '未转向')
    elif modality == 'planned':
        text = text.replace('宁德时代', '宁德时代计划')
    elif modality == 'ambiguous_date':
        text = '2024年2月1日和' + text
    source = fixture_source()
    events, _ = extract_events([sentence(text)], dictionary, issuer_by_document={'fixture_doc': 'CATL'},
                               sources_by_version={('fixture_doc', 'v1'): source},
                               chunks_by_id={'c1': {'is_table': False}}, run_id='synthetic_fixture')
    if modality in {'negated', 'ambiguous_date'}:
        assert not events
    else:
        assert len(events) == 1 and events[0].event_type == kind and events[0].review_status == 'candidate'
        assert events[0].status == ('planned' if modality == 'planned' else 'occurred')


def test_policy_publication_uses_metadata_date_without_guessing_effective_date(dictionary):
    source = replace(fixture_source(source_type='policy'), company_ids=(), title='“十四五”新型储能发展实施方案')
    text = '到2026年7月1日实施。此方案支持新型储能发展。'
    events, evidence = extract_events([sentence(text)], dictionary, issuer_by_document={'fixture_doc': None},
                                     sources_by_version={('fixture_doc', 'v1'): source},
                                     chunks_by_id={'c1': {'is_table': False}}, run_id='synthetic_fixture')
    assert len(events) == 1 and events[0].event_time == source.published_at
    assert not events[0].affected_ids and events[0].polarity == 'uncertain'
    assert evidence[0]['date_basis'] == 'source_publication_not_enactment_or_effective_date'
    assert evidence[0]['text'] == text


def test_document_context_policy_effect_requires_explicit_scope(dictionary):
    source = replace(fixture_source(source_type='policy'), company_ids=(), title='“十四五”新型储能发展实施方案')
    chunk = {'chunk_id': 'c1', 'is_table': False}
    yes, no = policy_candidates(sentence('本方案适用于磷酸铁锂电池。'), dictionary, source, chunk)
    assert yes and yes[0]['subject_method'] == 'exact_document_title_context'
    assert not policy_candidates(sentence('磷酸铁锂电池发展前景良好。'), dictionary, source, chunk)[0]
    yes, no = policy_candidates(sentence('本方案不适用于磷酸铁锂电池。'), dictionary, source, chunk)
    assert not yes and no[0]['isolation_reason'] == 'negated_statement'


def test_exact_mapping_review_is_scoped_stale_and_never_model_approved(tmp_path, dictionary):
    source = fixture_source()
    row = mapping_candidates(sentence('吉利'), dictionary, source, {'chunk_id': 'c1', 'locator': {'type': 'pdf', 'physical_page': 1}})[0]
    path = tmp_path / 'reviews.json'
    write(path, {'schema_version': '2.0.0', 'review_records': []})
    record = append_record(path, row, label='human_approved', reviewer_type='human', reviewer_id='synthetic_fixture_person', comment='synthetic_fixture only')
    applied, _ = apply_records([row], [record])
    assert applied[0]['review_status'] == 'human_approved'
    assert not find_mentions('吉利', dictionary)[0]
    decisions = {(row['char_start'], row['char_end'], row['entity_id']): applied[0]['review_status']}
    assert find_mentions('吉利', dictionary, mapping_decisions=decisions)[0][0]['entity_id'] == row['entity_id']
    assert not find_mentions('吉利', dictionary, mapping_decisions={next(iter(decisions)): 'rejected'})[0]
    changed = {**row, 'text': '吉利。'}
    assert apply_records([changed], [record])[0][0]['review_status'] == 'candidate'
    model = replace(record, reviewer_type='model_review', label='model_supports')
    assert apply_records([row], [model])[0][0]['review_status'] == 'candidate'
    with pytest.raises(InputError):
        append_record(path, row, label='human_approved', reviewer_type='model_review', reviewer_id='synthetic_fixture_model', comment='fixture')


def test_graded_and_binary_ndcg_have_honest_denominators():
    question = {'label_status': 'synthetic_fixture', 'relevant_chunk_ids': ['a', 'b'], 'relevance_grades': {'a': 3, 'b': 1}}
    row = score_retrieval(['b', 'x', 'a'], question, allow_synthetic=True)
    assert row['recall_at_3'] == 1 and row['recall_at_5'] == 1
    assert row['ndcg_at_3'] == pytest.approx((1 + 7 / math.log2(4)) / (7 + 1 / math.log2(3)))
    assert score_retrieval(['a', 'b'], question, allow_synthetic=True)['ndcg_at_5'] == 1
    assert score_retrieval([], {'label_status': 'unlabeled'})['ndcg_at_5'] is None
    assert score_retrieval([], {'label_status': 'human_labeled_no_answer', 'relevant_chunk_ids': []})['recall_at_3'] is None
    with pytest.raises(InputError):
        score_retrieval(['a', 'a'], question, allow_synthetic=True)
    with pytest.raises(InputError):
        score_retrieval(['a'], {**question, 'relevance_grades': {'a': 4}}, allow_synthetic=True)


def test_shared_suppliers_customers_use_direction_cutoff_and_review_filters():
    artifact = graph_build([
        relation('a', 'ORG_SUPPLIER', 'SUPPLIES', 'CATL', status='human_approved'),
        relation('b', 'ORG_SUPPLIER', 'SUPPLIES', 'BYD'),
        relation('c', 'CATL', 'SERVES', 'ORG_CUSTOMER'),
        relation('d', 'BYD', 'SERVES', 'ORG_CUSTOMER', modality='planned'),
        relation('future', 'ORG_CUSTOMER', 'SUPPLIES', 'CATL'),
        relation('other', 'ORG_CUSTOMER', 'SUPPLIES', 'BYD'),
    ])
    next(e for e in artifact['edges'] if e['relation_id'] == 'future')['available_at'] = '2026-01-01'
    graph = IndustryGraph(artifact)
    suppliers = graph.shared_counterparties(['CATL', 'BYD'], kind='suppliers')
    assert [r['entity_id'] for r in suppliers['counterparties']] == ['ORG_SUPPLIER']
    assert not suppliers['counterparties'][0]['all_support_reviewed']
    assert graph.shared_counterparties(['CATL', 'BYD'], kind='suppliers', review_statuses={'human_approved'})['status'] == 'insufficient'
    assert graph.shared_counterparties(['CATL', 'BYD'], kind='customers', include_planned=False)['status'] == 'insufficient'
    assert len(graph.shared_counterparties(['CATL', 'BYD'], kind='customers')['counterparties']) == 1
    with pytest.raises(InputError):
        graph.shared_counterparties(['CATL', 'BYD'], kind='suppliers', available_by='2027-01-01')


def test_work_packets_and_delivery_on_a_fresh_complete_fixture(tmp_path):
    config_path = _project(tmp_path)
    config = load_research_config(config_path)
    pipeline_build(config, run_id='packet_fixture')
    view = RunView(tmp_path, 'packet_fixture')
    result = prepare(config, 'packet_fixture', 'evaluation/packet_fixture', blind=True)
    packet = read_json(tmp_path / 'evaluation/packet_fixture/extraction_work_packet.json')
    assert result['records_created'] == 0 and packet['sample_count']
    assert all(r['gold_entities'] is None and 'predictions_for_reference_only' not in r for r in packet['records'])
    export = export_delivery(config_path, 'packet_fixture', tmp_path / 'delivery')
    assert export['snapshot_unchanged'] and export['profile'] == 'verification'
    index = read_json(tmp_path / 'delivery/assets_manifest.json')
    assert index['not_formal_acceptance'] and index['exports']
    assert all((tmp_path / 'delivery/exports' / name).stat().st_size == row['bytes'] for name, row in index['exports'].items())
    with pytest.raises(InputError):
        export_delivery(config_path, 'packet_fixture', tmp_path / 'delivery')


def test_mapping_and_event_review_consumption_in_new_run_only(tmp_path):
    path = _project(tmp_path)
    config = load_research_config(path)
    html = tmp_path / 'sources/fixture.html'
    html.write_text('<p>synthetic_fixture：宁德时代主要产品为动力电池系统和储能系统。</p><p>吉利。</p><p>2024年3月1日宁德时代电池售价下调。</p>', encoding='utf-8')
    manifest = read_json(tmp_path / config['manifest'])
    manifest['documents'][0]['sha256'] = file_hash(html)
    write(tmp_path / config['manifest'], manifest)
    pipeline_build(config, run_id='before_review_fixture', stage='review')
    old = RunView(tmp_path, 'before_review_fixture', include_staging=True)
    mapping = next(r for r in old.payload('processed/entity_mapping_candidates.json') if r['surface'] == '吉利')
    event = old.payload('processed/event_review_candidates.json')[0]
    reviews = tmp_path / config['reviewed_relations']
    for row, label in [(mapping, 'human_approved'), (event, 'rejected')]:
        append_record(reviews, row, label=label, reviewer_type='human', reviewer_id='synthetic_fixture_person', comment='synthetic_fixture only')
    pipeline_build(config, run_id='after_review_fixture', stage='review')
    new = RunView(tmp_path, 'after_review_fixture', include_staging=True)
    assert new.payload('processed/reviewed_events.json')[0]['review_status'] == 'rejected'
    applied = next(r for r in new.payload('processed/entity_mapping_reviews.json') if r['object_id'] == mapping['object_id'])
    assert applied['status'] == 'human_approved'
    counts = new.payload('processed/entity_mentions.json')['counts']
    assert any(r['entity_id'] == mapping['entity_id'] and r['method'] == 'human_mapping_review' for r in counts)
    assert old.payload('processed/reviewed_events.json')[0]['review_status'] == 'candidate'


def test_raw_financial_drafts_remain_unverified_and_keep_cell_locator():
    source = fixture_source().to_dict()
    data = {'processed/sources.json': [source], 'processed/paragraphs.json': [],
            'processed/tables.json': [{'document_id': source['document_id'], 'document_version': 'v1', 'table_id': 'fixture_table',
                                       'locator': {'type': 'pdf', 'physical_page': 2}, 'rows': [['营业收入', '110', '100']]}]}
    view = SimpleNamespace(context=SimpleNamespace(run_id='synthetic_fixture', research_cutoff='2025-08-30'), payload=data.__getitem__)
    from tests.industry.test_r5_finance import CATALOG
    packet = financial_drafts(view, CATALOG)
    row = packet['records'][0]
    assert row['raw_cells'] == ['营业收入', '110', '100'] and row['locator']['physical_page'] == 2
    assert row['value'] is None and row['unit'] is None and row['quality_status'] == 'unverified'
    assert packet['records_created_in_financial_table'] == packet['verified_count'] == 0


def test_policy_body_is_in_report_and_all_exports_with_accurate_source(tmp_path):
    from industry_reporting.report_builder import ReportBuilder, report_to_dict
    from industry_reporting.report_render import export_bundle
    from tests.industry.test_r8_report import graph
    from tests.industry.test_r7_qa import build
    engine = build()
    original = next(iter(engine.store.sources.values()))
    source = {**original, 'document_id': 'policy_fixture', 'document_version': 'v1', 'source_type': 'policy',
              'published_at': '2024-01-01', 'date_precision': 'day', 'title': 'synthetic_fixture政策', 'source_url': 'https://example.invalid/policy'}
    engine.store.sources[('policy_fixture', 'v1')] = source
    template = next(iter(engine.store.chunks.values()))
    engine.store.chunks['policy_chunk_fixture'] = {**template, 'chunk_id': 'policy_chunk_fixture', 'document_id': 'policy_fixture',
                                                 'document_version': 'v1', 'text': 'synthetic_fixture政策支持新型储能发展。',
                                                 'available_at': '2024-01-01', 'company_ids': [], 'locator': {'type': 'html', 'css_selector': '#fixture'}}
    builder = ReportBuilder(context=engine.context, qa_engine=engine, graph_artifact=graph())
    report = report_to_dict(builder.build(periods=['2023']))
    section = next(s for s in report['sections'] if s['section_id'] == 'events_policy')
    assert section['facts'][0]['document_id'] == 'policy_fixture'
    assert section['claims'][0]['check_status'] == 'passed'
    assert section['evidence'][0]['relevance'] is None
    files, _ = export_bundle(report)
    for name, (_, content) in files.items():
        assert content
        if not name.endswith('_card.md'):
            assert 'synthetic_fixture政策支持新型储能发展'.encode() in content
            assert b'policy_fixture' in content and b'policy_chunk_fixture' in content


def test_event_review_only_applies_to_exact_candidate_and_unknown_metadata_is_not_trusted():
    row = {'object_kind': 'event', 'object_id': 'event_synthetic_fixture', 'event': {'event_time': '2024-01-01'},
           'support': [{'source_sha256': 'a' * 64, 'locator': {'type': 'pdf', 'physical_page': 1}}]}
    record = ReviewRecord('review_synthetic_fixture', row['object_id'], input_hash(row), 'human_approved', 'human',
                          'synthetic_fixture_person', 'synthetic_fixture only', '2026-10-29T10:00:00+08:00')
    assert apply_records([row], [record])[0][0]['review_status'] == 'human_approved'
    changed = {**row, 'event': {'event_time': '2024-01-02'}}
    assert apply_records([changed], [record])[0][0]['review_status'] == 'candidate'
    model = replace(record, reviewer_type='model_review', label='model_supports')
    assert apply_records([row], [model])[0][0]['review_status'] == 'candidate'


def test_quality_target_proposal_never_becomes_an_acceptance_gate():
    from industry_evaluation.quality_targets import compare_quality_targets
    extraction = {'status': 'not_evaluated_no_human_labels', 'metrics': {'normalization_accuracy': {'correct': 0, 'total': 0}}}
    result = compare_quality_targets(extraction, target_version='synthetic_fixture_proposal', targets={'normalization_accuracy': .95})
    assert result['records'][0]['value'] is None and not result['acceptance_config_modified']
    extraction = {'status': 'evaluated', 'metrics': {'normalization_accuracy': {'correct': 9, 'total': 10}}}
    result = compare_quality_targets(extraction, target_version='synthetic_fixture_proposal', targets={'normalization_accuracy': .95})
    assert result['records'][0]['status'] == 'below_proposal'
