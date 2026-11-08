"""V2 seven-page workbench. Results belong to one explicit run and fact scope."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import streamlit as st

from industry_core.dashboard_service import DashboardData, selected_object
from industry_core.date_policy import instant, publication_available
from industry_core.errors import IndustryError, InputError
from industry_core.run_context import file_hash
from industry_core.run_view import RunView, available_runs, run_digest
from industry_visualization.evidence_cards import display_cards

ROOT = Path(__file__).resolve().parents[1]
PAGES = ('研究任务首页', '行业全景', '竞争网络', '公司比较', '事件与政策', '证据问答', '研究报告')


@st.cache_resource(show_spinner=False)
def load_view(root, run_id, digest, include_staging):
    return RunView(root, run_id, include_staging=include_staging)


@st.cache_resource(show_spinner=False)
def load_qa(root, run_id, digest, include_staging, config_path, config_hash, companies, cutoff, periods, mode):
    view = load_view(root, run_id, digest, include_staging)
    data = DashboardData(view, companies=companies, cutoff=cutoff, periods=periods)
    config = data.config(config_path)
    return data.qa(config, mode)


def clear_results():
    for key in list(st.session_state):
        if str(key).startswith('iv_'):
            del st.session_state[key]


def cards(data, records, statuses=None):
    display_cards(records, run_id=data.context.run_id, cutoff=data.cutoff, chunks=data.chunks, sources=data.sources, statuses=statuses)


def qa_engine(data, config_path, mode='offline'):
    data.config(config_path)
    return load_qa(str(data.view.data_root), data.context.run_id, data.view.digest, data.view.is_staging, str(config_path),
                   file_hash(config_path), data.companies, data.cutoff, data.periods, mode)


def home(data):
    st.header('研究任务首页')
    view = data.view
    if view.has('processed/chunks.json'):
        sources = [s for s in data.sources.values() if set(s['company_ids']) & set(data.companies)
                   and publication_available(s['published_at'], s['date_precision']) <= instant(data.cutoff)]
        chunks = [c for c in data.chunks.values() if set(c['company_ids']) & set(data.companies) and data.available_chunk(c['chunk_id'])]
        a, b, c = st.columns(3)
        a.metric('当前范围来源文档', len(sources))
        b.metric('当前范围片段', len(chunks))
        c.metric('当前范围公司', len(data.companies))
        st.write('资料类型：' + ', '.join(sorted({s['provenance_kind'] for s in sources})))
    else:
        st.info('本运行尚未构建解析产物；元数据可查，业务页面按缺失阶段提示。')
    full_scope = (data.companies == view.context.company_ids and data.periods == view.context.report_periods and data.cutoff == view.context.research_cutoff)
    for path, title in [('logs/finance_summary.json', '原运行财务构建摘要'), ('logs/graph_summary.json', '原运行图谱构建摘要'), ('logs/report_summary.json', '原运行报告构建摘要')]:
        if full_scope and view.has(path):
            with st.expander(title):
                st.json(view.payload(path))
    with st.expander('运行与阶段记录'):
        st.json(view.context.to_dict())
        logs = sorted(k for k in view.manifest['artifacts'] if k.startswith('logs/build_'))
        if logs:
            st.json(view.payload(logs[-1]))
        if view.has('evaluation/acceptance.json'):
            st.json(view.payload('evaluation/acceptance.json'))
        else:
            st.write('验收状态：未执行；不显示验收通过率。')


def graph_page(data, config_path, chain=False):
    from industry_visualization.competition_graph import NODE_SIZE_NOTE, legend_rows, network_figure
    from industry_visualization.industry_map import chain_figure
    st.header('行业全景' if chain else '竞争网络')
    graph = data.graph()
    prefix = 'iv_chain' if chain else 'iv_network'
    types = sorted({e['relation_type'] for e in graph.edges.values()})
    chosen_types = st.multiselect('关系类型（空选表示全部）', types, key=prefix + '_types')
    statuses = st.multiselect('审核状态', ['candidate', 'auto_accepted', 'human_approved'], default=['candidate', 'auto_accepted', 'human_approved'], key=prefix + '_statuses')
    inferred = st.checkbox('显示程序推断', value=True, key=prefix + '_inferred')
    planned = st.checkbox('显示计划/条件关系', value=True, key=prefix + '_planned')
    filters = dict(company_ids=data.companies, relation_types=chosen_types or None, review_statuses=set(statuses),
                   include_inferred=inferred, include_planned=planned, available_by=data.cutoff)
    view = graph.industry_chain(**filters) if chain else graph.subgraph(**filters)
    figure = chain_figure(view) if chain else network_figure(view)
    event = st.plotly_chart(figure, key=prefix + '_plot', on_select='rerun', selection_mode='points', width='stretch')
    st.caption(NODE_SIZE_NOTE if not chain else '上游 → 研究公司 → 产品/下游；节点大小固定，候选关系不等于已核实事实。')
    st.caption('中心性仅为图结构线索，不代表市场份额；候选虚线、推断点线、已审实线。可点击节点或边的菱形中点。')
    st.dataframe(legend_rows(), hide_index=True)
    edges = view['edges']
    visible = {e['relation_id']: e for e in edges}
    nodes = {n['entity_id']: n for layer in ('upstream', 'midstream', 'products', 'downstream') for n in view[layer]['nodes']} if chain else {n['entity_id']: n for n in view['nodes']}
    token = json.dumps(dict(event.get('selection', {})), sort_keys=True, default=str)
    if token != st.session_state.get(prefix + '_seen_selection'):
        st.session_state[prefix + '_seen_selection'] = token
        selected = selected_object(figure, event)
        if selected:
            kind, item = selected
            if kind == 'relation' and item in visible:
                st.session_state[prefix + '_relation_id'] = item
            elif kind == 'entity' and item in nodes:
                st.session_state[prefix + '_entity_id'] = item
    for key, allowed in [(prefix + '_relation_id', visible), (prefix + '_entity_id', nodes)]:
        if st.session_state.get(key) not in allowed:
            st.session_state[key] = None
    entity_id = st.selectbox('按 entity_id 查看节点', [None, *sorted(nodes)], key=prefix + '_entity_id')
    if entity_id:
        st.subheader('节点详情 · ' + nodes[entity_id]['name'])
        st.json({k: nodes[entity_id].get(k) for k in ('entity_id', 'name', 'entity_type', 'aliases', 'codes')})
        related = [e for e in edges if entity_id in (e['subject_id'], e['object_id'])]
        st.dataframe([{'relation_id': e['relation_id'], '类型': e['relation_type'], '审核': e['review_status']} for e in related], hide_index=True)
        if related:
            cards(data, related[0]['evidence'][:2])
        if entity_id in data.companies:
            try:
                calculator = data.calculator(data.config(config_path))
                period = data.periods[-1]
                st.write(f'公司指标联动 · {entity_id} · {period} · {data.context.comparison_scope}')
                rows = [calculator.period_value(entity_id, code, data.context.comparison_scope, period) for code in calculator.catalog.first_batch()]
                st.json(rows)
            except IndustryError as error:
                st.info(f'指标联动尚不可用：{error}')
    relation_id = st.selectbox('按 relation_id 查看关系（与图选择等价）', [None, *sorted(visible)], key=prefix + '_relation_id')
    if relation_id:
        from knowledge.graph_queries import IndustryGraph
        filtered = IndustryGraph({**graph.artifact, 'edges': edges})
        detail = filtered.relation_detail(relation_id)
        st.subheader('关系详情 · ' + relation_id)
        st.json({k: detail.get(k) for k in ('relation_id', 'subject_id', 'relation_type', 'object_id', 'review_status', 'inference_kind', 'modality', 'available_at', 'confidence', 'same_type_relation_count')})
        if detail.get('inference_note'):
            st.warning(detail['inference_note'])
        cards(data, detail['evidence'])
    if not edges:
        st.info('资料不足：当前筛选条件下没有关系。')


def comparison(data, config_path):
    from industry_core.schemas import MetricRequest
    from industry_finance.calculations import compare_companies
    from industry_visualization.company_compare import score_radar
    st.header('公司比较')
    if not 2 <= len(data.companies) <= 5:
        st.info('请在侧栏选择 2–5 家公司。')
        return
    calculator = data.calculator(data.config(config_path))
    period = st.selectbox('比较期间', data.periods, key='iv_compare_period')
    transform = st.selectbox('展示口径', ['原始值', '同比', '环比', '分位数'], key='iv_compare_transform')
    tables = []
    for code in calculator.catalog.first_batch():
        request = MetricRequest(company_ids=data.companies, metric_code=code, period=period, scope=data.context.comparison_scope,
                                currency='CNY' if calculator.catalog.unit_system(code).get('requires_currency') else None)
        table = compare_companies(calculator, request, transform='yoy' if transform == '同比' else 'level')
        if transform == '环比':
            table['rows'] = [calculator.qoq(c, code, request.scope, period) for c in data.companies]
            table.update(transform='qoq', ranking=None, ranking_reason='环比按紧邻单季计算；此视图不提供跨公司排名')
        rows = table['rows']
        percentiles = {}
        if transform == '分位数' and all(r['status'] == 'computed' for r in rows) and len({(r['unit'], r['currency']) for r in rows}) == 1:
            from decimal import Decimal
            values = [Decimal(r['value']) for r in rows]
            for row in rows:
                value = Decimal(row['value'])
                rank = sum(v < value for v in values) + (sum(v == value for v in values) + 1) / 2
                percentiles[row['company_id']] = round(rank / len(values) * 100, 2)
        for row in rows:
            tables.append({'公司': row['company_id'], '指标': calculator.catalog.metric(code)['name'], '期间': period,
                           '值': row['value'], '单位': row['unit'], '币种': row['currency'], '口径': request.scope,
                           '状态': row['status'], '缺失/不可比原因': row['reason'], '公式': row['expression'],
                           '输入已核实': row['inputs_verified'], '数值分位数': percentiles.get(row['company_id']),
                           '本期原始值': row.get('current_value', row['value']), '基期原始值': row.get('base_value'), '基期': row.get('base_period'),
                           'metric_id': ', '.join(i['metric_id'] for i in row['inputs'])})
        with st.expander(calculator.catalog.metric(code)['name'] + ' · 计算与来源'):
            st.json(table)
            for row in rows:
                for item in row['inputs']:
                    st.write(f'{item["metric_id"]} · {item["source_document_id"]} · {item["source_document_version"]}')
                    st.json(item['source_locator'])
    st.dataframe(tables, hide_index=True)
    st.caption('集团合并口径不等同电池业务。分位数在同单位的完整可比组内计算，只表示数值位置；缺失不填 0。')
    scores = data.scores(calculator, period)
    st.plotly_chart(score_radar(scores), key='iv_score_radar', width='stretch')
    with st.expander('评分维度、有效权重和输入'):
        st.json(scores)


def events_page(data):
    from industry_visualization.event_timeline import event_figure
    st.header('事件与政策')
    all_events, evidence = data.events()
    types = st.multiselect('事件类型', sorted({e['event_type'] for e in all_events}), key='iv_event_types')
    extra = sorted({s for e in all_events for s in e['subject_ids']} - set(data.companies))
    subjects = st.multiselect('事件主体', [*data.companies, *extra], key='iv_event_subjects')
    dates = [e['event_time'][:10] for e in all_events if e.get('event_time')]
    start = st.text_input('事件时间起始（可选）', key='iv_event_start')
    end = st.text_input('事件时间结束（可选）', key='iv_event_end')
    for value in (start, end):
        if value:
            instant(value)
    if start and end and instant(start) > instant(end):
        raise InputError('事件时间起始不得晚于结束')
    rows, _ = data.events(types=types, subjects=subjects, start=start or None, end=end or None)
    st.caption('事件时间与披露时间分开：已公开的计划日期可以晚于截止；影响方向不确定，均为候选，非人工审核结论。')
    figure = event_figure(rows)
    event = st.plotly_chart(figure, key='iv_events_plot', on_select='rerun', selection_mode='points', width='stretch')
    ids = {e['event_id']: e for e in rows}
    token = json.dumps(dict(event.get('selection', {})), sort_keys=True, default=str)
    if token != st.session_state.get('iv_event_seen'):
        st.session_state['iv_event_seen'] = token
        selection = selected_object(figure, event)
        if selection and selection[1] in ids:
            st.session_state['iv_event_id'] = selection[1]
    if st.session_state.get('iv_event_id') not in ids:
        st.session_state['iv_event_id'] = None
    st.dataframe([{'event_id': e['event_id'], '事件日期': e['event_time'], '类型': e['event_type'],
                   '主体': ', '.join(e['subject_ids']), '对象': ', '.join(e.get('affected_ids', ())), '范围': e.get('scope_note'),
                   '状态': '计划' if e['status'] == 'planned' else '已发生', '影响': '不确定'} for e in rows], hide_index=True)
    selected = st.selectbox('按 event_id 查看来源', [None, *sorted(ids)], key='iv_event_id')
    if selected:
        st.json(ids[selected])
        cards(data, [evidence[i] for i in ids[selected]['evidence_ids']])
    if not rows:
        st.info('资料不足：当前条件下没有可用事件；未采集独立政策资料时不补造政策事件。')


def questions(data, config_path):
    st.header('证据问答')
    mode = st.selectbox('请求模式', ['offline', 'demo_hybrid', 'research_full'], key='iv_qa_mode')
    query = st.text_input('研究问题', key='iv_qa_query')
    st.caption('仅点击“提问”发起问答。原文片段机器检查通过不等于已确认回答了问题。')
    if st.button('提问', key='iv_ask'):
        engine = qa_engine(data, config_path, mode)
        mentioned = engine.search.understand(query)['research_companies']
        if set(mentioned) - set(data.companies):
            raise InputError('问题公司超出当前选择范围')
        answer = engine.answer(query, company_ids=tuple(mentioned or data.companies), user_action=True).to_dict()
        st.session_state['iv_result_answer'] = answer
    answer = st.session_state.get('iv_result_answer')
    if answer:
        st.caption('已保存回答的问题：' + answer['question'])
        st.subheader('结论')
        st.text(answer['answer'])
        st.write('回答状态：' + answer['answer_status'])
        if answer['answer_status'] == 'evidence_retrieved_unconfirmed':
            st.warning('已检索原文但尚未确认其充分回答问题；机器通过不代表语义或人工确认。')
        st.write(f'有效模式：{answer["execution"]["effective_mode"]}；耗时：{answer["timings_ms"]["total"]:.1f} ms')
        with st.expander('程序事实、检查与执行上下文', expanded=True):
            st.json({'程序事实': answer['facts'], '检查统计': answer['check_summary'], '执行': answer['execution']})
        st.write('不确定性及缺失条件')
        st.json(answer['uncertainties'] + answer['missing_conditions'])
        statuses = {}
        order = {'passed': 0, 'not_checked': 1, 'requires_review': 2, 'insufficient': 3, 'failed': 4}
        for claim in answer['claims']:
            for eid in claim['evidence_ids']:
                previous = statuses.get(eid, 'passed')
                statuses[eid] = max((previous, claim['check_status']), key=lambda s: order.get(s, 1))
        cards(data, answer['evidence'], statuses)
        with st.expander('逐 Claim 检查'):
            st.json(answer['claims'])


def reports(data, config_path):
    from industry_reporting.report_render import export_bundle, to_markdown
    st.header('研究报告')
    st.caption('生成的是离线结构化报告。页面重跑或切换页面保留同一 report_id；切运行或事实范围会清空。')
    if st.button('生成报告', key='iv_generate_report'):
        config = data.config(config_path)
        calculator = data.calculator(config)
        report = data.report(qa_engine(data, config_path), calculator)
        files, manifest = export_bundle(report)
        st.session_state['iv_result_report'] = report
        st.session_state['iv_result_exports'] = files
        st.session_state['iv_result_export_manifest'] = manifest
    report = st.session_state.get('iv_result_report')
    if report:
        st.write(f'report_id：{report["report_id"]}；run_id：{report["run_id"]}；状态：{report["state"]}')
        for name, (media, content) in st.session_state['iv_result_exports'].items():
            digest = hashlib.sha256(content).hexdigest()
            st.caption(f'{name} · {len(content)} 字节 · SHA-256 {digest}')
            st.download_button('下载 ' + name, data=content, file_name=name, mime=media, key='iv_download_' + name, on_click='rerun')
        with st.expander('报告正文', expanded=True):
            st.markdown(to_markdown(report))
        for section in report['sections']:
            with st.expander(section['title'] + ' · Claim 与来源'):
                st.json(section['claims'])
                statuses = {eid: c['check_status'] for c in section['claims'] for eid in c['evidence_ids']}
                cards(data, section['evidence'], statuses)


def main():
    st.set_page_config(page_title='行业研究工作台', page_icon='📊', layout='wide')
    st.title('行业研究工作台')
    st.sidebar.markdown('**Industry Insight · V2**')
    legacy = st.sidebar.checkbox('查看历史未核验样例（仅调试）', value=False, key='legacy_unverified')
    if legacy:
        st.warning('legacy_unverified：历史样例不进入 V2 研究；原页面源码保留在 R9/before，不升级旧数据状态。')
        return
    root = Path(st.sidebar.text_input('研究数据目录', value=str(ROOT / 'data/industry'), key='research_data_root')).resolve()
    if st.session_state.get('picker_root') != str(root):
        st.session_state.pop('selected_run_id', None)
        st.session_state['picker_root'] = str(root)
    include_staging = st.sidebar.checkbox('允许查看暂存运行（未通过验收）', value=True, key='include_staging_runs')
    runs = available_runs(root, include_staging=include_staging)
    if not runs:
        clear_results()
        st.info('尚无已完成的 V2 快照或可查看的暂存运行，请先登记资料并构建。')
        return
    if st.session_state.get('selected_run_id') not in runs:
        st.session_state.pop('selected_run_id', None)
    selected = st.sidebar.selectbox('固定研究运行', runs, index=0 if len(runs) == 1 else None, key='selected_run_id')
    if selected is None:
        clear_results()
        st.info('请明确选择一个固定 run_id。')
        return
    try:
        digest = run_digest(root, selected, include_staging=include_staging)
        view = load_view(str(root), selected, digest, include_staging)
        binding = (str(root), selected, digest)
        if st.session_state.get('run_binding') != binding:
            clear_results()
            for key in ('scope_companies', 'scope_periods', 'scope_cutoff'):
                st.session_state.pop(key, None)
            st.session_state['run_binding'] = binding
        if view.is_staging:
            st.warning(f'暂存运行 · {view.context.run_status}（构建中/未通过验收）· 禁止作为 completed 正式快照使用')
        if view.context.acceptance_profile == 'verification':
            st.warning('修复验证快照 / verification；不等同 minimal/full 或 M1/M2 验收通过。')
        st.caption(f'run_id：{selected} · profile：{view.context.acceptance_profile} · 运行状态：{view.context.run_status} · 快照哈希：{digest[:16]}')
        st.write(f'研究截止：{view.context.research_cutoff}；报告期：{", ".join(view.context.report_periods)}')
        companies = st.sidebar.multiselect('事实范围公司（比较页 2–5 家）', view.context.company_ids, default=list(view.context.company_ids), key='scope_companies')
        periods = st.sidebar.multiselect('事实范围报告期', view.context.report_periods, default=list(view.context.report_periods), key='scope_periods')
        cutoff = st.sidebar.text_input('查询截止（只能收紧）', value=view.context.research_cutoff, key='scope_cutoff')
        scope = (tuple(companies), tuple(periods), cutoff)
        if st.session_state.get('fact_scope') != scope:
            clear_results()
            st.session_state['fact_scope'] = scope
        data = DashboardData(view, companies=companies, cutoff=cutoff, periods=periods)
        config_path = Path(st.sidebar.text_input('研究配置文件（计算/问答使用）', value=str(ROOT / 'config/industry/battery_r6_verification.json'), key='research_config_path')).resolve()
        page = st.sidebar.radio('页面', PAGES, key='industry_page')
        if page == PAGES[0]:
            home(data)
        elif page == PAGES[1]:
            graph_page(data, config_path, chain=True)
        elif page == PAGES[2]:
            graph_page(data, config_path)
        elif page == PAGES[3]:
            comparison(data, config_path)
        elif page == PAGES[4]:
            events_page(data)
        elif page == PAGES[5]:
            questions(data, config_path)
        else:
            reports(data, config_path)
    except IndustryError as error:
        clear_results()
        st.error(f'运行完整性检查/输入检查未通过：{error}')
    except (OSError, ValueError, KeyError):
        clear_results()
        st.error('运行资料或配置不可用，请检查所选运行的阶段产物与配置路径。')
