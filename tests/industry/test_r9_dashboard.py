"""R9 UI behavior. All generated source bytes are synthetic_fixture."""
import hashlib
import json
from pathlib import Path
from unittest.mock import patch

import pytest
from streamlit.testing.v1 import AppTest

from industry_core.pipeline import build
from industry_core.run_context import load_research_config
from tests.industry.test_r6_retrieval import _project

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / 'app/industry_dashboard.py'
PAGES = ['研究任务首页', '行业全景', '竞争网络', '公司比较', '事件与政策', '证据问答', '研究报告']


@pytest.fixture(scope='module')
def project(tmp_path_factory):
    root = tmp_path_factory.mktemp('r9_synthetic_fixture')
    config_path = _project(root)
    data = json.loads(config_path.read_text(encoding='utf-8'))
    data['company_ids'] = ['CATL', 'BYD']
    data['report_periods'] = ['2023', '2023H1']
    config_path.write_text(json.dumps(data), encoding='utf-8')
    dictionary_path = root / data['dictionary']
    dictionary = json.loads((ROOT / 'data/industry/dictionaries/battery_entities_v1.json').read_text(encoding='utf-8'))
    dictionary['entities'] = [e for e in dictionary['entities'] if e['entity_id'] not in {'CALB', 'EVE', 'GOTION'}]
    dictionary_path.write_text(json.dumps(dictionary, ensure_ascii=False), encoding='utf-8')
    source_path = root / 'sources/fixture.html'
    source_path.write_text('<p>synthetic_fixture：宁德时代主要产品为动力电池系统和储能系统。</p>'
                           '<p>宁德时代与奇瑞签署供货协议。</p>'
                           '<p>2023年6月15日，宁德时代与奇瑞签署战略合作协议。</p>'
                           '<p>2025年7月27日，宁德时代拟在泰国投资建设生产基地。</p>'
                           '<p>原材料价格波动风险：锂资源价格大幅波动可能影响公司盈利能力，公司通过长协采购应对。</p>', encoding='utf-8')
    manifest_path = root / data['manifest']
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    manifest['documents'][0]['sha256'] = hashlib.sha256(source_path.read_bytes()).hexdigest()
    second = {**manifest['documents'][0], 'document_id': 'fixture_byd', 'source_document_key': 'synthetic_fixture_byd', 'company_ids': ['BYD']}
    manifest['documents'].append(second)
    manifest_path.write_text(json.dumps(manifest), encoding='utf-8')
    config = load_research_config(config_path)
    for run in ('r9_fixture_a', 'r9_fixture_b'):
        build(config, run_id=run, stage='report')
    return root, config_path


def open_app(project):
    root, config = project
    app = AppTest.from_file(str(APP), default_timeout=90).run()
    app.text_input(key='research_data_root').set_value(str(root)).run()
    if app.selectbox(key='selected_run_id').value is None:
        app.selectbox(key='selected_run_id').set_value('r9_fixture_a').run()
    if any(w.key == 'research_config_path' for w in app.text_input):
        app.text_input(key='research_config_path').set_value(str(config)).run()
    return app


def test_seven_pages_read_explicit_staging_run(project):
    with patch('socket.socket.connect', side_effect=OSError('offline synthetic_fixture')):
        app = open_app(project)
        assert not app.exception
        assert list(app.radio(key='industry_page').options) == PAGES
        assert any('未通过验收' in w.value for w in app.warning)
        for page in PAGES:
            app.radio(key='industry_page').set_value(page).run()
            assert not app.exception, (page, [e.message for e in app.exception])
            assert not app.error, (page, [e.value for e in app.error])
            assert app.selectbox(key='selected_run_id').value == 'r9_fixture_a'


def test_qa_evidence_card_source_visible_and_rerun_does_not_request(project):
    from industry_reporting.qa_engine import ResearchQAEngine
    original = ResearchQAEngine.answer
    calls = []

    def answer(self, *args, **kwargs):
        calls.append((args, kwargs))
        return original(self, *args, **kwargs)

    with patch('socket.socket.connect', side_effect=OSError('offline synthetic_fixture')), patch.object(ResearchQAEngine, 'answer', answer):
        app = open_app(project)
        app.radio(key='industry_page').set_value('证据问答').run()
        assert not calls
        app.text_input(key='iv_qa_query').set_value('宁德时代面临哪些风险？').run()
        assert not calls
        app.button(key='iv_ask').click().run()
        assert not app.exception and not app.error
        result = app.session_state['iv_result_answer']
        assert result['evidence'] and result['run_id'] == 'r9_fixture_a'
        body = '\n'.join(e.value for e in app.markdown)
        assert 'fixture_doc' in body and '2024-03-20' in body and '段落' in body
        assert '检索相关性' in body and '机器检查通过' in body
        assert '来源：未知' not in body and '0.0000' not in body
        app.run()
        app.radio(key='industry_page').set_value('研究任务首页').run()
        app.radio(key='industry_page').set_value('证据问答').run()
        assert len(calls) == 1 and calls[0][1]['user_action'] is True
        assert app.session_state['iv_result_answer'] == result


