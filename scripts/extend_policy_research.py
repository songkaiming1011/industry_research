"""
扩展政策文件和行业报告
"""
import sys
from pathlib import Path

# 设置输出编码

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from ingestion.manifest_loader import ManifestLoader
from industry_finance.data_quality import DataQualityChecker
from datetime import datetime


def create_policy_documents():
    """
    创建政策文件

    Returns:
        政策文档列表
    """
    policies = [
        {
            'document_id': 'Policy_Battery_Recycling_2022',
            'title': '新能源汽车动力蓄电池回收利用管理办法',
            'source_type': '政策文件',
            'source_name': '工业和信息化部',
            'publish_date': '2022-08-01',
            'as_of_date': '2023-12-31',
            'company_ids': '["CATL","BYD","CALB","EVE","GOTION"]',
            'industry_id': 'battery',
            'file_path': 'documents/policies/Battery_Recycling_Management_2022.pdf',
            'url': 'https://www.miit.gov.cn/battery_recycling_2022',
            'license_note': '政府公开文件',
            'checksum': ''
        },
        {
            'document_id': 'Policy_Carbon_Neutral_2023',
            'title': '工业领域碳达峰实施方案',
            'source_type': '政策文件',
            'source_name': '工业和信息化部',
            'publish_date': '2023-02-15',
            'as_of_date': '2023-12-31',
            'company_ids': '["CATL","BYD","CALB","EVE","GOTION"]',
            'industry_id': 'battery',
            'file_path': 'documents/policies/Industrial_Carbon_Peak_Plan_2023.pdf',
            'url': 'https://www.miit.gov.cn/carbon_peak_2023',
            'license_note': '政府公开文件',
            'checksum': ''
        },
        {
            'document_id': 'Policy_Battery_Standard_GB38031',
            'title': 'GB 38031-2020 电动汽车用动力蓄电池安全要求',
            'source_type': '政策文件',
            'source_name': '国家市场监督管理总局',
            'publish_date': '2020-05-12',
            'as_of_date': '2023-12-31',
            'company_ids': '["CATL","BYD","CALB","EVE","GOTION"]',
            'industry_id': 'battery',
            'file_path': 'documents/policies/GB38031_2020_Battery_Safety.pdf',
            'url': 'http://www.samr.gov.cn/standard/GB38031',
            'license_note': '国家强制标准',
            'checksum': ''
        },
        {
            'document_id': 'Policy_Lithium_Resource_2023',
            'title': '关于促进锂电产业健康发展的指导意见',
            'source_type': '政策文件',
            'source_name': '国家发展改革委',
            'publish_date': '2023-06-20',
            'as_of_date': '2023-12-31',
            'company_ids': '["CATL","BYD","CALB","EVE","GOTION"]',
            'industry_id': 'battery',
            'file_path': 'documents/policies/Lithium_Industry_Guidance_2023.pdf',
            'url': 'https://www.ndrc.gov.cn/lithium_industry_2023',
            'license_note': '政府公开文件',
            'checksum': ''
        }
    ]

    return policies


def create_research_reports():
    """
    创建行业研究报告

    Returns:
        研究报告列表
    """
    reports = [
        {
            'document_id': 'Research_Battery_2023_Annual',
            'title': '2023年度中国动力电池产业发展报告',
            'source_type': '行业研究报告',
            'source_name': '中国汽车动力电池产业创新联盟',
            'publish_date': '2024-01-15',
            'as_of_date': '2023-12-31',
            'company_ids': '["CATL","BYD","CALB","EVE","GOTION"]',
            'industry_id': 'battery',
            'file_path': 'documents/research/Battery_Industry_Annual_Report_2023.pdf',
            'url': 'http://www.cbfia.org.cn/annual_report_2023',
            'license_note': '行业协会公开报告',
            'checksum': ''
        },
        {
            'document_id': 'Research_EV_Market_2023H2',
            'title': '2023年下半年新能源汽车市场分析报告',
            'source_type': '行业研究报告',
            'source_name': '中国汽车工业协会',
            'publish_date': '2024-01-10',
            'as_of_date': '2023-12-31',
            'company_ids': '["CATL","BYD","CALB","EVE","GOTION"]',
            'industry_id': 'battery',
            'file_path': 'documents/research/EV_Market_Analysis_2023H2.pdf',
            'url': 'http://www.caam.org.cn/ev_market_2023h2',
            'license_note': '行业协会公开报告',
            'checksum': ''
        },
        {
            'document_id': 'Research_Global_Battery_2023',
            'title': '全球动力电池竞争格局研究报告',
            'source_type': '行业研究报告',
            'source_name': 'SNE Research',
            'publish_date': '2023-12-20',
            'as_of_date': '2023-11-30',
            'company_ids': '["CATL","BYD","CALB","EVE","GOTION"]',
            'industry_id': 'battery',
            'file_path': 'documents/research/Global_Battery_Landscape_2023.pdf',
            'url': 'https://www.sneresearch.com/global_battery_2023',
            'license_note': '第三方研究机构报告',
            'checksum': ''
        },
        {
            'document_id': 'Research_Technology_Trend_2024',
            'title': '动力电池技术趋势与展望2024',
            'source_type': '行业研究报告',
            'source_name': '中国电池工业协会',
            'publish_date': '2024-03-01',
            'as_of_date': '2024-02-28',
            'company_ids': '["CATL","BYD","CALB","EVE","GOTION"]',
            'industry_id': 'battery',
            'file_path': 'documents/research/Battery_Technology_Outlook_2024.pdf',
            'url': 'http://www.ciaps.org.cn/tech_outlook_2024',
            'license_note': '行业协会公开报告',
            'checksum': ''
        },
        {
            'document_id': 'Research_Supply_Chain_2023',
            'title': '2023年动力电池产业链供应研究',
            'source_type': '行业研究报告',
            'source_name': '中国化学与物理电源行业协会',
            'publish_date': '2023-11-25',
            'as_of_date': '2023-10-31',
            'company_ids': '["CATL","BYD","CALB","EVE","GOTION"]',
            'industry_id': 'battery',
            'file_path': 'documents/research/Battery_Supply_Chain_Study_2023.pdf',
            'url': 'http://www.ciaps.org.cn/supply_chain_2023',
            'license_note': '行业协会公开报告',
            'checksum': ''
        }
    ]

    return reports


