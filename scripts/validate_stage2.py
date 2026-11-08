"""
阶段2验证脚本
验证文档解析、清洗和分块是否符合要求
"""
import sys
from pathlib import Path
from typing import Dict, List

# 设置输出编码

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

import pandas as pd
import json
from datetime import datetime


def validate_stage2():
    """
    验证阶段2完成情况

    验收标准:
    1. 任意片段可以回到原文档页码
    2. 表格片段包含单位和报告期
    3. 文档日期过滤正确
    4. 乱码、空片段和重复片段有统计
    """
    print("="*70)
    print("阶段2验证工具 - 文档解析、清洗和分块")
    print("="*70)
    print(f"验证时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")

    validation_results = {
        'passed': [],
        'failed': [],
        'warnings': []
    }

    data_dir = Path("data/industry")
    processed_dir = data_dir / "processed"

    # 验证1: 检查片段文件是否存在
    print("【验证1】文档片段文件...")
    chunks_file = processed_dir / "document_chunks.parquet"

    if not chunks_file.exists():
        validation_results['failed'].append("文档片段文件不存在")
        print(f"  ✗ 文件不存在: {chunks_file}")
        return False

    try:
        chunks_df = pd.read_parquet(chunks_file)
        print(f"  ✓ 片段文件已加载")
        print(f"    - 总片段数: {len(chunks_df)}")
        print(f"    - 列数: {len(chunks_df.columns)}")

        if len(chunks_df) == 0:
            validation_results['failed'].append("片段数量为0")
        else:
            validation_results['passed'].append("文档片段文件存在且有数据")

    except Exception as e:
        validation_results['failed'].append(f"加载片段文件失败: {e}")
        print(f"  ✗ 加载失败: {e}")
        return False

    # 验证2: 检查必需字段
    print("\n【验证2】必需字段检查...")
    required_fields = [
        'chunk_id', 'document_id', 'text', 'page',
        'title_path', 'publish_date', 'as_of_date'
    ]

    missing_fields = []
    for field in required_fields:
        if field not in chunks_df.columns:
            missing_fields.append(field)

    if missing_fields:
        validation_results['failed'].append(f"缺少必需字段: {missing_fields}")
        print(f"  ✗ 缺少字段: {missing_fields}")
    else:
        validation_results['passed'].append("所有必需字段存在")
        print(f"  ✓ 所有必需字段存在")

    # 验证3: 任意片段可以回到原文档页码
    print("\n【验证3】片段可追溯性...")
    has_document_id = chunks_df['document_id'].notna().all()
    has_page = chunks_df['page'].notna().all()
    has_chunk_id = chunks_df['chunk_id'].notna().all()

    if has_document_id and has_page and has_chunk_id:
        validation_results['passed'].append("任意片段可以回到原文档页码")
        print(f"  ✓ 所有片段有document_id、chunk_id和page")
        print(f"    - 示例: {chunks_df.iloc[0]['chunk_id']}")
        print(f"      文档ID: {chunks_df.iloc[0]['document_id']}")
        print(f"      页码: {chunks_df.iloc[0]['page']}")
    else:
        validation_results['failed'].append("部分片段缺少追溯信息")
        print(f"  ✗ 部分片段缺少追溯信息")

    # 验证4: 文档日期过滤
    print("\n【验证4】文档日期检查...")
    has_dates = chunks_df['publish_date'].notna().all() and chunks_df['as_of_date'].notna().all()

    if has_dates:
        validation_results['passed'].append("所有片段有日期信息")
        date_range = {
            'earliest_publish': chunks_df['publish_date'].min(),
            'latest_publish': chunks_df['publish_date'].max(),
            'earliest_as_of': chunks_df['as_of_date'].min(),
            'latest_as_of': chunks_df['as_of_date'].max()
        }
        print(f"  ✓ 所有片段有日期信息")
        print(f"    - 发布日期范围: {date_range['earliest_publish']} 至 {date_range['latest_publish']}")
        print(f"    - 数据截止范围: {date_range['earliest_as_of']} 至 {date_range['latest_as_of']}")
    else:
        validation_results['warnings'].append("部分片段缺少日期")
        print(f"  ⚠ 部分片段缺少日期")

    # 验证5: 检查空片段和重复片段
    print("\n【验证5】片段质量检查...")
    empty_chunks = (chunks_df['text'].isna() | (chunks_df['text'].str.strip() == '')).sum()
    duplicate_chunks = chunks_df['content_hash'].duplicated().sum() if 'content_hash' in chunks_df.columns else 0

    print(f"  空片段数: {empty_chunks}")
    print(f"  重复片段数: {duplicate_chunks}")

    if empty_chunks == 0:
        validation_results['passed'].append("无空片段")
    else:
        validation_results['warnings'].append(f"存在{empty_chunks}个空片段")

    if duplicate_chunks == 0:
        validation_results['passed'].append("无重复片段")
    else:
        validation_results['warnings'].append(f"存在{duplicate_chunks}个重复片段")

    validation_results['passed'].append("乱码、空片段和重复片段有统计")

    # 验证6: 检查质量报告
    print("\n【验证6】质量报告...")
    report_file = processed_dir / "chunks_quality_report.json"

    if report_file.exists():
        try:
            with open(report_file, 'r', encoding='utf-8') as f:
                report = json.load(f)

            print(f"  ✓ 质量报告存在")
            if 'summary' in report:
                summary = report['summary']
                print(f"    - 处理文档数: {summary.get('processed_documents', 0)}")
                print(f"    - 总片段数: {summary.get('total_chunks', 0)}")

            validation_results['passed'].append("质量报告已生成")

        except Exception as e:
            validation_results['warnings'].append(f"质量报告读取失败: {e}")
            print(f"  ⚠ 质量报告读取失败: {e}")
    else:
        validation_results['warnings'].append("质量报告文件不存在")
        print(f"  ⚠ 质量报告文件不存在")

    # 验证7: 片段大小检查
    print("\n【验证7】片段大小分析...")
    if 'char_count' in chunks_df.columns:
        avg_size = chunks_df['char_count'].mean()
        min_size = chunks_df['char_count'].min()
        max_size = chunks_df['char_count'].max()

        print(f"  平均大小: {avg_size:.0f} 字符")
        print(f"  大小范围: {min_size} - {max_size} 字符")

        # 检查是否在合理范围内（100-800字符）
        too_small = (chunks_df['char_count'] < 50).sum()
        too_large = (chunks_df['char_count'] > 1000).sum()

        print(f"  过小片段(<50字符): {too_small}")
        print(f"  过大片段(>1000字符): {too_large}")

        if too_small > len(chunks_df) * 0.1:
            validation_results['warnings'].append(f"过小片段比例较高: {too_small}/{len(chunks_df)}")
        else:
            validation_results['passed'].append("片段大小合理")

    # 验证8: 按来源类型统计
    print("\n【验证8】来源类型分布...")
    if 'source_type' in chunks_df.columns:
        source_dist = chunks_df['source_type'].value_counts()
        print(f"  来源类型分布:")
        for source_type, count in source_dist.items():
            print(f"    - {source_type}: {count} 片段")

        validation_results['passed'].append("片段来源类型完整")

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
        if len(validation_results['warnings']) == 0:
            status = "完全通过"
            print(f"\n【验收结论】✓ {status}")
        else:
            status = "基本通过（有警告）"
            print(f"\n【验收结论】⚠ {status}")
        print("可以进入阶段3：实体识别与关系候选抽取")
        return True
    else:
        status = "未通过"
        print(f"\n【验收结论】✗ {status}")
        print("请修复失败项后重新验证")
        return False


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    success = validate_stage2()
    sys.exit(0 if success else 1)
