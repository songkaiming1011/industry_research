"""报告页：先选公司（按钮），再查看该范围的离线研究报告。

报告仍由 `industry_reporting.report_builder` 构建、`report_render` 导出
（Markdown / 自包含 HTML / 研究卡）。页面只负责选择与呈现。

报告生成逻辑（`industry_reporting/report_builder.py` 的 `ReportBuilder.build`）：

1. **分节取证据**：每一节用固定检索式从该运行冻结快照里检索原文
   （行业概览 / 产业链 / 竞争格局 / 公司比较 / 事件与政策 / 风险）。
2. **程序算数字**：公司比较的数值由 `industry_finance.calculations` 从已核实的
   财务事实算出，每格都带公式、输入 metric_id 与来源文档；产业链与竞争格局
   只用**已审核**的关系。
3. **逐条校验**：每节引用的原文都落成 `Claim` 交给唯一校验器检查，
   缺失的格子写明原因而不补 0。
4. **AI 分析层**（可选）：把同一批证据与程序事实交给 `glm-5.3-flash` 解读，
   产出「解读摘要 / 关键要点 / 风险 / 机会 / 不确定性」。模型不得引入证据之外的
   公司或数字，引用越界或数字对不上就整份丢弃，报告仍以程序生成的部分为准。
"""
from __future__ import annotations

import hashlib

import streamlit as st

from industry_visualization.evidence_cards import display_cards

from .state import qa_engine

SECTIONS = ('overview', 'industry_chain', 'competition', 'company_comparison',
            'events_policy', 'risks', 'pending')
SECTION_LABELS = {
    'overview': '行业概览', 'industry_chain': '产业链', 'competition': '竞争格局',
    'company_comparison': '公司比较', 'events_policy': '事件与政策',
    'risks': '风险', 'pending': '待核查项',
}

ANALYSIS_MODES = {
    'analysis_on': '开启 AI 分析（glm-5.3-flash 解读检索到的证据）',
    'analysis_off': '关闭 AI 分析（只用程序生成的原文与数字）',
}


def _model_ready(config_path) -> tuple[bool, str]:
    """GLM 凭据是否就绪；凭据内容不出现在页面上。"""
    from industry_core.run_context import load_research_config
    from industry_reporting.llm_client import resolve_api_key
    try:
        config = load_research_config(config_path)
    except Exception:  # noqa: BLE001
        return False, '研究配置不可用，无法确认模型设置。'
    model = config.get('configured_model')
    options = config.get('retrieval', {}).get('llm', {})
    key_env = options.get('api_key_env', 'GLM_API_KEY')
    if not model:
        return False, '当前研究配置没有设置 configured_model，报告不会带 AI 分析层。'
    if not resolve_api_key(key_env):
        return False, (f'没有可用的 {key_env} 凭据：模型 {model} 不会被调用，'
                       f'报告只包含程序生成的内容。')
    return True, f'已就绪：{model}'


def _build_report(data, config_path, companies, periods, analysis: bool):
    """生成报告并写入本地存储；同一 (run, scope) 只生成一次。"""
    from industry_reporting.report_render import export_bundle

    config = data.config(config_path)
    calculator = data.calculator(config)
    engine = qa_engine(data, config_path, 'offline')
    analyzer = data.analyzer(config, 'research_full') if analysis else None
    report = data.report(engine, calculator, analyzer=analyzer)
    files, manifest = export_bundle(report)
    # The exports are written next to the report so the site can serve them
    # without building the report again.
    payload = {name: content for name, (_media, content) in files.items()}
    payload = {'markdown': _export_body(files, '.md'),
               'html': _export_body(files, '.html'),
               'card': _export_body(files, '_card.md')}
    from industry_reporting.report_store import write_report
    write_report(data.view.data_root, report, payload,
                 run_id=data.context.run_id, companies=companies, periods=periods)
    return report, files, manifest


def _export_body(files, suffix):
    """The bytes of one export file, by its name suffix."""
    for name, (_media, content) in files.items():
        if name.endswith(suffix):
            return content
    return None


