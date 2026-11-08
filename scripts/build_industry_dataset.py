"""
构建行业数据集脚本
整合公司、指标和文档清单数据
"""
import sys
from pathlib import Path

# 设置输出编码

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from industry_finance.companies import CompanyRegistry, create_battery_industry_companies
from industry_finance.metric_loader import MetricLoader, create_sample_metrics
from ingestion.manifest_loader import ManifestLoader, create_sample_manifest
from industry_finance.data_quality import DataQualityChecker
import json
from datetime import datetime


def build_industry_dataset():
    """
    构建完整的行业数据集

    执行步骤:
    1. 创建公司主表
    2. 创建财务指标表
    3. 创建文档清单
    4. 执行数据质量检查
    5. 生成质量报告
    """
    print("="*70)
    print("行业数据集构建工具")
    print("="*70)
    print(f"开始时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")

    # 步骤1: 创建公司主表
    print("【步骤1/5】创建公司主表...")
    try:
        company_registry = CompanyRegistry()
        companies = create_battery_industry_companies()
        companies_df = company_registry.create_company_table(companies)

        company_file = company_registry.save_companies()
        print(f"✓ 公司主表已创建: {len(companies_df)} 家公司")
        print(f"  文件位置: {company_file}")
        print(f"  公司列表: {', '.join(companies_df['company_name'].tolist())}")

    except Exception as e:
        print(f"✗ 公司表创建失败: {e}")
        return False

    # 步骤2: 创建财务指标表
    print("\n【步骤2/5】创建财务指标表...")
    try:
        metric_loader = MetricLoader()
        metrics = create_sample_metrics()
        metrics_df = metric_loader.create_metrics_table(metrics)

        metrics_file = metric_loader.save_metrics()
        print(f"✓ 财务指标表已创建: {len(metrics_df)} 条记录")
        print(f"  文件位置: {metrics_file}")

        # 统计信息
        print(f"  公司数: {metrics_df['company_id'].nunique()}")
        print(f"  指标类型数: {metrics_df['metric_name'].nunique()}")
        print(f"  报告期数: {metrics_df['period'].nunique()}")

    except Exception as e:
        print(f"✗ 指标表创建失败: {e}")
        return False

    # 步骤3: 创建文档清单
    print("\n【步骤3/5】创建文档清单...")
    try:
        manifest_loader = ManifestLoader()
        documents = create_sample_manifest()
        manifest_df = manifest_loader.create_manifest(documents)

        manifest_file = manifest_loader.save_manifest()
        print(f"✓ 文档清单已创建: {len(manifest_df)} 份文档")
        print(f"  文件位置: {manifest_file}")

        # 按来源类型统计
        source_stats = manifest_df['source_type'].value_counts()
        print("  文档类型分布:")
        for source_type, count in source_stats.items():
            print(f"    - {source_type}: {count} 份")

    except Exception as e:
        print(f"✗ 文档清单创建失败: {e}")
        return False

    # 步骤4: 数据质量检查
    print("\n【步骤4/5】执行数据质量检查...")
    try:
        checker = DataQualityChecker()
        report = checker.generate_quality_report(
            companies_df, metrics_df, manifest_df
        )

        print(f"✓ 质量检查完成")
        print(f"  总体状态: {report['overall_status'].upper()}")

        # 详细结果
        print("\n  公司表:")
        print(f"    状态: {report['company_table']['status']}")
        if report['company_table']['issues']:
            print(f"    问题数: {len(report['company_table']['issues'])}")
        else:
            print("    ✓ 无问题")

        print("\n  指标表:")
        print(f"    状态: {report['metrics_table']['status']}")
        if report['metrics_table']['issues']:
            print(f"    问题数: {len(report['metrics_table']['issues'])}")
        else:
            print("    ✓ 无问题")
        if report['metrics_table']['warnings']:
            print(f"    警告数: {len(report['metrics_table']['warnings'])}")

        print("\n  文档清单:")
        print(f"    状态: {report['manifest']['status']}")
        if report['manifest']['issues']:
            print(f"    问题数: {len(report['manifest']['issues'])}")
        else:
            print("    ✓ 无问题")

        print("\n  数据一致性:")
        print(f"    状态: {report['consistency']['status']}")
        if report['consistency']['issues']:
            print(f"    问题数: {len(report['consistency']['issues'])}")
        else:
            print("    ✓ 无问题")

    except Exception as e:
        print(f"✗ 质量检查失败: {e}")
        return False

    # 步骤5: 保存质量报告
    print("\n【步骤5/5】保存质量报告...")
    try:
        report_file = checker.save_quality_report(report)
        print(f"✓ 质量报告已保存")
        print(f"  文件位置: {report_file}")

    except Exception as e:
        print(f"✗ 质量报告保存失败: {e}")
        return False

    # 完成总结
    print("\n" + "="*70)
    print("数据集构建完成")
    print("="*70)
    print(f"\n生成的文件:")
    print(f"  1. {company_file}")
    print(f"  2. {metrics_file}")
    print(f"  3. {manifest_file}")
    print(f"  4. {report_file}")

    print(f"\n数据集统计:")
    print(f"  - 行业: 动力电池")
    print(f"  - 公司数: {len(companies_df)}")
    print(f"  - 指标记录数: {len(metrics_df)}")
    print(f"  - 文档数: {len(manifest_df)}")
    print(f"  - 数据质量: {report['overall_status'].upper()}")

    print(f"\n结束时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    return True


if __name__ == '__main__':
    from industry_core.cli import legacy_stage_main
    raise SystemExit(legacy_stage_main('ingest'))
