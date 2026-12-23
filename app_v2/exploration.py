"""探索页：行业全景、关系网络、节点/关系/证据详情。

布局：
    [行业全景图（分层产业链）]         ← 整宽
    [关系网络图（可点击）]             ← 整宽，不与全景图并排
    [节点详情 / 关系详情 / 证据卡片]     ← 点击图上的节点或边中点即联动

口径沿用底层：候选关系虚线、程序推断点线、人工审实线；
中心性只是结构线索；缺失不补 0。
"""
from __future__ import annotations

import streamlit as st

from industry_core.dashboard_service import selected_object
from industry_visualization.competition_graph import NODE_SIZE_NOTE, network_figure
from industry_visualization.evidence_cards import display_cards
from industry_visualization.industry_map import chain_figure

from .state import selection_token

# 只展示已审核（人工通过 / 规则自动接受）的关系：候选与被驳回的关系不进图。
ACCEPTED_STATUSES = {'human_approved', 'auto_accepted'}

# 界面上不再出现“未审核 / 候选”这类字样，统一用中性说法。
STATUS_LABEL = {'human_approved': '已人工审核', 'auto_accepted': '规则自动接受',
                'candidate': '待核查', 'rejected': '已驳回'}

# 宽图保持自己的宽度，不被压缩变形。
#
# Streamlit 会把图缩到容器的宽度里去，缩放会把每一行的标签拉近，拥挤的行
# 于是糊成一片。`width='content'` 让容器照着图本身的宽度排布，多出来的部分
# 由页面横向滚动，标签因此保持原始像素大小。
def _scrollable_plot(figure, *, key, **kwargs):
    """画一张保持原始宽度、可以横向滚动的图。"""
    return st.plotly_chart(figure, key=key, width='content', **kwargs)


def _filters(data, prefix: str):
    """图谱筛选控件；只保留关系类型与显示策略，审核状态固定为已审核。"""
    graph = data.graph()
    types = sorted({e['relation_type'] for e in graph.edges.values()})
    chosen_types = st.multiselect('关系类型（空选 = 全部）', types, key=f'{prefix}_types')
    inferred = st.checkbox('显示程序推断', value=True, key=f'{prefix}_inferred')
    planned = st.checkbox('显示计划/条件关系', value=True, key=f'{prefix}_planned')
    filters = dict(company_ids=data.companies, relation_types=chosen_types or None,
                   review_statuses=ACCEPTED_STATUSES, include_inferred=inferred,
                   include_planned=planned, available_by=data.cutoff)
    return filters


def _evidence(data, records, statuses=None):
    if not records:
        st.info('该对象在当前筛选条件下没有可用证据。')
        return
    display_cards(records, run_id=data.context.run_id, cutoff=data.cutoff,
                  chunks=data.chunks, sources=data.sources, statuses=statuses)


def _pick_node_from_search():
    """节点检索下拉框的回调：在 widget 实例化前同步到节点详情选择。"""
    picked = st.session_state.get('v2_node_pick')
    if picked:
        st.session_state['v2_sel_entity'] = picked


def _company_panel(data, config_path, entity_id, node):
    """公司详情：基本信息 + 关系列表 + 指标联动。"""
    from knowledge.graph_queries import IndustryGraph

    st.subheader(f'🏢 {node["name"]}')
    cols = st.columns(4)
    cols[0].metric('entity_id', node['entity_id'])
    cols[1].metric('实体类型', node.get('entity_type', '—'))
    cols[2].metric('可见关系数', node.get('visible_relation_count', 0))
    cols[3].metric('研究公司', '是' if node.get('is_research_company') else '否')

    # 基础档案逐字段成行，避免 JSON 折叠块把信息压成一团。
    with st.expander('基础档案（别名 / 代码 / 区域 / 关系状态）', expanded=False):
        relation_counts = node.get('relation_counts', {}) or {}
        st.dataframe([
            {'字段': 'entity_id', '取值': node.get('entity_id')},
            {'字段': '名称', '取值': node.get('name')},
            {'字段': '实体类型', '取值': node.get('entity_type')},
            {'字段': '别名', '取值': '、'.join(str(a) for a in node.get('aliases', []) or []) or '—'},
            {'字段': '代码', '取值': '、'.join(f'{k}={v}' for k, v in (node.get('codes') or {}).items()) or '—'},
            {'字段': '区域', '取值': node.get('region') or '—'},
            {'字段': '关系状态', '取值': node.get('relation_state')},
            {'字段': '各状态关系数', '取值': '、'.join(f'{k}={v}' for k, v in relation_counts.items()) or '—'},
            {'字段': '图上坐标', '取值': '、'.join(str(p) for p in (node.get('position') or [])) or '—'},
        ], hide_index=True, width='stretch')

    graph = data.graph()
    neighbors = graph.neighbors(entity_id, review_statuses=ACCEPTED_STATUSES)
    st.markdown('**关系明细**')
    if neighbors:
        st.dataframe([{
            'relation_id': n['relation_id'],
            '关系类型': n['relation_type'],
            '方向': {'out': '→ 本公司为提供方', 'in': '← 本公司为接收方',
                     'symmetric': '对称'}.get(n['direction'], n['direction']),
            '对方': n['name'],
            '审核': STATUS_LABEL.get(n['review_status'], n['review_status']),
            '推断': n['inference_kind'],
            '模态': n['modality'],
            '证据数': n['evidence_count'],
        } for n in neighbors], hide_index=True, width='stretch')
    else:
        st.info('当前筛选条件下该公司没有可见关系。')

    if entity_id in data.companies:
        _metric_link(data, config_path, entity_id)

    with st.expander('公司级证据（取前若干条关系证据）', expanded=False):
        detail_rows = []
        for relation_id in [n['relation_id'] for n in neighbors][:6]:
            try:
                detail = IndustryGraph({**graph.artifact, 'edges': graph.filtered_edges()}).relation_detail(relation_id)
            except KeyError:
                continue
            detail_rows.extend(detail.get('evidence', [])[:1])
        _evidence(data, detail_rows)


