"""问答页：用户提问 → 证据检索 → 结论 + Claim 检查 + 证据卡片。

问答引擎仍是 V2 的 `research_qa`（`data.qa(config, mode)`），
只点击「提问」才发起检索；机器检查通过不等于人工确认回答了问题。

当前问答逻辑（`industry_reporting/qa_engine.py` 的 `ResearchQAEngine.answer`）：

1. **意图路由**：按关键词把问题分成 risk / comparison / relation / metric / fact；
   同时抽出财务指标代码、报告期、公司别名。
2. **混合检索**：`retrieval.search_engine.SearchEngine` 先做硬过滤
   （可用时间 ≤ 研究截止日、公司范围、来源类型、关系必须已审核、财务事实必须已核实），
   再用 BM25 + 向量 + 实体匹配 + 来源质量 + 时间相关性加权排序，reranker 做最后重排。
3. **程序事实**：metric / comparison 类问题由 `industry_finance.calculations`
   用冻结快照里的财务事实算出可比的指标表，模型不参与计算。
4. **Claim 校验**：程序生成的结论都落成 `Claim`，交给唯一的 `ClaimValidator` 检查
   （证据是否存在、原文是否真的包含所引的句子、数字是否有出处、关系是否已审核）。
5. **AI 分析**：只有当请求模式是云端模式且环境变量里有 GLM_API_KEY 时，
   才把**同一批**证据与程序事实交给 `glm-5.3-flash`，让它写一段连贯的分析文字。
   这段分析是解读性内容，**不再经过校验器**，也是页面上直接展示的回答。
"""
from __future__ import annotations

import streamlit as st

from industry_core.errors import InputError
from industry_visualization.evidence_cards import display_cards

from .state import qa_engine

MODES = {
    'research_full': '完整研究模式（GLM-5.3-flash + 检索；需 GLM_API_KEY）',
    'offline': '离线模式（仅本地检索与模板，不调用模型）',
}

SUGGESTIONS = [
    '动力电池行业主要有哪些风险？',
    '宁德时代有哪些主要产品？',
    '2025年上半年动力电池装机量是多少？',
    '各公司的研发费用相比如何？',
]


def _use_suggestion(index: int):
    """示例问题按钮的回调：在 widget 实例化前写入 query，避免修改已实例化的 key。"""
    st.session_state['v2_qa_query'] = SUGGESTIONS[index]


def _evidence_statuses(claims):
    """按 Claim 的检查状态，为每条证据汇总一个最严格的状态。"""
    order = {'passed': 0, 'not_checked': 1, 'requires_review': 2, 'insufficient': 3, 'failed': 4}
    statuses = {}
    for claim in claims:
        for eid in claim.get('evidence_ids', []):
            previous = statuses.get(eid, 'passed')
            statuses[eid] = max((previous, claim.get('check_status', 'not_checked')),
                                key=lambda s: order.get(s, 1))
    return statuses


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
        return False, '当前研究配置没有设置 configured_model，问答只会走本地模板。'
    if not resolve_api_key(key_env):
        return False, (f'没有可用的 {key_env} 凭据：模型 {model} 不会被调用，'
                       f'问答会回退到本地模板答案。')
    return True, f'已就绪：{model}'