def test_graph_click_evidence_drilldown_by_relation_id(project):
    from industry_core.run_view import RunView
    root, _ = project
    view = RunView(root, 'r9_fixture_a', include_staging=True)
    edges = view.payload('graphs/graph.json')['edges']
    assert edges
    edge = edges[0]
    app = open_app(project)
    app.radio(key='industry_page').set_value('竞争网络').run()
    app.selectbox(key='iv_network_relation_id').set_value(edge['relation_id']).run()
    assert not app.exception and not app.error
    body = '\n'.join(e.value for e in app.markdown)
    assert '关系详情' in '\n'.join(e.value for e in app.subheader)
    assert edge['evidence'][0]['document_id'] in body and '定位：段落' in body
    assert 'N/A（未参与检索）' in body
    app.selectbox(key='iv_network_entity_id').set_value('CATL').run()
    assert any('公司指标联动' in e.value for e in app.markdown)
    app.multiselect(key='iv_network_statuses').set_value(['human_approved']).run()
    assert app.selectbox(key='iv_network_relation_id').value is None
    assert not any('关系详情' in e.value for e in app.subheader)


def test_event_timeline_planned_sources_and_filters(project):
    app = open_app(project)
    app.radio(key='industry_page').set_value('事件与政策').run()
    choices = [x for x in app.selectbox(key='iv_event_id').options if x != 'None']
    assert choices
    app.selectbox(key='iv_event_id').set_value(choices[0]).run()
    assert not app.exception and not app.error
    assert any('fixture_doc' in e.value for e in app.markdown)
    table = app.dataframe[0].value
    assert '计划' in set(table['状态']) and '不确定' in set(table['影响'])
    app.text_input(key='iv_event_end').set_value('2023-12-31').run()
    assert all(str(x)[:10] <= '2023-12-31' for x in app.dataframe[0].value['事件日期'])
    app.multiselect(key='iv_event_subjects').set_value(['BYD']).run()
    assert all('BYD' in x for x in app.dataframe[0].value.get('主体', []))


def test_report_export_survives_widget_rerun_download_and_page_navigation(project):
    from streamlit.runtime.memory_media_file_storage import MemoryMediaFileStorage
    from industry_reporting.report_builder import ReportBuilder
    original_store, original_build = MemoryMediaFileStorage.load_and_get_id, ReportBuilder.build
    served, builds = {}, []

    def store(self, path_or_data, mimetype, kind, filename=None):
        file_id = original_store(self, path_or_data, mimetype, kind, filename)
        if filename:
            served[filename] = (self._files_by_id[file_id].content, file_id)
        return file_id

    def generate(self, **kwargs):
        builds.append(kwargs)
        return original_build(self, **kwargs)

    with patch.object(MemoryMediaFileStorage, 'load_and_get_id', store), patch.object(ReportBuilder, 'build', generate), patch('socket.socket.connect', side_effect=OSError('offline synthetic_fixture')):
        app = open_app(project)
        app.radio(key='industry_page').set_value('研究报告').run()
        assert not app.get('download_button')
        app.button(key='iv_generate_report').click().run()
        assert not app.exception and not app.error
        report_id = app.session_state['iv_result_report']['report_id']
        exports = app.session_state['iv_result_exports']
        expected = {name: hashlib.sha256(content).hexdigest() for name, (_, content) in exports.items()}

        def verify_downloads():
            buttons = app.get('download_button')
            assert len(buttons) == 3
            for button in buttons:
                name = button.proto.label.removeprefix('下载 ')
                content, file_id = served[name]
                assert content and hashlib.sha256(content).hexdigest() == expected[name]
                assert file_id in button.proto.url
                assert report_id.encode() in content and b'r9_fixture_a' in content
            return buttons

        verify_downloads()
        app.run()
        buttons = verify_downloads()
        states = app._tree.get_widget_states()
        states.widgets.add(id=buttons[0].proto.id, trigger_value=True)
        app._run(widget_state=states)
        verify_downloads()
        app.radio(key='industry_page').set_value('行业全景').run()
        app.radio(key='industry_page').set_value('研究报告').run()
        verify_downloads()
        assert app.session_state['iv_result_report']['report_id'] == report_id and len(builds) == 1


