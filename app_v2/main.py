"""V3 前端入口：三块式行业研究工作台（探索 / 问答 / 报告）。

启动：
    streamlit run app_v2/main.py

从项目根目录（stock_strategy/）运行。底层事实口径与 V2 完全一致，
本文件只做页面组织与导航：三块导航在左侧栏，运行自动绑定最新一版已审核快照。
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st

from app_v2 import exploration, qa, reports
from app_v2.state import sidebar_context, render_section_nav


def main():
    st.set_page_config(page_title='动力电池行业研究工作台', page_icon='🧭',
                       layout='wide', initial_sidebar_state='expanded')

    st.title('🧭 动力电池行业研究工作台')
    st.caption('探索 → 问答 · 报告：三块式研究界面。')

    data, config_path, error = sidebar_context()
    if error:
        st.warning(error)
        return
    if data is None or config_path is None:
        return

    section = render_section_nav()
    st.divider()

    if section == '探索':
        exploration.render(data, config_path)
    elif section == '问答':
        qa.render(data, config_path)
    else:
        reports.render(data, config_path)

    st.divider()


if __name__ == '__main__':
    main()
else:
    main()
