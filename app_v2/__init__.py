"""V2 前端改版：三块式研究工作台（探索 / 问答 / 报告）。

该包只做界面重组与呈现层封装，不改变任何底层事实口径：
- 数据仍来自 `industry_core.dashboard_service.DashboardData`（run-bound、只读、校验过哈希）；
- 关系/全景图仍由 `industry_visualization` 生成；
- 证据卡片仍由 `industry_visualization.evidence_cards.display_cards` 渲染；
- 报告仍由 `industry_reporting.report_builder` 构建、`report_render` 导出。

设计原则（与 V2 底层一致，界面不得放宽）：
- 候选关系不等于已核实事实；候选虚线、推断点线、人工审实线。
- 中心性只是图结构线索，不代表市场份额。
- 缺失不补 0；不可比要说明原因。
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / 'app') not in sys.path:
    sys.path.insert(0, str(ROOT / 'app'))

__all__ = ['ROOT', 'main']
