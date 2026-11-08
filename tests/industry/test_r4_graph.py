"""R4 graph contracts (T07/T08). Graph inputs here are synthetic_fixture objects."""
from dataclasses import replace
import hashlib
import json
from pathlib import Path

import networkx as nx
import pytest

from industry_core.errors import InputError, IntegrityError
from industry_core.run_context import canonical_bytes
from industry_core.schemas import Relation
from knowledge.graph_builder import KnowledgeGraphBuilder, build_graph_artifact, sentence_locator
from knowledge.graph_queries import IndustryGraph
from industry_visualization.competition_graph import CompetitionGraphVisualizer, INFERRED_STYLE, EDGE_STYLE, network_figure
from industry_visualization.industry_map import chain_figure

ROOT = Path(__file__).resolve().parents[2]
COMPANIES = ('CATL', 'BYD', 'CALB', 'EVE', 'GOTION')
CUTOFF = '2025-08-30T23:59:59.999999+08:00'


def entity(entity_id, entity_type='company', name=None):
    return {'entity_id': entity_id, 'name': name or entity_id, 'entity_type': entity_type, 'aliases': [entity_id], 'codes': {}}


ENTITIES = [entity(c) for c in COMPANIES] + [entity('ORG_SUPPLIER'), entity('ORG_CUSTOMER'), entity('PRD_LFP', 'product')]
CHUNK = {'chunk_id': 'chunk_fixture', 'text': 'synthetic page one sentence.\nsynthetic page two sentence.', 'locator': {'type': 'pdf', 'parts': [
    {'type': 'pdf', 'paragraph_id': 'p1', 'physical_page': 1, 'block_id': 1, 'bbox': [0, 0, 1, 1], 'char_start': 0, 'char_end': 28},
    {'type': 'pdf', 'paragraph_id': 'p2', 'physical_page': 2, 'block_id': 1, 'bbox': [0, 0, 1, 1], 'char_start': 0, 'char_end': 28},
]}}


def evidence(evidence_id, text='synthetic page two sentence.'):
    return {'evidence_id': evidence_id, 'document_id': 'fixture_doc', 'document_version': 'v1', 'chunk_id': 'chunk_fixture', 'sentence_id': 's_' + evidence_id, 'text': text, 'rule_id': 'fixture'}


def relation(relation_id, subject, relation_type, obj, *, status='candidate', inference='direct', modality='asserted', available='2024-03-16', inputs=()):
    reviews = ('review_fixture',) if status == 'human_approved' else ()
    return Relation(relation_id=relation_id, subject_id=subject, relation_type=relation_type, object_id=obj, valid_from=None, valid_to=None,
                    available_at=available, evidence_ids=('ev_' + relation_id,), evidence_document_versions={'fixture_doc': 'v1'},
                    confidence=0.8, confidence_components={'fixture': 0.8}, extractor_version='fixture', review_status=status,
                    review_record_ids=reviews, inference_kind=inference, modality=modality, input_relation_ids=inputs)


def build(relations, entities=ENTITIES, extra_evidence=()):
    rows = [evidence('ev_' + r.relation_id) for r in relations] + list(extra_evidence)
    return build_graph_artifact(entities, [r.to_dict() for r in relations], rows, {'chunk_fixture': CHUNK}, research_company_ids=COMPANIES, research_cutoff=CUTOFF)


FIXTURE = [
    relation('r_supply', 'ORG_SUPPLIER', 'SUPPLIES', 'CATL', status='human_approved'),
    relation('r_serve', 'CATL', 'SERVES', 'ORG_CUSTOMER'),
    relation('r_coop', 'CATL', 'COOPERATES_WITH', 'ORG_CUSTOMER'),
    relation('r_produce', 'CATL', 'PRODUCES', 'PRD_LFP', status='human_approved'),
    relation('r_compete', 'BYD', 'COMPETES_WITH', 'CATL', inference='inferred', inputs=('signal_a', 'signal_b')),
    relation('r_rejected', 'BYD', 'SERVES', 'ORG_CUSTOMER', status='rejected'),
]


@pytest.fixture
def graph():
    return IndustryGraph(build(FIXTURE))


# ---- T07 graph construction and queries -----------------------------------

def test_empty_relations_still_place_every_research_company():
    artifact = build([])
    companies = {n['entity_id']: n for n in artifact['nodes'] if n['is_research_company']}
    assert set(companies) == set(COMPANIES)
    assert {n['relation_state'] for n in companies.values()} == {'no_relations'}
    assert artifact['edges'] == []
    assert {v['status'] for v in artifact['centrality'].values()} == {'insufficient'}