@pytest.mark.parametrize('change', ['run', 'companies', 'cutoff', 'periods'])
def test_fact_scope_switch_clears_answers_reports_and_downloads(project, change):
    app = open_app(project)
    app.radio(key='industry_page').set_value('研究报告').run()
    app.button(key='iv_generate_report').click().run()
    assert app.get('download_button')
    app.session_state['iv_result_answer'] = {'run_id': 'r9_fixture_a', 'synthetic_fixture': True}
    if change == 'run':
        app.selectbox(key='selected_run_id').set_value('r9_fixture_b').run()
    elif change == 'companies':
        app.multiselect(key='scope_companies').set_value(['CATL']).run()
    elif change == 'cutoff':
        app.text_input(key='scope_cutoff').set_value('2024-03-01').run()
    else:
        app.multiselect(key='scope_periods').set_value(['2023']).run()
    assert not app.get('download_button')
    assert 'iv_result_report' not in app.session_state and 'iv_result_answer' not in app.session_state


def test_expanding_cutoff_fails_and_drops_stale_results(project):
    app = open_app(project)
    app.session_state['iv_result_report'] = {'run_id': 'r9_fixture_a'}
    app.text_input(key='scope_cutoff').set_value('2025-01-01').run()
    assert app.error and 'iv_result_report' not in app.session_state


def test_graph_selection_uses_real_trace_ids_not_client_text(project):
    from industry_core.dashboard_service import DashboardData, selected_object
    from industry_core.run_view import RunView
    from industry_visualization.competition_graph import network_figure
    root, _ = project
    view = RunView(root, 'r9_fixture_a', include_staging=True)
    data = DashboardData(view, companies=view.context.company_ids, cutoff=view.context.research_cutoff, periods=view.context.report_periods)
    figure = network_figure(data.graph().subgraph(company_ids=data.companies))
    for index, trace in enumerate(figure.data):
        if trace.name in ('relations', 'entities') and len(trace.customdata):
            selection = {'selection': {'points': [{'curve_number': index, 'point_index': 0, 'customdata': 'forged_client_id'}]}}
            assert selected_object(figure, selection) == ('relation' if trace.name == 'relations' else 'entity', trace.customdata[0])
    assert selected_object(figure, {'selection': {'points': [{'curve_number': 999, 'point_index': 0}]}}) is None


def test_tightened_cutoff_filters_graph_events_and_evidence(project):
    from industry_core.dashboard_service import DashboardData
    from industry_core.run_view import RunView
    from industry_core.errors import IndustryError
    from industry_visualization.evidence_cards import adapt_evidence
    root, _ = project
    view = RunView(root, 'r9_fixture_a', include_staging=True)
    data = DashboardData(view, companies=view.context.company_ids, cutoff='2024-03-01', periods=view.context.report_periods)
    assert not data.graph().edges and not data.events()[0]
    first = next(iter(data.chunks.values()))
    with pytest.raises(IndustryError):
        adapt_evidence({'chunk_id': first['chunk_id']}, run_id=view.context.run_id, cutoff=data.cutoff, chunks=data.chunks, sources=data.sources)


@pytest.mark.parametrize('tamper', ['run', 'document', 'quote', 'locator', 'source_url'])
def test_evidence_adapter_rejects_wrong_binding_and_location(project, tamper):
    from industry_core.dashboard_service import DashboardData
    from industry_core.run_view import RunView
    from industry_core.errors import IndustryError
    from industry_visualization.evidence_cards import adapt_evidence
    from retrieval.search_engine import _ref
    root, _ = project
    view = RunView(root, 'r9_fixture_a', include_staging=True)
    data = DashboardData(view, companies=view.context.company_ids, cutoff=view.context.research_cutoff, periods=view.context.report_periods)
    chunk = next(iter(data.chunks.values()))
    source = data.sources[(chunk['document_id'], chunk['document_version'])]
    row = {'chunk_id': chunk['chunk_id'], 'run_id': view.context.run_id, 'text': chunk['text'], 'source_ref': _ref(source, chunk).to_dict()}
    if tamper == 'run': row['run_id'] = 'other_run'
    elif tamper == 'document': row['source_ref']['document_id'] = 'fake_doc'
    elif tamper == 'quote': row['text'] = 'forged synthetic_fixture quote'
    elif tamper == 'locator': row['source_ref']['locator'] = {'type': 'pdf', 'physical_page_start': 999}
    else: row['source_ref']['source_url'] = 'https://example.invalid/forged'
    with pytest.raises(IndustryError):
        adapt_evidence(row, run_id=view.context.run_id, cutoff=data.cutoff, chunks=data.chunks, sources=data.sources)