def render(data, config_path):
    st.header('💬 问答')
    st.caption('仅点击「提问」发起问答。回答由模型根据检索到的证据与程序事实写成；'
               '下方的证据卡片是可核验的原始材料。')

    ready, note = _model_ready(config_path)
    st.info(note)

    mode = st.selectbox('请求模式', list(MODES), key='v2_qa_mode',
                        format_func=lambda value: MODES[value])
    if mode != 'offline' and not ready:
        st.warning('当前无法调用模型，已按离线模式执行（仅本地检索与程序事实，没有模型分析）。')

    left, right = st.columns([3, 1])
    with left:
        query = st.text_input('研究问题', key='v2_qa_query',
                              placeholder='例如：动力电池行业的主要风险是什么？')
    with right:
        st.write('')
        st.write('')
        ask = st.button('🔍 提问', key='v2_ask', type='primary', width='stretch')

    with st.expander('常见问题示例', expanded=False):
        cols = st.columns(2)
        for index, item in enumerate(SUGGESTIONS):
            with cols[index % 2]:
                st.button(item, key=f'v2_sug_{index}', width='stretch',
                          on_click=_use_suggestion, args=(index,))

    with st.expander('问答逻辑是怎么走的', expanded=False):
        st.markdown("""
1. **意图路由**：按「风险 / 对比 / 客户·供应商·竞争 / 指标」等关键词把问题分类，
   并抽出财务指标、报告期与公司别名。
2. **混合检索**：先硬过滤（可用时间 ≤ 研究截止日、公司范围、来源类型、关系已审核、财务事实已核实），
   再按 BM25 + 向量相似度 + 实体匹配 + 来源质量 + 时间相关性加权排序，最后 reranker 重排。
3. **程序事实**：涉及指标与对比时，由冻结快照里的财务事实直接算出可比数值，模型不参与计算。
4. **程序事实与校验**：程序用冻结快照里的事实算出可比数值，并把每条结论交给唯一校验器，
   检查证据是否存在、引文是否与原文一致、数字是否有出处、关系是否已审核。
5. **AI 分析**：`glm-5.3-flash` 根据**同一批**检索到的证据与程序事实，写一段连贯的分析文字。
   这段文字是解读性内容，**不再经过校验器**，也是页面上直接展示的回答；
   模型只需要根据给定材料写，不引入材料之外的信息。
""")
        st.caption('所以页面上的回答 = 模型对已检索材料的解读（自由文本）；'
                   '下方的「证据」卡片才是检索到的原始材料。')

    if ask:
        if not (query or '').strip():
            st.warning('请输入研究问题。')
        else:
            try:
                with st.spinner('检索与校验中…'):
                    engine = qa_engine(data, config_path, mode)
                    mentioned = engine.search.understand(query)['research_companies']
                    if set(mentioned) - set(data.companies):
                        raise InputError('问题公司超出当前选择范围')
                    answer = engine.answer(query, company_ids=tuple(mentioned or data.companies),
                                           user_action=True).to_dict()
                    st.session_state['v2_result_answer'] = answer
            except InputError as error:
                st.error(str(error))
            except Exception as error:  # noqa: BLE001 - 界面层不吞掉原因，但也不让页面崩溃
                st.error(f'问答执行失败：{type(error).__name__}: {error}')

    answer = st.session_state.get('v2_result_answer')
    if not answer:
        st.info('还没有提问结果。输入问题后点击「提问」。')
        return

    st.divider()
    st.caption('已保存回答的问题：' + answer['question'])

    # 页面只展示模型写的分析；可核验的原始材料在下面的证据卡片里。
    analysis_text = answer.get('analysis') or ''
    if analysis_text:
        st.subheader('🤖 AI 分析')
        exec_info = answer.get('execution', {}) or {}
        badge = {'cloud': '模型生成', 'cached': '命中缓存'}.get(exec_info.get('effective_mode'), '')
        st.caption(f'{badge} · 模型 {exec_info.get("effective_model") or "—"}'
                   + (f' · 回退原因：{exec_info["fallback_reason"]}' if exec_info.get('fallback_reason') else ''))
        st.write(analysis_text)
    else:
        st.warning('模型没有返回分析内容，下面是程序检索到的原始材料。')

    follow = answer.get('follow_up_questions', []) or []
    if follow:
        st.markdown('**建议的后续问题**')
        for item in follow:
            st.write(f'· {item}')

    st.subheader('🗂️ 证据')
    statuses = _evidence_statuses(answer.get('claims', []))
    display_cards(answer.get('evidence', []), run_id=data.context.run_id, cutoff=data.cutoff,
                  chunks=data.chunks, sources=data.sources, statuses=statuses)

    with st.expander('逐 Claim 检查', expanded=False):
        st.json(answer.get('claims', []))