def test_parallel_relations_between_one_pair_are_not_overwritten(graph):
    between = {e['relation_type'] for e in graph.filtered_edges() if {e['subject_id'], e['object_id']} == {'CATL', 'ORG_CUSTOMER'}}
    assert between == {'SERVES', 'COOPERATES_WITH'}


def test_rejected_relations_never_enter_the_graph(graph):
    assert 'r_rejected' not in graph.edges
    assert graph.artifact['excluded']['rejected'] == ['r_rejected']
    with pytest.raises(KeyError):
        graph.relation_detail('r_rejected')


def test_filter_is_edge_based_not_an_induced_subgraph():
    artifact = build([
        relation('a_b', 'CATL', 'SUPPLIES', 'BYD'), relation('b_c', 'BYD', 'SUPPLIES', 'CALB'),
        relation('a_c', 'CATL', 'COMPETES_WITH', 'CALB'),
    ])
    view = IndustryGraph(artifact).subgraph(relation_types={'SUPPLIES'})
    assert {e['relation_type'] for e in view['edges']} == {'SUPPLIES'}
    assert 'a_c' not in {e['relation_id'] for e in view['edges']}


def test_legacy_filter_no_longer_reintroduces_excluded_edges():
    # Historical audit reproduction: graph_relation_filter.
    builder = KnowledgeGraphBuilder.__new__(KnowledgeGraphBuilder)
    builder.graph = nx.DiGraph()
    builder.graph.add_edge('A', 'B', relation_type='supplier', confidence=1)
    builder.graph.add_edge('B', 'C', relation_type='supplier', confidence=1)
    builder.graph.add_edge('A', 'C', relation_type='competitor', confidence=1)
    filtered = builder.filter_graph(relation_types=['supplier'])
    assert {d['relation_type'] for _, _, d in filtered.edges(data=True)} == {'supplier'}


def test_status_and_inference_filters(graph):
    approved = {e['relation_id'] for e in graph.filtered_edges(review_statuses={'human_approved'})}
    assert approved == {'r_supply', 'r_produce'}
    assert 'r_compete' not in {e['relation_id'] for e in graph.filtered_edges(include_inferred=False)}
    companies = {n['entity_id']: n['visible_state'] for n in graph.subgraph(review_statuses={'human_approved'})['nodes'] if n['is_research_company']}
    assert companies['CATL'] == 'shown' and companies['GOTION'] == '尚无符合筛选条件的关系'


def test_supplier_only_view_has_no_competitor(graph):
    view = graph.subgraph(relation_types={'SUPPLIES'})
    assert {e['relation_type'] for e in view['edges']} == {'SUPPLIES'}


def test_supply_direction_upstream_to_downstream(graph):
    chain = graph.industry_chain()
    assert [n['entity_id'] for n in chain['upstream']['nodes']] == ['ORG_SUPPLIER']
    assert [n['entity_id'] for n in chain['downstream']['nodes']] == ['ORG_CUSTOMER']
    assert [n['entity_id'] for n in chain['products']['nodes']] == ['PRD_LFP']


def test_missing_upstream_is_reported_not_hidden():
    chain = IndustryGraph(build([relation('r_serve', 'CATL', 'SERVES', 'ORG_CUSTOMER')])).industry_chain()
    assert chain['upstream']['nodes'] == [] and chain['upstream']['status'].startswith('资料不足')


def test_competition_query_and_inference_marker(graph):
    rows = graph.neighbors('CATL', relation_types={'COMPETES_WITH'})
    assert [(r['entity_id'], r['direction'], r['inference_kind']) for r in rows] == [('BYD', 'symmetric', 'inferred')]
    assert 'inference_note' in graph.relation_detail('r_compete')


def test_no_competition_evidence_is_shown_as_absent():
    artifact = build([relation('r_serve', 'CATL', 'SERVES', 'ORG_CUSTOMER')])
    assert IndustryGraph(artifact).neighbors('CATL', relation_types={'COMPETES_WITH'}) == []


def test_future_relation_cannot_enter_graph():
    with pytest.raises(Exception) as error:
        build([relation('r_future', 'CATL', 'SERVES', 'ORG_CUSTOMER', available='2025-09-01')])
    assert 'cutoff' in str(error.value)


def test_query_date_can_narrow_but_never_exceed_cutoff(graph):
    assert graph.filtered_edges(available_by='2024-03-15') == []
    with pytest.raises(InputError):
        graph.filtered_edges(available_by='2026-01-01')