def test_byte_tampering_invalidates_cached_run_even_with_preserved_mtime(project, tmp_path):
    import os
    import shutil
    from industry_core.run_view import RunView, run_digest
    from industry_core.errors import IndustryError
    root, _ = project
    folder = tmp_path / 'runs/.staging/r9_fixture_a'
    shutil.copytree(root / 'runs/.staging/r9_fixture_a', folder)
    before = run_digest(tmp_path, 'r9_fixture_a', include_staging=True)
    path = folder / 'graphs/graph.json'
    stat = path.stat()
    raw = path.read_bytes().replace(b'candidate', b'rejected ', 1)
    assert raw != path.read_bytes()
    path.write_bytes(raw)
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    assert before != run_digest(tmp_path, 'r9_fixture_a', include_staging=True)
    with pytest.raises(IndustryError):
        RunView(tmp_path, 'r9_fixture_a', include_staging=True)


@pytest.mark.parametrize('transform', ['原始值', '同比', '环比', '分位数'])
def test_comparison_shows_six_metrics_units_missing_reasons_and_formula(project, transform):
    app = open_app(project)
    app.radio(key='industry_page').set_value('公司比较').run()
    app.selectbox(key='iv_compare_transform').set_value(transform).run()
    assert not app.exception and not app.error
    table = app.dataframe[0].value
    assert len(set(table['指标'])) == 6 and set(table['公司']) == {'CATL', 'BYD'}
    assert {'单位', '口径', '缺失/不可比原因', '公式', '输入已核实', '本期原始值', '基期原始值'} <= set(table.columns)
    assert table['值'].isna().all() and table['缺失/不可比原因'].str.len().min() > 0


def test_valid_period_selection_and_company_count_limit(project):
    app = open_app(project)
    app.radio(key='industry_page').set_value('公司比较').run()
    app.selectbox(key='iv_compare_period').set_value('2023H1').run()
    assert not app.error and set(app.dataframe[0].value['期间']) == {'2023H1'}
    app.multiselect(key='scope_companies').set_value(['CATL']).run()
    assert not app.dataframe and any('2–5' in e.value for e in app.info)


def test_completed_snapshot_uses_same_offline_qa_reader(project, tmp_path):
    import shutil
    from industry_core.dashboard_service import DashboardData
    from industry_core.run_view import RunView
    from industry_core.snapshot_store import SnapshotStore
    from industry_core.run_context import read_json
    root, config_path = project
    shutil.copytree(root, tmp_path / 'synthetic_fixture')
    target = tmp_path / 'synthetic_fixture'
    config = json.loads((target / 'research.json').read_text())
    config['data_root'] = str(target)
    (target / 'research.json').write_text(json.dumps(config), encoding='utf-8')
    from industry_core.pipeline import build
    from industry_core.run_context import load_research_config
    # New runs require actual canonical verification even for synthetic_fixture data.
    build(load_research_config(target / 'research.json'), run_id='r9_fixture_completed')
    view = RunView(target, 'r9_fixture_completed')
    assert view.context.run_status == 'completed' and not view.is_staging
    data = DashboardData(view, companies=view.context.company_ids, cutoff=view.context.research_cutoff, periods=view.context.report_periods)
    with patch('socket.socket.connect', side_effect=OSError('offline synthetic_fixture')):
        qa = data.qa(data.config(target / 'research.json'), 'offline')
        answer = qa.answer('宁德时代主要产品', company_ids=('CATL',))
    assert answer.evidence and answer.execution['effective_mode'] == 'local_template'


def test_explicit_legacy_adapter_keeps_real_source_and_does_not_use_confidence_as_score(project):
    from industry_core.dashboard_service import DashboardData
    from industry_core.run_view import RunView
    from industry_visualization.evidence_cards import adapt_evidence
    root, _ = project
    view = RunView(root, 'r9_fixture_a', include_staging=True)
    data = DashboardData(view, companies=view.context.company_ids, cutoff=view.context.research_cutoff, periods=view.context.report_periods)
    chunk = next(iter(data.chunks.values()))
    legacy = {'source_document': chunk['document_id'], 'chunk_id': chunk['chunk_id'], 'text': chunk['text'], 'confidence': 0.97}
    card = adapt_evidence(legacy, run_id=view.context.run_id, cutoff=data.cutoff, chunks=data.chunks, sources=data.sources)
    assert card['document_id'] == chunk['document_id'] and card['relevance'] is None
    assert card['verification_status'] == 'not_checked' and card['location'].startswith('段落')