def _stored_report(data, companies, periods):
    """The report already written to disk for this scope, or None.

    A stored report belongs to the run it was built from. When the site shows
    a different snapshot, the stored report is not served.
    """
    from industry_reporting.report_store import read_exports, read_report
    try:
        payload = read_report(data.view.data_root, companies, periods,
                              run_id=data.context.run_id)
    except Exception:  # noqa: BLE001 - a broken store must not break the page
        return None
    if not payload:
        return None
    report = payload.get('report')
    if not isinstance(report, dict):
        return None
    files = read_exports(data.view.data_root, companies, periods)
    manifest = {'report_id': report.get('report_id'), 'run_id': report.get('run_id'),
                'files': {name: {'media_type': media, 'bytes': len(content),
                                 'sha256': hashlib.sha256(content).hexdigest()}
                          for name, (media, content) in files.items()}}
    return report, files, manifest


def _toggle_company(company: str):
    """公司按钮的回调：在 widget 实例化前更新选择集合。"""
    current = set(st.session_state.get('v2_report_companies', []) or [])
    if company in current:
        current.discard(company)
    else:
        current.add(company)
    st.session_state['v2_report_companies'] = sorted(current)


def _company_picker(data):
    """公司按钮选择器；返回被选中的公司列表。"""
    st.markdown('#### 🏢 选择公司')
    st.caption('点击公司按钮切换选择，可多选；报告将按所选公司范围生成。')

    current = set(st.session_state.get('v2_report_companies', []) or [])
    available = list(data.companies)

    cols = st.columns(min(len(available), 5))
    for index, company in enumerate(available):
        with cols[index % len(cols)]:
            selected = company in current
            label = f'{"✅ " if selected else ""}{company}'
            st.button(label, key=f'v2_co_{company}', width='stretch',
                      type='primary' if selected else 'secondary',
                      on_click=_toggle_company, args=(company,))

    if current:
        st.success('已选择：' + '、'.join(sorted(current)))
    else:
        st.info('尚未选择公司。点击上方按钮选择至少一家公司。')
    return sorted(current)


def _analysis_block(report, section):
    """渲染某一节的 AI 分析层（自由文本段落，不做逐条校验）。"""
    analysis = (report.get('analysis') or {}).get(section['section_id'])
    if not analysis:
        return
    st.markdown('##### 🤖 AI 解读')
    execution = analysis.get('execution', {}) or {}
    badge = {'cloud': '模型生成', 'cached': '命中缓存'}.get(execution.get('effective_mode'), '未生成')
    st.caption(f'{badge} · 模型 {execution.get("model") or "—"}'
               + (f' · 回退原因：{execution["fallback_reason"]}' if execution.get('fallback_reason') else ''))
    text = analysis.get('analysis') or analysis.get('summary') or ''
    if text:
        st.write(text)
    else:
        # 模型没能给出解读时，写明原因；空白会被读成"本来就没有可说的"。
        st.info(f'本节的 AI 解读未能生成：{execution.get("fallback_reason") or "未知原因"}。'
                '本节内容来自程序生成的原文与数字。')


def _footnote_block(report):
    """证据脚注：编号、原文定位与来源，按首次出现顺序。"""
    from industry_reporting.report_render import footnotes, _locator

    order, notes = footnotes(report)
    if not notes:
        return
    st.markdown('##### 📎 证据脚注')
    st.caption(f'共 {len(notes)} 条，编号与导出文件一致。')
    for item in notes:
        number = order[item['evidence_id']]
        relevance = item.get('relevance')
        relevance_text = relevance if relevance is not None else 'N/A（直接选取正文）'
        st.markdown(
            f'**[{number}]** {item.get("title", "")}（{item.get("document_id", "")} / '
            f'{item.get("document_version", "")}）· {_locator(item.get("locator") or {})} · '
            f'披露 {item.get("published_at", "—")} · '
            f'chunk `{item.get("chunk_id", "")}` · 检索相关性 {relevance_text}')
        if item.get('source_url'):
            st.caption(item['source_url'])


def _centrality_table(fact):
    """中心性视图：每个视图一行，按公司列出三个中心性指标。

    这类 fact 的形状是 {'view', 'status', 'projection', 'note', 'values'}，
    与公司比较的 {'rows': ...} 不同，必须单独渲染，否则会被静默丢弃。
    """
    values = fact.get('values')
    if not values:
        return False
    view = fact.get('view') or ''
    label = {'accepted': '已审核关系图', 'all_shown': '含候选与推断（待核查线索）'}.get(view, view)
    st.markdown(f'**中心性视图：{label}**')
    st.caption(f'状态：{fact.get("status")} · 投影：{fact.get("projection") or "—"}')
    rows = []
    for company, metrics in values.items():
        if not isinstance(metrics, dict):
            continue
        rows.append({'公司': company, '度中心性': metrics.get('degree'),
                     '介数中心性': metrics.get('betweenness'), 'PageRank': metrics.get('pagerank')})
    if not rows:
        st.info('本视图没有可比较的中心性数值。')
    else:
        st.dataframe(rows, hide_index=True, width='stretch')
    if fact.get('note'):
        st.caption(fact['note'])
    return True


