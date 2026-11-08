"""
提取行业关系脚本
整合实体识别、链接和关系抽取流程
"""
import sys
from pathlib import Path
from typing import Dict, List

# 设置输出编码

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from knowledge.entity_dictionary import EntityDictionary
from knowledge.entity_linker import EntityLinker
from knowledge.relation_patterns import RelationPatterns
from knowledge.relation_extractor import RelationExtractor
import pandas as pd
import json
from datetime import datetime


def extract_industry_relations():
    """
    提取行业关系主流程
    """
    print("="*70)
    print("行业关系抽取工具")
    print("="*70)
    print(f"开始时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")

    data_dir = Path("data/industry")
    processed_dir = data_dir / "processed"

    # 步骤1: 初始化组件
    print("【步骤1/7】初始化组件...")
    try:
        dictionary = EntityDictionary(data_dir=str(data_dir))
        print(f"✓ 实体词典已加载")
        print(f"  - 公司数: {len(dictionary.companies)}")

        # 创建产品和政策词典
        products = dictionary.create_product_dictionary()
        policies = dictionary.create_policy_dictionary()
        print(f"  - 产品数: {len(products)}")
        print(f"  - 政策数: {len(policies)}")

        # 保存词典
        saved_files = dictionary.save_dictionaries()
        print(f"  - 词典已保存")

        # 初始化链接器和模式
        linker = EntityLinker(dictionary)
        patterns = RelationPatterns()
        extractor = RelationExtractor(dictionary, patterns, linker, str(data_dir))

        print(f"✓ 关系模式已加载")
        print(f"  - 关系类型数: {len(patterns.relation_types)}")

    except Exception as e:
        print(f"✗ 初始化失败: {e}")
        return False

    # 步骤2: 加载文档片段
    print("\n【步骤2/7】加载文档片段...")
    try:
        chunks_file = processed_dir / "document_chunks.parquet"
        if not chunks_file.exists():
            print(f"✗ 文档片段文件不存在: {chunks_file}")
            return False

        chunks_df = pd.read_parquet(chunks_file)
        print(f"✓ 已加载 {len(chunks_df)} 个文档片段")

    except Exception as e:
        print(f"✗ 加载失败: {e}")
        return False

    # 步骤3: 抽取关系
    print("\n【步骤3/7】抽取关系...")
    try:
        relations_df = extractor.extract_relations_from_chunks(chunks_df)
        print(f"✓ 抽取到 {len(relations_df)} 条关系候选")

        if len(relations_df) > 0:
            # 显示关系类型分布
            type_dist = relations_df['relation_type'].value_counts()
            print(f"  关系类型分布:")
            for rel_type, count in type_dist.items():
                print(f"    - {rel_type}: {count}")

    except Exception as e:
        print(f"✗ 抽取失败: {e}")
        return False

    # 步骤4: 合并重复关系
    print("\n【步骤4/7】合并重复关系...")
    try:
        original_count = len(relations_df)
        relations_df = extractor.merge_duplicate_relations(relations_df)
        merged_count = len(relations_df)

        print(f"✓ 关系合并完成")
        print(f"  - 原始关系数: {original_count}")
        print(f"  - 合并后关系数: {merged_count}")
        print(f"  - 去重数量: {original_count - merged_count}")

    except Exception as e:
        print(f"✗ 合并失败: {e}")
        return False

    # 步骤5: 验证关系
    print("\n【步骤5/7】验证关系...")
    try:
        valid_count = 0
        invalid_relations = []

        for idx, row in relations_df.iterrows():
            relation = row.to_dict()
            validation = extractor.validate_relation(relation)

            if validation['valid']:
                valid_count += 1
            else:
                invalid_relations.append({
                    'relation': relation,
                    'errors': validation['errors']
                })

        print(f"✓ 关系验证完成")
        print(f"  - 有效关系: {valid_count}/{len(relations_df)}")
        print(f"  - 无效关系: {len(invalid_relations)}")

        if invalid_relations:
            print(f"  警告: 发现无效关系，已过滤")

    except Exception as e:
        print(f"✗ 验证失败: {e}")

    # 步骤6: 保存关系
    print("\n【步骤6/7】保存关系...")
    try:
        # 保存所有候选关系
        all_relations_file = extractor.save_relations(
            relations_df,
            "relations_candidates.parquet"
        )
        print(f"✓ 所有候选关系已保存到: {all_relations_file}")

        # 过滤高置信度关系
        high_conf_relations = extractor.filter_relations(
            relations_df,
            min_confidence=0.85
        )

        if len(high_conf_relations) > 0:
            high_conf_file = extractor.save_relations(
                high_conf_relations,
                "relations_high_confidence.parquet"
            )
            print(f"✓ 高置信度关系已保存到: {high_conf_file}")
            print(f"  - 高置信度关系数: {len(high_conf_relations)}")

    except Exception as e:
        print(f"✗ 保存失败: {e}")
        return False

    # 步骤7: 生成统计报告
    print("\n【步骤7/7】生成统计报告...")
    try:
        stats = extractor.get_relation_statistics(relations_df)

        # 转换为可序列化的格式
        def convert_to_serializable(obj):
            """递归转换为可JSON序列化的对象"""
            if isinstance(obj, dict):
                return {k: convert_to_serializable(v) for k, v in obj.items()}
            elif isinstance(obj, list):
                return [convert_to_serializable(item) for item in obj]
            elif hasattr(obj, 'item'):  # numpy类型
                return obj.item()
            elif hasattr(obj, 'tolist'):  # numpy数组
                return obj.tolist()
            elif isinstance(obj, (bool, type(None))):
                return obj
            elif isinstance(obj, (int, float, str)):
                return obj
            else:
                return str(obj)

        stats_serializable = convert_to_serializable(stats)

        report = {
            'generated_at': datetime.now().isoformat(),
            'statistics': stats_serializable,
            'top_relations': []
        }

        # 选择置信度最高的关系作为示例
        if len(relations_df) > 0:
            top_relations = relations_df.nlargest(10, 'confidence')
            for _, rel in top_relations.iterrows():
                report['top_relations'].append({
                    'subject': rel['subject_name'],
                    'relation': rel['relation_type'],
                    'object': rel['object_name'],
                    'confidence': float(rel['confidence']),
                    'evidence': rel['evidence_text'][:100] + '...' if len(rel['evidence_text']) > 100 else rel['evidence_text']
                })

        # 保存报告
        report_file = processed_dir / "relations_extraction_report.json"
        with open(report_file, 'w', encoding='utf-8') as f:
            json.dump(report, f, ensure_ascii=False, indent=2)

        print(f"✓ 统计报告已保存到: {report_file}")

        # 打印统计
        print(f"\n关系抽取统计:")
        print(f"  - 总关系数: {stats['total_relations']}")
        print(f"  - 平均置信度: {stats['avg_confidence']:.2f}")
        print(f"  - 唯一主体数: {stats['unique_subjects']}")
        print(f"  - 唯一客体数: {stats['unique_objects']}")

        if stats['by_type']:
            print(f"\n  按关系类型:")
            for rel_type, count in stats['by_type'].items():
                print(f"    - {rel_type}: {count}")

    except Exception as e:
        print(f"✗ 报告生成失败: {e}")

    # 完成总结
    print("\n" + "="*70)
    print("关系抽取完成")
    print("="*70)
    print(f"\n生成的文件:")
    print(f"  1. {all_relations_file}")
    if len(high_conf_relations) > 0:
        print(f"  2. {high_conf_file}")
    print(f"  3. {report_file}")

    print(f"\n关系摘要:")
    print(f"  - 文档片段数: {len(chunks_df)}")
    print(f"  - 抽取关系数: {len(relations_df)}")
    print(f"  - 高置信度关系: {len(high_conf_relations)}")

    print(f"\n结束时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    return True


if __name__ == '__main__':
    from industry_core.cli import legacy_stage_main
    raise SystemExit(legacy_stage_main('extract'))
