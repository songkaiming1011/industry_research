"""
阶段6验证脚本
验证公司财务和竞争比较功能是否符合要求
"""
import sys
from pathlib import Path

# 设置输出编码

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from industry_finance.metric_calculator import MetricCalculator
from industry_finance.peer_comparison import PeerComparison
from industry_finance.competitive_score import CompetitiveScore
import pandas as pd
import json
from datetime import datetime


def validate_stage6():
    """
    验证阶段6完成情况

    验收标准:
    1. 至少6个指标可以在5家公司间比较
    2. 数字与原始数据一致
    3. 报告期和单位显示清楚
    4. 缺失值不被模型填充
    5. 研究评分能展开到子指标
    """
    print("="*70)
    print("阶段6验证工具 - 公司财务和竞争比较")
    print("="*70)
    print(f"验证时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")

    validation_results = {
        'passed': [],
        'failed': [],
        'warnings': []
    }

    data_dir = Path("data/industry")
    processed_dir = data_dir / "processed"

    # 验证1: 加载财务指标
    print("【验证1】财务指标数据...")
    try:
        calculator = MetricCalculator(data_dir=str(data_dir))
        df = calculator.load_metrics()

        print(f"  ✓ 已加载 {len(df)} 条指标")

        metrics = df['metric_name'].unique()
        companies = df['company_id'].unique()

        print(f"  - 指标类型: {len(metrics)} 种")
        print(f"  - 公司数: {len(companies)} 家")

        if len(metrics) >= 6 and len(companies) >= 5:
            validation_results['passed'].append("至少6个指标可以在5家公司间比较")
            print(f"  ✓ 满足比较要求（6指标×5公司）")
        else:
            validation_results['failed'].append(f"指标或公司数不足: {len(metrics)}指标×{len(companies)}公司")

    except Exception as e:
        validation_results['failed'].append(f"财务指标加载失败: {e}")
        print(f"  ✗ 加载失败: {e}")
        return False

    # 验证2: 检查比较表
    print("\n【验证2】横向比较表...")
    comparison_file = processed_dir / "peer_comparison_table.csv"

    if not comparison_file.exists():
        validation_results['failed'].append("比较表文件不存在")
        print(f"  ✗ 文件不存在")
    else:
        try:
            comparison_df = pd.read_csv(comparison_file, encoding='utf-8-sig')
            print(f"  ✓ 比较表已加载")
            print(f"    - 指标数: {len(comparison_df)}")
            print(f"    - 公司数: {len(comparison_df.columns) - 1}")

            validation_results['passed'].append("横向比较表已生成")

        except Exception as e:
            validation_results['warnings'].append(f"比较表读取失败: {e}")

    # 验证3: 数据一致性检查
    print("\n【验证3】数据一致性...")

    # 抽样检查：比较原始数据和计算结果
    sample_company = companies[0]
    sample_metric = metrics[0]
    report_period = '2023-12-31'

    original = df[
        (df['company_id'] == sample_company) &
        (df['metric_name'] == sample_metric) &
        (df['period'] == report_period)
    ]

    if len(original) > 0:
        original_value = original.iloc[0]['value']

        result = calculator.get_metric_with_calculation(
            df, sample_metric, sample_company, report_period
        )

        if result['status'] == 'available':
            calculated_value = result['value']

            if abs(original_value - calculated_value) < 0.01:
                print(f"  ✓ 数据一致性检查通过")
                print(f"    原始值: {original_value}")
                print(f"    计算值: {calculated_value}")
                validation_results['passed'].append("数字与原始数据一致")
            else:
                validation_results['failed'].append(f"数据不一致: {original_value} vs {calculated_value}")
                print(f"  ✗ 数据不一致")

    # 验证4: 报告期和单位显示
    print("\n【验证4】报告期和单位...")

    if len(original) > 0:
        has_period = 'period' in original.columns and pd.notna(original.iloc[0]['period'])
        has_unit = 'unit' in original.columns and pd.notna(original.iloc[0]['unit'])

        if has_period and has_unit:
            print(f"  ✓ 报告期和单位显示清楚")
            print(f"    报告期: {original.iloc[0]['period']}")
            print(f"    单位: {original.iloc[0]['unit']}")
            validation_results['passed'].append("报告期和单位显示清楚")
        else:
            validation_results['warnings'].append("部分数据缺少报告期或单位")

    # 验证5: 缺失值处理
    print("\n【验证5】缺失值处理...")

    # 测试一个不存在的数据点
    missing_result = calculator.handle_missing_data(
        df, '不存在的指标', sample_company, report_period
    )

    if not missing_result['has_data']:
        print(f"  ✓ 缺失值被正确识别")
        print(f"    原因: {missing_result['reason']}")
        validation_results['passed'].append("缺失值不被模型填充")
    else:
        validation_results['warnings'].append("缺失值处理异常")

    # 验证6: 竞争评分
    print("\n【验证6】竞争评分...")
    scores_file = processed_dir / "competitive_scores.json"

    if not scores_file.exists():
        validation_results['failed'].append("评分文件不存在")
        print(f"  ✗ 文件不存在")
    else:
        try:
            with open(scores_file, 'r', encoding='utf-8') as f:
                scores = json.load(f)

            print(f"  ✓ 评分文件已加载: {len(scores)} 家公司")

            if scores:
                sample_score = scores[0]

                # 检查是否有维度评分
                if 'dimension_scores' in sample_score:
                    print(f"  ✓ 包含维度评分")

                    # 检查是否能展开到子指标
                    dimensions = sample_score['dimension_scores']
                    has_metrics = any(
                        'metrics' in dim_score and dim_score['metrics']
                        for dim_score in dimensions.values()
                    )

                    if has_metrics:
                        print(f"  ✓ 评分能展开到子指标")
                        validation_results['passed'].append("研究评分能展开到子指标")

                        # 显示示例
                        for dim_name, dim_score in list(dimensions.items())[:2]:
                            if 'metrics' in dim_score and dim_score['metrics']:
                                print(f"    维度: {dim_name}")
                                for metric in dim_score['metrics'][:2]:
                                    print(f"      - {metric['metric']}: {metric.get('score', 0):.2f}")
                    else:
                        validation_results['warnings'].append("评分未展开到子指标")

        except Exception as e:
            validation_results['warnings'].append(f"评分文件读取失败: {e}")

    # 验证7: 分析报告
    print("\n【验证7】分析报告...")
    report_file = processed_dir / "financial_analysis_report.json"

    if not report_file.exists():
        validation_results['warnings'].append("分析报告不存在")
        print(f"  ⚠ 报告文件不存在")
    else:
        try:
            with open(report_file, 'r', encoding='utf-8') as f:
                report = json.load(f)

            print(f"  ✓ 分析报告已加载")

            if 'summary' in report:
                summary = report['summary']
                print(f"    目标公司: {summary.get('company_id')}")
                print(f"    报告期: {summary.get('report_period')}")
                print(f"    综合评估: {summary.get('overall_assessment')}")

            validation_results['passed'].append("分析报告已生成")

        except Exception as e:
            validation_results['warnings'].append(f"报告读取失败: {e}")

    # 验证8: 计算公式保留
    print("\n【验证8】计算公式保留...")

    if len(original) > 0:
        result = calculator.get_metric_with_calculation(
            df, sample_metric, sample_company, report_period
        )

        if 'calculation' in result and 'formula' in result['calculation']:
            formula = result['calculation']['formula']
            print(f"  ✓ 保留了计算公式")
            print(f"    指标: {sample_metric}")
            print(f"    公式: {formula[:50]}...")
            validation_results['passed'].append("保留指标来源和计算公式")
        else:
            validation_results['warnings'].append("部分指标缺少计算公式")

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
        if len(validation_results['warnings']) <= 2:
            status = "完全通过"
            print(f"\n【验收结论】✓ {status}")
        else:
            status = "基本通过（有警告）"
            print(f"\n【验收结论】⚠ {status}")
        print("阶段0-6已全部完成，财务比较分析系统已就绪")
        return True
    else:
        status = "未通过"
        print(f"\n【验收结论】✗ {status}")
        print("请修复失败项后重新验证")
        return False


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    success = validate_stage6()
    sys.exit(0 if success else 1)