def _accepted_view(section):
    """只取"已审核关系图"视图。

    "含候选与推断"视图里的边尚未经人工审核，把它们和已审核边的数值并排
    展示，读者会误以为两者同源。竞争格局只呈现已审核视图。
    """
    for fact in section.get('facts', []) or []:
        if isinstance(fact, dict) and fact.get('view') == 'accepted':
            return fact
    return None


def _module_reading(data, report, section):
    """一个模块的呈现：AI 解读为主，程序数据为辅。"""
    _analysis_block(report, section)
    accepted_view = _accepted_view(section) if section['section_id'] == 'competition' else None
    for fact in section.get('facts', []) or []:
        if isinstance(fact, dict) and 'rows' in fact:
            st.dataframe([{'公司': r['company_id'], '值': r['value'], '单位': r['unit'],
                           '状态': r['status'], '原因': r.get('reason'),
                           '公式': r.get('expression')} for r in fact['rows']],
                         hide_index=True, width='stretch')
            ranking = fact.get('ranking')
            if ranking:
                # The ranking is a list of records, not plain names.
                st.dataframe([{'排名': row.get('rank'), '公司': row.get('company_id'),
                               '值': row.get('value', row.get('total_score'))}
                              for row in ranking], hide_index=True, width='stretch')
            elif fact.get('ranking_reason'):
                st.caption('不排名：' + fact['ranking_reason'])
        elif isinstance(fact, dict) and 'item' in fact:
            st.write(f'- [{fact.get("section_id", "")}] {fact["item"]}')
        elif isinstance(fact, dict) and 'view' in fact:
            # 中心性视图：没有 'rows'，单独渲染，否则会被静默丢弃。
            # 竞争格局只展示已审核视图；含候选与推断的视图不并排展示。
            if accepted_view is not None and fact is not accepted_view:
                continue
            _centrality_table(fact)
    if section.get('claims'):
        st.markdown('**Claim 与来源**')
        st.dataframe([{'Claim': c['text'][:120], '类型': c.get('claim_type'),
                       '状态': c.get('check_status'), '问题': '；'.join(c.get('issues', [])),
                       '证据数': len(c.get('evidence_ids', []))}
                      for c in section['claims']], hide_index=True, width='stretch')
    if section.get('evidence'):
        statuses = {eid: c.get('check_status') for c in section.get('claims', [])
                    for eid in c.get('evidence_ids', [])}
        display_cards(section['evidence'], run_id=data.context.run_id, cutoff=data.cutoff,
                      chunks=data.chunks, sources=data.sources, statuses=statuses)
    if section.get('notes'):
        for note in section['notes']:
            st.caption('注：' + note)


def _report_body_block(report):
    """报告正文：每个模块的 AI 解读，加上证据脚注。

    这里呈现的是读者真正想读的那份正文——各模块的解读与它们的出处。
    页面上的标签页是同一份内容的交互形式，这里是它的可通读版本。
    """
    from industry_reporting.report_render import _analysis_of, _analysis_badge, _analysis_unavailable

    st.markdown('##### 报告正文')
    st.caption('按模块列出各节的 AI 解读，并附证据脚注；编号与导出文件一致。')
    for number, section in enumerate(report['sections'], 1):
        title = SECTION_LABELS.get(section['section_id'], section['title'])
        st.markdown(f'**{number}. {title}**')
        analysis = _analysis_of(report, section['section_id'])
        if analysis:
            st.caption(_analysis_badge(analysis))
            st.write(analysis['text'])
        else:
            unavailable = _analysis_unavailable(report, section['section_id'])
            if unavailable:
                st.info(unavailable)
            body = section.get('body') or []
            st.write(body[0] if body else '本节没有可展示的解读内容。')
    st.markdown('**证据脚注**')
    _footnote_block(report)


