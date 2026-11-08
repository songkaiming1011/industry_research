"""
构建财务比较分析脚本
整合财务计算、同业比较和竞争评分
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
import json
from datetime import datetime


def build_financial_analysis():
    """
    构建财务比较分析主流程
    """
    print("="*70)
    print("财务比较分析构建工具")
    print("="*70)
    print(f"开始时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")

    data_dir = Path("data/industry")
    processed_dir = data_dir / "processed"
    processed_dir.mkdir(parents=True, exist_ok=True)

    # 步骤1: 初始化计算器
    print("【步骤1/5】初始化财务计算器...")
    try:
        calculator = MetricCalculator(data_dir=str(data_dir))
        df = calculator.load_metrics()
        print(f"✓ 已加载 {len(df)} 条财务指标")

        # 显示指标分布
        metrics = df['metric_name'].unique()
        companies = df['company_id'].unique()
        print(f"  - 指标类型: {len(metrics)} 种")
        print(f"  - 公司数: {len(companies)} 家")

    except Exception as e:
        print(f"✗ 初始化失败: {e}")
        return False

    # 步骤2: 创建横向比较表
    print("\n【步骤2/5】创建横向比较表...")
    try:
        comparison = PeerComparison(calculator)

        # 选择报告期
        report_period = '2023-12-31'

        # 创建比较表
        comparison_table = comparison.create_comparison_table(
            df,
            metric_names=metrics.tolist(),
            company_ids=companies.tolist(),
            report_period=report_period
        )

        print(f"✓ 比较表已生成")
        print(f"  - 报告期: {report_period}")
        print(f"  - 指标数: {len(metrics)}")
        print(f"  - 公司数: {len(companies)}")

        # 保存比较表
        comparison_file = processed_dir / "peer_comparison_table.csv"
        comparison_table.to_csv(comparison_file, index=False, encoding='utf-8-sig')
        print(f"  - 已保存到: {comparison_file}")

    except Exception as e:
        print(f"✗ 创建失败: {e}")
        import traceback
        traceback.print_exc()

    # 步骤3: 计算竞争评分
    print("\n【步骤3/5】计算竞争评分...")
    try:
        scorer = CompetitiveScore()

        scores_list = []

        for company_id in companies:
            peer_ids = [c for c in companies if c != company_id]

            score_result = scorer.calculate_competitive_score(
                df, company_id, report_period, peer_ids
            )

            scores_list.append(score_result)

            print(f"  {company_id}: {score_result['total_score']:.1f}分 ({score_result['grade']})")

        print(f"\n✓ 评分计算完成")

        # 保存评分
        scores_file = processed_dir / "competitive_scores.json"
        with open(scores_file, 'w', encoding='utf-8') as f:
            json.dump(scores_list, f, ensure_ascii=False, indent=2)
        print(f"  - 已保存到: {scores_file}")

    except Exception as e:
        print(f"✗ 计算失败: {e}")
        import traceback
        traceback.print_exc()

    # 步骤4: 生成分析报告
    print("\n【步骤4/5】生成分析报告...")
    try:
        # 选择一家公司做详细分析
        target_company = companies[0]
        peer_ids = companies[1:].tolist()

        # 优劣势分析
        analysis = comparison.identify_strengths_weaknesses(
            df, target_company, peer_ids, report_period, metrics.tolist()
        )

        # 生成摘要
        summary = comparison.generate_comparison_summary(
            df, target_company, peer_ids, report_period
        )

        print(f"✓ 分析报告已生成")
        print(f"  - 目标公司: {target_company}")
        print(f"  - 优势指标: {len(analysis['strengths'])} 个")
        print(f"  - 劣势指标: {len(analysis['weaknesses'])} 个")
        print(f"  - 综合评估: {summary['overall_assessment']}")

        # 保存报告
        report_file = processed_dir / "financial_analysis_report.json"
        report_data = {
            'generated_at': datetime.now().isoformat(),
            'target_company': target_company,
            'report_period': report_period,
            'summary': summary,
            'detailed_analysis': analysis
        }

        with open(report_file, 'w', encoding='utf-8') as f:
            json.dump(report_data, f, ensure_ascii=False, indent=2)

        print(f"  - 已保存到: {report_file}")

    except Exception as e:
        print(f"✗ 生成失败: {e}")
        import traceback
        traceback.print_exc()

    # 步骤5: 生成使用示例
    print("\n【步骤5/5】生成使用示例...")
    try:
        examples = {
            'metric_calculation': {
                'description': '计算财务指标',
                'code': '''
from industry_finance.metric_calculator import MetricCalculator

calculator = MetricCalculator()
df = calculator.load_metrics()

# 获取指标详情
result = calculator.get_metric_with_calculation(
    df, '营业收入', 'CATL', '2023-12-31'
)
'''
            },
            'peer_comparison': {
                'description': '同业比较',
                'code': '''
from industry_finance.peer_comparison import PeerComparison

comparison = PeerComparison(calculator)

# 创建比较表
table = comparison.create_comparison_table(
    df,
    metric_names=['营业收入', '净利润'],
    company_ids=['CATL', 'BYD'],
    report_period='2023-12-31'
)
'''
            },
            'competitive_score': {
                'description': '竞争力评分',
                'code': '''
from industry_finance.competitive_score import CompetitiveScore

scorer = CompetitiveScore()

# 计算评分
score = scorer.calculate_competitive_score(
    df, 'CATL', '2023-12-31', ['BYD', 'CALB']
)
'''
            }
        }

        examples_file = processed_dir / "financial_analysis_examples.json"
        with open(examples_file, 'w', encoding='utf-8') as f:
            json.dump(examples, f, ensure_ascii=False, indent=2)

        print(f"✓ 使用示例已生成")
        print(f"  - 已保存到: {examples_file}")

    except Exception as e:
        print(f"✗ 生成失败: {e}")

    # 完成总结
    print("\n" + "="*70)
    print("财务比较分析构建完成")
    print("="*70)

    print(f"\n生成的文件:")
    print(f"  1. {comparison_file}")
    print(f"  2. {scores_file}")
    print(f"  3. {report_file}")
    print(f"  4. {examples_file}")

    print(f"\n分析摘要:")
    print(f"  - 指标类型: {len(metrics)}")
    print(f"  - 公司数: {len(companies)}")
    print(f"  - 报告期: {report_period}")

    print(f"\n结束时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    return True


if __name__ == '__main__':
    from industry_core.cli import legacy_stage_main
    raise SystemExit(legacy_stage_main('finance'))