def test_unknown_entity_or_missing_evidence_fails():
    with pytest.raises(IntegrityError):
        build([relation('r_x', 'CATL', 'SERVES', 'ORG_NOT_STANDARD')])
    with pytest.raises(IntegrityError):
        build_graph_artifact(ENTITIES, [FIXTURE[1].to_dict()], [], {'chunk_fixture': CHUNK}, research_company_ids=COMPANIES, research_cutoff=CUTOFF)


def test_find_paths_returns_relation_ids(graph):
    paths = graph.find_paths('ORG_SUPPLIER', 'PRD_LFP', max_hops=3)
    assert paths[0] == [
        {'from': 'ORG_SUPPLIER', 'to': 'CATL', 'relation_id': 'r_supply', 'relation_type': 'SUPPLIES', 'review_status': 'human_approved'},
        {'from': 'CATL', 'to': 'PRD_LFP', 'relation_id': 'r_produce', 'relation_type': 'PRODUCES', 'review_status': 'human_approved'},
    ]
    assert graph.find_paths('ORG_SUPPLIER', 'PRD_LFP', max_hops=1) == []


def test_centrality_records_projection_and_is_insufficient_without_accepted_links():
    artifact = build([relation('r_serve', 'CATL', 'SERVES', 'ORG_CUSTOMER')])
    assert artifact['centrality']['accepted']['status'] == 'insufficient'
    shown = artifact['centrality']['all_shown']
    assert shown['status'] == 'computed' and 'undirected' in shown['projection']
    assert '不代表市场份额' in shown['note']
    # Isolated research companies stay in the projection: no links, only
    # PageRank's uniform teleport share.
    isolated = shown['values']['GOTION']
    assert isolated['degree'] == 0.0 and isolated['betweenness'] == 0.0
    assert isolated['pagerank'] < shown['values']['CATL']['pagerank']


# ---- T08 interaction data -------------------------------------------------

def test_graph_artifact_is_deterministic():
    assert canonical_bytes(build(FIXTURE)) == canonical_bytes(build(list(reversed(FIXTURE))))


def test_layout_positions_are_stored_and_stable():
    first, second = build(FIXTURE), build(FIXTURE)
    positions = {n['entity_id']: n['position'] for n in first['nodes']}
    assert positions == {n['entity_id']: n['position'] for n in second['nodes']}
    assert first['layout']['seed'] == second['layout']['seed']


def test_legacy_visualizer_layout_is_repeatable():
    # Historical audit reproduction: graph_layout_repeatable.
    fixture = nx.DiGraph()
    fixture.add_edge('A', 'B', relation_type='supplier')
    fixture.add_edge('A', 'C', relation_type='competitor')
    viz = CompetitionGraphVisualizer(fixture)
    figures = [viz.create_competition_network(['A', 'B', 'C']) for _ in range(2)]
    assert list(figures[0].data[-1].x) == list(figures[1].data[-1].x)


def test_relation_selection_returns_exact_evidence_and_page(graph):
    detail = graph.relation_detail('r_supply')
    assert detail['subject']['entity_id'] == 'ORG_SUPPLIER' and detail['object']['entity_id'] == 'CATL'
    item = detail['evidence'][0]
    assert item['text'] == 'synthetic page two sentence.'
    assert item['locator']['physical_pages'] == [2] and item['locator']['locator_precision'] == 'sentence'


def test_sentence_locator_uses_the_parts_that_hold_the_sentence():
    assert sentence_locator(CHUNK, 'synthetic page one sentence.')['physical_pages'] == [1]
    across = sentence_locator(CHUNK, 'sentence.\nsynthetic page two')
    assert across['physical_pages'] == [1, 2]
    unknown = sentence_locator(CHUNK, 'text not in chunk')
    assert unknown['locator_precision'] == 'chunk' and unknown['physical_pages'] == [1, 2]


def test_company_drilldown_includes_relation_ids(graph):
    view = graph.company_view('CATL')
    assert {r['relation_id'] for r in view['relations']} == {'r_supply', 'r_serve', 'r_coop', 'r_produce', 'r_compete'}
    assert view['centrality']['all_shown']['pagerank'] > 0


