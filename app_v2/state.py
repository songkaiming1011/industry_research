"""新版前端的共享状态层：自动选定运行、事实范围、缓存与跨页选择。

只负责把 `industry_core` 的 run-bound 数据搬进 Streamlit session_state，
不新增任何事实来源，也不放宽任何校验。

运行不再由用户手选：前端自动挑出**最新的、已应用人工审核**的那一版快照，
并绑定与之配套的研究配置。用户仍可在侧边栏看到当前绑定的运行与范围。
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import streamlit as st

from industry_core.dashboard_service import DashboardData
from industry_core.errors import IndustryError
from industry_core.run_context import file_hash, load_research_config
from industry_core.run_view import RunView, available_runs, run_digest

ROOT = Path(__file__).resolve().parents[1]
DATA_ROOT = ROOT / 'data/industry'
CONFIG_DIR = ROOT / 'config/industry'

# 事实范围变化的签名，用于让“选择变化即清空结果”这件事在任意页面都成立。
SCOPE_KEY = 'v2_fact_scope'
BINDING_KEY = 'v2_run_binding'

SECTIONS = ('探索', '问答', '报告')
SECTION_ICONS = {'探索': '🧭', '问答': '💬', '报告': '📄'}
SECTION_HINTS = {
    '探索': '行业全景 · 节点 · 关系 · 证据',
    '问答': '基于当前事实范围的证据问答',
    '报告': '按公司查看离线研究报告',
}

# 研究配置按“最新在前”排序，运行时自动取第一个能绑定上的配置。
CONFIG_CANDIDATES = (
    'battery_r6_verification.json',
    'battery_r3_verification.json',
    'battery_core_verification.json',
)


@dataclass
class Scope:
    """当前锁定的事实范围。"""

    companies: tuple
    periods: tuple
    cutoff: str

    @property
    def key(self):
        return (tuple(self.companies), tuple(self.periods), self.cutoff)


@st.cache_resource(show_spinner=False)
def _load_view(root: str, run_id: str, digest: str, include_staging: bool):
    # ``verify_payloads=False`` skips the eager parse of every artifact in the
    # snapshot. The registered hash of each file is still checked, and
    # ``RunView.read_payload`` re-checks the hash and the run binding of every
    # artifact it actually hands out, so no unverified payload can reach a page.
    return RunView(root, run_id, include_staging=include_staging, verify_payloads=False)


@st.cache_resource(show_spinner=False)
def _load_qa(root: str, run_id: str, digest: str, include_staging: bool,
             config_path: str, config_hash: str, companies: tuple,
             cutoff: str, periods: tuple, mode: str):
    view = _load_view(root, run_id, digest, include_staging)
    data = DashboardData(view, companies=list(companies), cutoff=cutoff, periods=list(periods))
    config = data.config(config_path)
    return data.qa(config, mode)


def clear_results():
    """清空所有由“生成动作”产生的结果，保留运行与事实范围。"""
    for key in list(st.session_state):
        if str(key).startswith('v2_result_') or str(key).startswith('v2_sel_'):
            del st.session_state[key]


def qa_engine(data: DashboardData, config_path: Path, mode: str = 'offline'):
    return _load_qa(str(data.view.data_root), data.context.run_id, data.view.digest,
                    data.view.is_staging, str(config_path), file_hash(config_path),
                    tuple(data.companies), data.cutoff, tuple(data.periods), mode)


def _sync_scope(scope: Scope):
    if st.session_state.get(SCOPE_KEY) != scope.key:
        clear_results()
        st.session_state[SCOPE_KEY] = scope.key


# --------------------------------------------------------------------------- 自动选运行


def _review_summary(folder: Path) -> dict:
    """读一份运行里已应用的审核情况；只读 run.json 与审核产物，不做完整校验。"""
    import json as _json

    def payload(relative):
        path = folder / relative
        if not path.is_file():
            return None
        try:
            data = _json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return None
        return data.get('payload', data)

    relations = payload('processed/relations.json')
    mix = {}
    if isinstance(relations, list):
        for row in relations:
            status = row.get('review_status', 'unknown')
            mix[status] = mix.get(status, 0) + 1
    reviewed_at = ''
    records = payload('processed/relation_review_records.json')
    if isinstance(records, dict) and records.get('review_records'):
        reviewed_at = max((r.get('reviewed_at') or '') for r in records['review_records'])
    return {'review_mix': mix, 'reviewed_at': reviewed_at,
            'reviewed_count': mix.get('human_approved', 0) + mix.get('auto_accepted', 0)}


def _candidate_runs(root: Path, include_staging: bool) -> list:
    """按“最新且已审核”排序的候选运行。

    排序键依次是：已审核关系数、最后一次审核时间、运行创建时间、run_id。
    没有任何人工审核的运行排在已审核的运行之后；完全并列时按 run_id 稳定排序，
    保证每次启动选中的是同一个运行。
    """
    runs = available_runs(root, include_staging=include_staging)
    scored = []
    for run_id in runs:
        folder = (root / 'runs' / run_id)
        if not folder.is_dir():
            folder = root / 'runs' / '.staging' / run_id
        context = _run_context(folder)
        if context is None:
            continue
        if context.get('run_status') != 'completed':
            continue
        summary = _review_summary(folder)
        created = context.get('created_at') or ''
        scored.append({
            'run_id': run_id,
            'reviewed': summary['reviewed_count'],
            'reviewed_at': summary['reviewed_at'],
            'created_at': created,
            'acceptance_profile': context.get('acceptance_profile'),
        })
    scored.sort(key=lambda row: (row['reviewed'] > 0, row['reviewed'], row['reviewed_at'],
                                  row['created_at'], row['run_id']), reverse=True)
    return scored


def _run_context(folder: Path):
    path = folder / 'run.json'
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    return data.get('payload', data)


def _binding_config(run_id: str, root: Path):
    """为一次运行找到配套的研究配置；先用字段核对，再逐个试绑定。"""
    folder = root / 'runs' / run_id
    context = _run_context(folder)
    if context is None:
        return None, None
    for name in CONFIG_CANDIDATES:
        path = CONFIG_DIR / name
        if not path.is_file():
            continue
        try:
            config = load_research_config(path)
        except (IndustryError, OSError, ValueError):
            continue
        if (config['industry_id'] != context.get('industry_id')
                or list(config['company_ids']) != list(context.get('company_ids') or [])
                or config['comparison_scope'] != context.get('comparison_scope')
                or config['embedding_model_id'] != context.get('embedding_model_id')):
            continue
        if file_hash(Path(config['data_root']) / config['dictionary']) != context.get('dictionary_hash'):
            continue
        return path, config
    return None, None


def _auto_select(root: Path, include_staging: bool):
    """选出最新且已审核的一版运行，并返回 (run_id, config_path, 说明)。"""
    candidates = _candidate_runs(root, include_staging)
    for candidate in candidates:
        config_path, _config = _binding_config(candidate['run_id'], root)
        if config_path is not None:
            note = (f'已自动绑定最新一版已审核运行：{candidate["run_id"]}'
                    f'（已审核关系 {candidate["reviewed"]} 条'
                    f'{"，审核时间 " + candidate["reviewed_at"][:16].replace("T", " ") if candidate["reviewed_at"] else ""}）')
            return candidate['run_id'], config_path, note
    if candidates:
        return None, None, ('找到了可用运行，但没有一份研究配置与它配套；'
                             '请检查 config/industry 下的配置与该运行的冻结字段是否一致。')
    return None, None, '尚无已完成的 V2 快照，请先登记资料并构建。'


# --------------------------------------------------------------------------- 侧边栏


def sidebar_context() -> tuple[DashboardData | None, Path | None, str | None]:
    """载入已审核的运行快照，并返回 (data, config_path, error)。

    侧边栏只保留板块导航，运行与范围信息不再堆在侧边栏里；
    载入失败时才在侧边栏给出提示。
    """
    root = DATA_ROOT.resolve()
    include_staging = True

    with st.spinner('正在载入已审核的运行快照（首次载入需要校验产物哈希，可能要几十秒）…'):
        selected, config_path, note = _auto_select(root, include_staging)
    if selected is None:
        clear_results()
        st.sidebar.warning('没有可用的运行')
        return None, None, note

    try:
        digest = run_digest(root, selected, include_staging=include_staging)
        view = _load_view(str(root), selected, digest, include_staging)
        binding = (str(root), selected, digest)
        if st.session_state.get(BINDING_KEY) != binding:
            clear_results()
            for key in ('v2_companies', 'v2_periods', 'v2_cutoff'):
                st.session_state.pop(key, None)
            st.session_state[BINDING_KEY] = binding

        companies = list(view.context.company_ids)
        periods = list(view.context.report_periods)
        cutoff = view.context.research_cutoff
        scope = Scope(tuple(companies), tuple(periods), cutoff)
        _sync_scope(scope)

        data = DashboardData(view, companies=companies, cutoff=cutoff, periods=periods)
        # 运行与范围信息不再展示：侧边栏只留板块导航，主区也不再放绑定信息卡。
        return data, config_path, None
    except IndustryError as error:
        clear_results()
        return None, None, f'运行完整性/输入检查未通过：{error}'
    except (OSError, ValueError, KeyError):
        clear_results()
        return None, None, '运行资料或配置不可用，请检查所选运行的阶段产物与配置路径。'


def render_section_nav() -> str:
    """在侧边栏渲染三块导航，返回选中的板块名。"""
    chosen = st.session_state.get('v2_section', SECTIONS[0])
    for name in SECTIONS:
        if st.sidebar.button(f'{SECTION_ICONS[name]}  {name}', key=f'v2_nav_{name}',
                              type='primary' if chosen == name else 'secondary', width='stretch'):
            chosen = name
    st.session_state['v2_section'] = chosen
    st.sidebar.caption(f'{SECTION_ICONS[chosen]} {chosen} · {SECTION_HINTS[chosen]}')
    return chosen


def selection_token(prefix: str, figure, event) -> tuple:
    """把 Plotly 的选择事件转成可比较的签名，避免重复触发。"""
    try:
        return (prefix, json.dumps(dict(event.get('selection', {})), sort_keys=True, default=str))
    except (TypeError, ValueError):
        return (prefix, '')
