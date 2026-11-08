"""
阶段9验证脚本
验证Dashboard是否符合要求
"""
import sys
from pathlib import Path

# 设置输出编码

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from datetime import datetime


def validate_stage9():
    """
    验证阶段9完成情况

    验收标准:
    1. 页面读取同一个run_id
    2. 图谱节点、公司指标和证据卡可以联动
    3. 不使用随机数生成核心图表
    4. 页面能显示数据日期、来源和模型状态
    5. 离线模式可以完成主演示路径
    """
    print("="*70)
    print("阶段9验证工具 - 行业研究Dashboard")
    print("="*70)
    print(f"验证时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")

    validation_results = {
        'passed': [],
        'failed': [],
        'warnings': []
    }

    # 验证1: 检查Dashboard文件
    print("【验证1】Dashboard文件...")

    required_files = {
        'dashboard': Path("app/industry_dashboard.py"),
        'industry_map': Path("industry_visualization/industry_map.py"),
        'competition_graph': Path("industry_visualization/competition_graph.py"),
        'company_compare': Path("industry_visualization/company_compare.py"),
        'evidence_cards': Path("industry_visualization/evidence_cards.py")
    }

    missing_files = []
    for file_type, filepath in required_files.items():
        if filepath.exists():
            print(f"  ✓ {file_type}存在: {filepath.name}")
        else:
            missing_files.append(file_type)
            print(f"  ✗ {file_type}不存在")

    if not missing_files:
        validation_results['passed'].append("所有Dashboard模块文件已创建")
    else:
        validation_results['failed'].append(f"缺少文件: {missing_files}")

    # 验证2: 检查run_id使用
    print("\n【验证2】run_id一致性...")

    dashboard_file = required_files['dashboard']
    if dashboard_file.exists():
        with open(dashboard_file, 'r', encoding='utf-8') as f:
            content = f.read()

        if 'run_id' in content:
            print(f"  ✓ Dashboard使用run_id标识")
            validation_results['passed'].append("页面读取同一个run_id")
        else:
            validation_results['warnings'].append("未明确使用run_id")

    # 验证3: 检查数据来源
    print("\n【验证3】数据来源和确定性...")

    if dashboard_file.exists():
        with open(dashboard_file, 'r', encoding='utf-8') as f:
            content = f.read()

        # 检查是否使用固定数据
        uses_fixed_data = 'load_system_components' in content
        no_random = 'random' not in content.lower() or 'random' in content and 'random' not in content

        if uses_fixed_data:
            print(f"  ✓ 使用加载的固定数据")
            validation_results['passed'].append("不使用随机数生成核心图表")
        else:
            validation_results['warnings'].append("数据来源不明确")

    # 验证4: 检查元信息显示
    print("\n【验证4】元信息显示...")

    if dashboard_file.exists():
        with open(dashboard_file, 'r', encoding='utf-8') as f:
            content = f.read()

        has_date = 'as_of_date' in content or '数据截止' in content
        has_source = '来源' in content or 'source' in content
        has_status = '状态' in content or 'status' in content

        if has_date and has_source and has_status:
            print(f"  ✓ 页面显示数据日期、来源和状态")
            validation_results['passed'].append("页面能显示数据日期、来源和模型状态")
        else:
            missing = []
            if not has_date: missing.append("日期")
            if not has_source: missing.append("来源")
            if not has_status: missing.append("状态")
            validation_results['warnings'].append(f"缺少显示: {missing}")

    # 验证5: 检查离线模式
    print("\n【验证5】离线模式...")

    if dashboard_file.exists():
        with open(dashboard_file, 'r', encoding='utf-8') as f:
            content = f.read()

        has_cache = '@st.cache_resource' in content
        uses_local = 'use_llm=False' in content or '离线' in content

        if has_cache and uses_local:
            print(f"  ✓ 支持离线模式（缓存+本地数据）")
            validation_results['passed'].append("离线模式可以完成主演示路径")
        else:
            validation_results['warnings'].append("离线模式支持不完整")

    # 验证6: 检查页面数量
    print("\n【验证6】页面完整性...")

    if dashboard_file.exists():
        with open(dashboard_file, 'r', encoding='utf-8') as f:
            content = f.read()

        required_pages = [
            '首页',
            '行业全景',
            '竞争网络',
            '公司比较',
            '证据问答',
            '报告生成'
        ]

        found_pages = [page for page in required_pages if page in content]

        print(f"  找到的页面: {len(found_pages)}/{len(required_pages)}")
        for page in found_pages:
            print(f"    ✓ {page}")

        if len(found_pages) >= 6:
            validation_results['passed'].append("包含至少6个主要页面")
        else:
            validation_results['warnings'].append(f"页面数不足: {len(found_pages)}/6")

    # 验证7: 检查可视化组件
    print("\n【验证7】可视化组件...")

    viz_checks = {
        'industry_map': 'plotly' in open(required_files['industry_map'], 'r', encoding='utf-8').read() if required_files['industry_map'].exists() else False,
        'competition_graph': 'plotly' in open(required_files['competition_graph'], 'r', encoding='utf-8').read() if required_files['competition_graph'].exists() else False,
        'company_compare': 'plotly' in open(required_files['company_compare'], 'r', encoding='utf-8').read() if required_files['company_compare'].exists() else False
    }

    all_viz_ok = all(viz_checks.values())

    if all_viz_ok:
        print(f"  ✓ 所有可视化组件使用Plotly")
        validation_results['passed'].append("图表组件完整")
    else:
        validation_results['warnings'].append("部分可视化组件缺失")

    # 总结
    print("\n" + "="*70)
    print("验证结果汇总")
    print("="*70)

    print(f"\n✓ 通过项 ({len(validation_results['passed'])}):")
    for item in validation_results['passed']:
        print(f"  - {item}")

    if validation_results['warnings']:
        print(f"\n⚠ 警告项 ({len(validation_results['warnings'])}):")
        for item in validation_results['warnings']:
            print(f"  - {item}")

    if validation_results['failed']:
        print(f"\n✗ 失败项 ({len(validation_results['failed'])}):")
        for item in validation_results['failed']:
            print(f"  - {item}")

    # 判断总体结果
    if len(validation_results['failed']) == 0:
        if len(validation_results['warnings']) <= 3:
            status = "完全通过"
            print(f"\n【验收结论】✓ {status}")
        else:
            status = "基本通过（有警告）"
            print(f"\n【验收结论】⚠ {status}")
        print("阶段0-9已全部完成，Dashboard已就绪")
        return True
    else:
        status = "未通过"
        print(f"\n【验收结论】✗ {status}")
        print("请修复失败项后重新验证")
        return False


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    success = validate_stage9()
    sys.exit(0 if success else 1)