def _report_view(data, report, files, manifest, *, stored=False):
    """渲染逐模块解读、证据脚注与导出下载。"""
    st.divider()
    if stored:
        st.caption('本报告来自本地存储，网页直接读取，未重新检索或生成。')
    st.write(f'report_id：`{report["report_id"]}` · run_id：`{report["run_id"]}` · '
             f'状态：**{report["state"]}**' + (f'（{report["state_reason"]}）' if report.get('state_reason') else ''))
    st.caption(f'研究截止：{report["research_cutoff"]} · 报告期：{", ".join(report["periods"])} · '
               f'口径：{report["comparison_scope"]} · 公司：{", ".join(report["company_ids"])}')

    execution = report.get('execution', {}) or {}
    if execution.get('analysis_mode'):
        st.caption(f'分析层：{execution.get("analysis_mode")}'
                   + (f' · 模型 {execution.get("analysis_model")}' if execution.get('analysis_model') else '')
                   + (f' · 回退原因：{execution["analysis_fallback_reason"]}'
                      if execution.get('analysis_fallback_reason') else ''))

    tab_names = [SECTION_LABELS.get(s['section_id'], s['title']) for s in report['sections']]
    tabs = st.tabs(tab_names)
    for tab, section in zip(tabs, report['sections']):
        with tab:
            # 每节直接从 AI 解读开始：程序拼装的章节导语、层级清单与中心性
            # 视图都是流程性信息，不在页面上展示（它们仍保留在导出文件里）。
            _module_reading(data, report, section)

    with st.expander('📄 报告正文', expanded=False):
        _report_body_block(report)

    st.markdown('#### ⬇️ 导出')
    for name, (media, content) in files.items():
        digest = hashlib.sha256(content).hexdigest()
        st.caption(f'{name} · {len(content)} 字节 · SHA-256 {digest}')
        st.download_button('下载 ' + name, data=content, file_name=name, mime=media,
                           key='v2_dl_' + name, on_click='rerun')


def render(data, config_path):
    st.header('📄 报告')
    st.caption('报告在生成后写入本地，网页直接读取本地内容，不再每次检索生成。'
               '切换公司或事实范围会读取该范围已存储的报告。')

    companies = _company_picker(data)
    if not companies:
        return

    periods = list(data.periods)

    # The report already on disk for this scope is what the page shows.
    stored = _stored_report(data, companies, periods)
    if stored:
        report, files, manifest = stored
        _report_view(data, report, files, manifest, stored=True)
    else:
        st.info(f'本地还没有 {", ".join(companies)} 的报告。点下面的按钮生成一次，之后网页直接读取。')

    with st.expander('重新生成（可选）', expanded=False):
        ready, note = _model_ready(config_path)
        st.info(note)
        analysis_choice = st.selectbox('AI 分析', list(ANALYSIS_MODES), key='v2_report_analysis',
                                        format_func=lambda value: ANALYSIS_MODES[value])
        analysis = analysis_choice == 'analysis_on'
        if analysis and not ready:
            st.warning('当前无法调用模型，报告将只包含程序生成的内容。')

        with st.expander('报告是怎么生成的', expanded=False):
            st.markdown("""
1. **分节检索**：每节用固定检索式从冻结快照取原文（行业概览 / 产业链 / 竞争格局 /
   公司比较 / 事件与政策 / 风险）。
2. **程序算数字**：公司比较的数值由冻结快照里已核实的财务事实算出，每格带公式、
   输入 metric_id 与来源文档；产业链与竞争格局只用已审核的关系。
3. **逐条校验**：引用的原文落成 Claim 交给唯一校验器；缺失的格子写明原因，不补 0。
4. **AI 解读层**：`glm-5.3-flash` 只在**同一批**证据与程序事实之上解读，
   产出解读摘要、关键要点、风险、机会与不确定性。模型不得引入证据之外的公司或数字；
   引用越界或数字对不上时整份分析被丢弃，报告仍以程序生成的部分为准。
""")

        if st.button('🧾 生成并保存到本地', key='v2_generate_report', type='primary'):
            try:
                with st.spinner('生成报告中…'):
                    scoped = data.view
                    from industry_core.dashboard_service import DashboardData
                    sub = DashboardData(scoped, companies=companies, cutoff=data.cutoff,
                                        periods=periods)
                    _build_report(sub, config_path, companies, periods, analysis)
                st.success('报告已生成并保存到本地。')
            except Exception as error:  # noqa: BLE001
                st.error(f'报告生成失败：{type(error).__name__}: {error}')
            st.rerun()
