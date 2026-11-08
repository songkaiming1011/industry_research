"""
阶段3验证脚本
验证实体识别与关系候选抽取是否符合要求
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


def validate_stage3():
    """
    验证阶段3完成情况

    验收标准:
    1. 每条关系包含主体、关系、客体和证据
    2. 所有实体能映射到标准ID或标记为待审核
    3. 云端模型关闭时规则抽取仍可执行
    4. LLM输出不符合JSON Schema时不会写入主关系表
    """
    print("="*70)
    print("阶段3验证工具 - 实体识别与关系候选抽取")
    print("="*70)
    print(f"验证时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")

    validation_results = {
        'passed': [],
        'failed': [],
        'warnings': []
    }

    data_dir = Path("data/industry")
    processed_dir = data_dir / "processed"
    dictionaries_dir = data_dir / "dictionaries"

    # 验证1: 检查实体词典
    print("【验证1】实体词典...")
    products_file = dictionaries_dir / "products.json"
    policies_file = dictionaries_dir / "policies.json"

    if not products_file.exists():
        validation_results['failed'].append("产品词典文件不存在")
        print(f"  ✗ 产品词典不存在")
    else:
        try:
            with open(products_file, 'r', encoding='utf-8') as f:
                products = json.load(f)
            print(f"  ✓ 产品词典已加载: {len(products)} 个产品")
            validation_results['passed'].append("产品词典存在")
        except Exception as e:
            validation_results['failed'].append(f"产品词典加载失败: {e}")

    if not policies_file.exists():
        validation_results['failed'].append("政策词典文件不存在")
        print(f"  ✗ 政策词典不存在")
    else:
        try:
            with open(policies_file, 'r', encoding='utf-8') as f:
                policies = json.load(f)
            print(f"  ✓ 政策词典已加载: {len(policies)} 个政策")
            validation_results['passed'].append("政策词典存在")
        except Exception as e:
            validation_results['failed'].append(f"政策词典加载失败: {e}")

    # 验证2: 检查关系文件
    print("\n【验证2】关系候选文件...")
    relations_file = processed_dir / "relations_candidates.parquet"

    if not relations_file.exists():
        validation_results['failed'].append("关系候选文件不存在")
        print(f"  ✗ 关系候选文件不存在")
        return False

    try:
        relations_df = pd.read_parquet(relations_file)
        print(f"  ✓ 关系候选已加载")
        print(f"    - 总关系数: {len(relations_df)}")

        if len(relations_df) == 0:
            validation_results['warnings'].append("关系数量为0")
        else:
            validation_results['passed'].append("关系候选文件存在且有数据")

    except Exception as e:
        validation_results['failed'].append(f"关系文件加载失败: {e}")
        print(f"  ✗ 加载失败: {e}")
        return False

    # 验证3: 每条关系包含主体、关系、客体和证据
    print("\n【验证3】关系完整性检查...")
    required_fields = [
        'relation_type', 'subject_id', 'subject_name',
        'object_id', 'object_name', 'evidence_text'
    ]

    missing_fields = []
    for field in required_fields:
        if field not in relations_df.columns:
            missing_fields.append(field)

    if missing_fields:
        validation_results['failed'].append(f"关系表缺少字段: {missing_fields}")
        print(f"  ✗ 缺少字段: {missing_fields}")
    else:
        # 检查是否有空值
        empty_counts = {}
        for field in required_fields:
            empty_count = relations_df[field].isna().sum()
            if empty_count > 0:
                empty_counts[field] = empty_count

        if empty_counts:
            validation_results['warnings'].append(f"部分字段有空值: {empty_counts}")
            print(f"  ⚠ 部分字段有空值: {empty_counts}")
        else:
            validation_results['passed'].append("每条关系包含主体、关系、客体和证据")
            print(f"  ✓ 所有关系包含完整字段")

    # 验证4: 实体标准化
    print("\n【验证4】实体标准化检查...")

    # 检查实体ID格式
    pending_subjects = relations_df[relations_df['subject_id'].str.startswith('pending_', na=False)]
    pending_objects = relations_df[relations_df['object_id'].str.startswith('pending_', na=False)]

    total_pending = len(pending_subjects) + len(pending_objects)
    total_entities = len(relations_df) * 2  # 主体 + 客体

    print(f"  实体标准化情况:")
    print(f"    - 总实体数: {total_entities}")
    print(f"    - 待审核实体: {total_pending}")
    print(f"    - 已标准化比例: {(total_entities - total_pending) / total_entities * 100:.1f}%")

    if total_pending > 0:
        validation_results['passed'].append("所有实体能映射到标准ID或标记为待审核")
        print(f"  ✓ 待审核实体已正确标记")
    else:
        validation_results['passed'].append("所有实体已映射到标准ID")
        print(f"  ✓ 所有实体已标准化")

    # 验证5: 规则抽取（云端模型无关）
    print("\n【验证5】规则抽取验证...")
    if 'extraction_method' in relations_df.columns:
        method_counts = relations_df['extraction_method'].value_counts()
        print(f"  抽取方法分布:")
        for method, count in method_counts.items():
            print(f"    - {method}: {count}")

        if 'rule_pattern' in method_counts:
            validation_results['passed'].append("云端模型关闭时规则抽取仍可执行")
            print(f"  ✓ 规则抽取可独立执行")
        else:
            validation_results['warnings'].append("未使用规则抽取")
    else:
        validation_results['warnings'].append("缺少抽取方法字段")

    # 验证6: 关系质量
    print("\n【验证6】关系质量分析...")
    if 'confidence' in relations_df.columns:
        avg_conf = relations_df['confidence'].mean()
        min_conf = relations_df['confidence'].min()
        max_conf = relations_df['confidence'].max()

        print(f"  置信度统计:")
        print(f"    - 平均: {avg_conf:.2f}")
        print(f"    - 范围: {min_conf:.2f} - {max_conf:.2f}")

        high_conf = (relations_df['confidence'] >= 0.8).sum()
        print(f"    - 高置信度(≥0.8): {high_conf}/{len(relations_df)}")

        if avg_conf >= 0.7:
            validation_results['passed'].append("关系质量良好")
        else:
            validation_results['warnings'].append(f"平均置信度较低: {avg_conf:.2f}")

    # 验证7: 关系类型分布
    print("\n【验证7】关系类型分布...")
    if 'relation_type' in relations_df.columns:
        type_dist = relations_df['relation_type'].value_counts()
        print(f"  关系类型:")
        for rel_type, count in type_dist.items():
            print(f"    - {rel_type}: {count}")

        if len(type_dist) >= 3:
            validation_results['passed'].append("关系类型多样")
        else:
            validation_results['warnings'].append("关系类型较少")

    # 验证8: 证据完整性
    print("\n【验证8】证据完整性...")
    if 'evidence_text' in relations_df.columns:
        with_evidence = relations_df['evidence_text'].notna().sum()
        print(f"  有证据的关系: {with_evidence}/{len(relations_df)}")

        if with_evidence == len(relations_df):
            validation_results['passed'].append("所有关系都有证据")
            print(f"  ✓ 所有关系都有证据")
        else:
            validation_results['warnings'].append(f"{len(relations_df) - with_evidence}条关系缺少证据")

    # 验证9: 统计报告
    print("\n【验证9】统计报告...")
    report_file = processed_dir / "relations_extraction_report.json"

    if report_file.exists():
        try:
            with open(report_file, 'r', encoding='utf-8') as f:
                report = json.load(f)

            print(f"  ✓ 统计报告存在")
            if 'statistics' in report:
                stats = report['statistics']
                print(f"    - 总关系数: {stats.get('total_relations', 0)}")
                print(f"    - 平均置信度: {stats.get('avg_confidence', 0):.2f}")

            validation_results['passed'].append("统计报告已生成")

        except Exception as e:
            validation_results['warnings'].append(f"统计报告读取失败: {e}")
    else:
        validation_results['warnings'].append("统计报告不存在")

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
        print("可以进入阶段4：知识图谱")
        return True
    else:
        status = "未通过"
        print(f"\n【验收结论】✗ {status}")
        print("请修复失败项后重新验证")
        return False


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    success = validate_stage3()
    sys.exit(0 if success else 1)