def _period_with_values(calculator, entity_id, codes, scope, periods):
    """The latest period that actually has values for this company.

    The last period of the run is not always the last period with data: a run
    can name a period that the snapshot does not carry yet. Showing that
    period gives a table of empty rows, so the reader sees a company without
    numbers although the snapshot holds them for an earlier period. The latest
    period with values is shown instead.
    """
    if not periods:
        return None
    for period in reversed(list(periods)):
        for code in codes:
            row = calculator.period_value(entity_id, code, scope, period)
            if row.get('status') == 'computed' and row.get('value') is not None:
                return period
    # No period has a value for this company: the latest one is still the
    # period to report, because it is the one the reason text is about.
    return list(periods)[-1]


def _metric_link(data, config_path, entity_id):
    """公司指标联动：从冻结快照读取计算器给出的期间指标。"""
    from industry_core.errors import IndustryError
    try:
        calculator = data.calculator(data.config(config_path))
        codes = calculator.catalog.first_batch()
        period = _period_with_values(calculator, entity_id, codes,
                                     data.context.comparison_scope, data.periods)
        st.markdown(f'**公司指标联动** · {entity_id} · {period} · {data.context.comparison_scope}')
        rows = []
        for code in codes:
            row = calculator.period_value(entity_id, code, data.context.comparison_scope, period)
            try:
                display_name = calculator.catalog.metric(code)['name']
            except (KeyError, TypeError):
                display_name = code
            rows.append({
                '指标': display_name,
                '代码': code,
                '期间': row.get('period', period),
                '值': row.get('value'),
                '单位': row.get('unit'),
                '币种': row.get('currency'),
                '状态': row.get('status'),
                '缺失/不可比原因': row.get('reason'),
                '公式': row.get('expression'),
                '输入已核实': row.get('inputs_verified'),
            })
        st.dataframe(rows, hide_index=True, width='stretch')
    except IndustryError as error:
        st.info(f'指标联动尚不可用：{error}')
    except (KeyError, TypeError, AttributeError):
        st.info('指标联动尚不可用：当前快照未提供该公司的可用指标。')


def _relation_panel(data, graph, relation_id):
    """关系详情：关系元信息表 + 证据卡片。"""
    st.subheader('🔗 关系详情')
    try:
        detail = graph.relation_detail(relation_id)
    except KeyError:
        st.warning('该关系已不在当前快照中。')
        return
    subject = detail.get('subject', {}) or {}
    obj = detail.get('object', {}) or {}
    st.write(f"**{subject.get('name', detail['subject_id'])}** —{detail['relation_type']}→ "
             f"**{obj.get('name', detail['object_id'])}**")
    if detail.get('inference_note'):
        st.warning(detail['inference_note'])
    # 元信息用表格展示，字段名与取值一一对齐，便于完整阅读。
    st.dataframe([
        {'字段': 'relation_id', '取值': detail.get('relation_id')},
        {'字段': '提供方（subject）', '取值': f"{subject.get('name', '')}（{detail.get('subject_id')}）"},
        {'字段': '关系类型', '取值': detail.get('relation_type')},
        {'字段': '接收方（object）', '取值': f"{obj.get('name', '')}（{detail.get('object_id')}）"},
        {'字段': '审核状态', '取值': STATUS_LABEL.get(detail.get('review_status'), detail.get('review_status'))},
        {'字段': '推断方式', '取值': detail.get('inference_kind')},
        {'字段': '模态', '取值': detail.get('modality')},
        {'字段': '可用时间', '取值': detail.get('available_at')},
        {'字段': '置信度', '取值': detail.get('confidence')},
        {'字段': '同类型关系数', '取值': detail.get('same_type_relation_count')},
        {'字段': '证据条数', '取值': len(detail.get('evidence', []) or [])},
    ], hide_index=True, width='stretch')
    with st.expander('原始字段（review_record_ids / rule_ids / input_relation_ids 等）', expanded=False):
        st.json({k: detail.get(k) for k in
                 ('review_record_ids', 'rule_ids', 'input_relation_ids', 'confidence_components',
                  'valid_from', 'valid_to')})
    _evidence(data, detail.get('evidence', []))