def test_figure_binds_relation_ids_and_styles_review_states(graph):
    view = graph.subgraph()
    figure = network_figure(view)
    midpoint = next(trace for trace in figure.data if trace.name == 'relations')
    assert sorted(midpoint.customdata) == sorted(e['relation_id'] for e in view['edges'])
    entities = next(trace for trace in figure.data if trace.name == 'entities')
    assert set(entities.customdata) == {n['entity_id'] for n in view['nodes']}
    lines = [trace for trace in figure.data if trace.mode == 'lines']
    dashes = {trace.line.dash for trace in lines}
    assert {EDGE_STYLE['human_approved']['dash'], EDGE_STYLE['candidate']['dash'], INFERRED_STYLE['dash']} <= dashes
    assert len({EDGE_STYLE[s]['dash'] for s in EDGE_STYLE} | {INFERRED_STYLE['dash']}) >= 3


def test_chain_figure_labels_missing_layers(graph):
    chain = IndustryGraph(build([relation('r_serve', 'CATL', 'SERVES', 'ORG_CUSTOMER')])).industry_chain()
    figure = chain_figure(chain)
    assert any('资料不足' in annotation.text for annotation in figure.layout.annotations)
    midpoint = next(trace for trace in figure.data if trace.name == 'relations')
    assert list(midpoint.customdata) == ['r_serve']


# ---- Pipeline integration (T25) -------------------------------------------

def test_graph_stage_builds_from_real_pipeline_artifacts(tmp_path):
    from industry_core.pipeline import build as run_build
    from industry_core.run_context import file_hash, load_research_config
    from industry_core.schemas import SCHEMA_VERSION
    content = tmp_path / 'sources/fixture.html'
    content.parent.mkdir(parents=True)
    content.write_text('<p>synthetic_fixture：宁德时代与奇瑞、吉利等客户深入合作。</p>', encoding='utf-8')
    source = {
        'document_id': 'fixture_doc', 'document_version': 'v1', 'parent_document_id': None, 'source_document_key': 'synthetic_fixture_r4',
        'title': 'synthetic_fixture', 'source_type': 'annual_report', 'source_name': 'synthetic_fixture', 'source_url': 'https://example.invalid/r4',
        'original_url': '', 'published_at': '2024-04-10', 'date_precision': 'day', 'collected_at': '2024-07-01T12:00:00+08:00',
        'company_ids': ['CATL'], 'industry_id': 'battery', 'local_path': 'sources/fixture.html', 'media_type': 'text/html',
        'sha256': file_hash(content), 'source_status': 'validated', 'authenticity_status': 'verified', 'license_note': 'synthetic_fixture',
        'content_period_start': '2023-01-01', 'content_period_end': '2023-12-31', 'provenance_kind': 'synthetic_fixture',
    }
    data = json.loads((ROOT / 'config/industry/battery_research.json').read_text(encoding='utf-8'))
    data.update(research_cutoff='2024-06-30', data_root=str(tmp_path), company_ids=['CATL'], acceptance_profile='verification')
    dictionary = json.loads((ROOT / 'data/industry/dictionaries/battery_entities_v1.json').read_text(encoding='utf-8'))
    dictionary['entities'] = [e for e in dictionary['entities'] if e['entity_id'] not in {'BYD', 'CALB', 'EVE', 'GOTION'}]
    for field, payload in (('metrics', {'metrics': []}), ('metric_catalog', {'metrics': []}), ('reviewed_relations', {'review_records': []})):
        path = tmp_path / data[field]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({'schema_version': SCHEMA_VERSION, **payload}), encoding='utf-8')
    (tmp_path / data['dictionary']).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / data['dictionary']).write_text(json.dumps(dictionary, ensure_ascii=False), encoding='utf-8')
    (tmp_path / data['manifest']).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / data['manifest']).write_text(json.dumps({'schema_version': SCHEMA_VERSION, 'documents': [source]}), encoding='utf-8')
    (tmp_path / 'research.json').write_text(json.dumps(data), encoding='utf-8')
    result = run_build(load_research_config(tmp_path / 'research.json'), run_id='r4_fixture', stage='graph')
    assert result['status'] == 'stage_succeeded' and result['published_snapshot'] is False
    stage = tmp_path / 'runs/.staging/r4_fixture'
    artifact = json.loads((stage / 'graphs/graph.json').read_text(encoding='utf-8'))['payload']
    served = {e['object_id'] for e in artifact['edges'] if e['relation_type'] == 'SERVES'}
    assert served == {'ORG_CHERY', 'ORG_GEELY'}
    assert all(e['evidence'][0]['document_id'] == 'fixture_doc' for e in artifact['edges'])
    assert json.loads((stage / 'logs/graph_summary.json').read_text(encoding='utf-8'))['payload']['companies_without_accepted_relations'] == ['CATL']