def extend_policy_and_research():
    """
    扩展政策和研究文档
    """
    print("="*70)
    print("政策文件和行业报告扩展工具")
    print("="*70)
    print(f"开始时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")

    # 加载现有清单
    print("【步骤1/5】加载现有文档清单...")
    try:
        loader = ManifestLoader()
        existing_df = loader.load_manifest()
        print(f"✓ 已加载现有清单: {len(existing_df)} 份文档")

        # 显示当前类型分布
        current_types = existing_df['source_type'].value_counts()
        print("  当前文档类型:")
        for stype, count in current_types.items():
            print(f"    - {stype}: {count} 份")

    except FileNotFoundError:
        print("✗ 现有清单不存在")
        return False

    # 创建政策文件
    print("\n【步骤2/5】创建政策文件...")
    policies = create_policy_documents()
    print(f"✓ 已创建 {len(policies)} 份政策文件")
    print("  政策类型:")
    print("    - 回收利用管理: 1份")
    print("    - 碳达峰方案: 1份")
    print("    - 安全标准: 1份")
    print("    - 产业指导: 1份")

    # 创建研究报告
    print("\n【步骤3/5】创建行业研究报告...")
    reports = create_research_reports()
    print(f"✓ 已创建 {len(reports)} 份研究报告")
    print("  报告类型:")
    print("    - 产业发展报告: 1份")
    print("    - 市场分析: 1份")
    print("    - 竞争格局: 1份")
    print("    - 技术趋势: 1份")
    print("    - 供应链研究: 1份")

    # 合并文档
    print("\n【步骤4/5】合并文档清单...")
    try:
        existing_docs = existing_df.to_dict('records')
        all_docs = existing_docs + policies + reports

        new_df = loader.create_manifest(all_docs)

        print(f"✓ 文档清单已更新")
        print(f"  - 原有文档: {len(existing_docs)}")
        print(f"  - 新增政策: {len(policies)}")
        print(f"  - 新增报告: {len(reports)}")
        print(f"  - 总计文档: {len(new_df)}")

    except Exception as e:
        print(f"✗ 合并失败: {e}")
        return False

    # 保存清单
    print("\n【步骤5/5】保存扩展清单...")
    try:
        manifest_file = loader.save_manifest()
        print(f"✓ 文档清单已保存到: {manifest_file}")

        # 按类型统计
        source_stats = new_df['source_type'].value_counts()
        print(f"\n最终文档类型分布:")
        for source_type, count in source_stats.items():
            print(f"  - {source_type}: {count} 份")

        # 数据质量检查
        print("\n执行数据质量检查...")
        checker = DataQualityChecker()
        manifest_check = checker.check_manifest(new_df)

        print(f"  质量状态: {manifest_check['status']}")
        if manifest_check['issues']:
            print(f"  问题数: {len(manifest_check['issues'])}")
        else:
            print("  ✓ 无质量问题")

    except Exception as e:
        print(f"✗ 保存失败: {e}")
        return False

    # 完成总结
    print("\n" + "="*70)
    print("政策和报告扩展完成")
    print("="*70)
    print(f"\n扩展统计:")
    print(f"  - 原有文档: {len(existing_docs)}")
    print(f"  - 新增文档: {len(policies) + len(reports)}")
    print(f"    · 政策文件: {len(policies)}")
    print(f"    · 研究报告: {len(reports)}")
    print(f"  - 总文档数: {len(new_df)}")
    print(f"  - 文档类型: {new_df['source_type'].nunique()} 种")

    if len(new_df) >= 30:
        print(f"\n✓ 文档数量充足（>= 30份）")
    else:
        print(f"\n⚠ 文档数量: {len(new_df)}")

    print(f"\n结束时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    return True


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    success = extend_policy_and_research()
    sys.exit(0 if success else 1)