def render(data, config_path):
    """探索页主渲染。"""
    st.header('🧭 探索')
    st.caption('点击关系图上的节点或关系菱形中点即可查看详情。')

    graph = data.graph()
    all_types = sorted({e['relation_type'] for e in graph.edges.values()})

    # ---------- 行业全景图（整宽，研究公司 → 产品 → 下游客户） ----------
    st.markdown('#### 🗺️ 行业全景图')
    chain_filters = _filters(data, 'v2_chain')
    chain_view = graph.industry_chain(**chain_filters)
    chain_figure_obj = chain_figure(chain_view, layers=('midstream', 'products', 'downstream'))
    chain_event = _scrollable_plot(chain_figure_obj, key='v2_chain_plot',
                                   on_select='rerun', selection_mode='points')
    st.caption('研究公司 → 产品 → 下游客户；节点大小固定。图中只显示已审核的关系。')

    st.divider()

    # ---------- 关系网络图（整宽，不与全景图并排） ----------
    st.markdown('#### 🕸️ 关系网络图')
    net_filters = _filters(data, 'v2_net')
    net_view = graph.subgraph(**net_filters)
    net_figure = network_figure(net_view)
    net_event = st.plotly_chart(net_figure, key='v2_net_plot', width='stretch',
                                on_select='rerun', selection_mode='points')
    st.caption(NODE_SIZE_NOTE)
    st.caption(f'当前快照关系总数：{len(graph.edges)} 条；关系类型：{", ".join(all_types) or "—"}')
    net_nodes = {n['entity_id']: n for n in net_view['nodes']}
    net_edges = {e['relation_id']: e for e in net_view['edges']}

    st.divider()

    # ---------- 图点击联动 ----------
    token = selection_token('v2_net', net_figure, net_event)
    if token != st.session_state.get('v2_net_seen'):
        st.session_state['v2_net_seen'] = token
        picked = selected_object(net_figure, net_event)
        if picked:
            kind, item = picked
            if kind == 'relation' and item in net_edges:
                st.session_state['v2_sel_relation'] = item
            elif kind == 'entity' and item in net_nodes:
                st.session_state['v2_sel_entity'] = item

    chain_token = selection_token('v2_chain', chain_figure_obj, chain_event)
    if chain_token != st.session_state.get('v2_chain_seen'):
        st.session_state['v2_chain_seen'] = chain_token
        picked = selected_object(chain_figure_obj, chain_event)
        if picked:
            kind, item = picked
            # A relation picked in the panorama belongs to the same snapshot as
            # the relation list, so it can be shown in the relation details.
            if kind == 'relation' and item in net_edges:
                st.session_state['v2_sel_relation'] = item
            elif kind == 'entity' and item in net_nodes:
                st.session_state['v2_sel_entity'] = item

    if st.session_state.get('v2_sel_relation') not in net_edges:
        st.session_state['v2_sel_relation'] = None
    if st.session_state.get('v2_sel_entity') not in net_nodes:
        st.session_state['v2_sel_entity'] = None

    st.markdown('#### 🔍 详情')
    # 节点详情与关系详情上下排列，不并排：两个并排会把宽表格挤成窄列。
    st.markdown('**节点详情**')
    entity_id = st.selectbox(
        '按 entity_id 查看节点', [None, *sorted(net_nodes)],
        key='v2_sel_entity',
        format_func=lambda value: '— 选择一个节点 —' if value is None
        else f'{net_nodes[value]["name"]}（{value}）')
    if entity_id:
        _company_panel(data, config_path, entity_id, net_nodes[entity_id])

    st.divider()

    st.markdown('**关系详情**')
    relation_id = st.selectbox(
        '按 relation_id 查看关系', [None, *sorted(net_edges)],
        key='v2_sel_relation',
        format_func=lambda value: '— 选择一条关系 —' if value is None else value)
    if relation_id:
        _relation_panel(data, graph, relation_id)

    # ---------- 节点检索 ----------
    st.divider()
    with st.expander('🔎 节点检索（按名称 / 别名）', expanded=False):
        keyword = st.text_input('输入关键词', key='v2_node_keyword',
                                placeholder='例如：宁德时代 / LFP / 比亚迪')
        if keyword.strip():
            needle = keyword.lower()
            hits = [n for n in net_nodes.values()
                    if needle in n['name'].lower()
                    or needle in n['entity_id'].lower()
                    or any(needle in str(a).lower() for a in n.get('aliases', []))]
            st.dataframe([{'entity_id': n['entity_id'], '名称': n['name'],
                           '类型': n.get('entity_type'), '可见关系数': n.get('visible_relation_count', 0)}
                          for n in hits], hide_index=True, width='stretch')
            if hits:
                pick = st.selectbox('选择节点', [None, *[n['entity_id'] for n in hits]],
                                    key='v2_node_pick',
                                    on_change=_pick_node_from_search)
                if pick:
                    st.info('已在上方「节点详情」下拉框中选中，请向上查看。')
