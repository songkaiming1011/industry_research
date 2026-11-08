"""
构建知识图谱脚本
整合关系数据构建可查询的知识图谱
"""
import sys
from pathlib import Path
from typing import Dict, List

# 设置输出编码

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from knowledge.graph_builder import KnowledgeGraphBuilder
from knowledge.graph_queries import GraphQueries
from knowledge.entity_dictionary import EntityDictionary
import pandas as pd
import json
from datetime import datetime


def build_knowledge_graph():
    """
    构建知识图谱主流程
    """
    # Legacy path only; the V2 build is `--stage graph` via industry_core.cli.
    from industry_visualization.industry_map import IndustryMapVisualizer  # noqa: F401
    from industry_visualization.competition_graph import CompetitionGraphVisualizer  # noqa: F401

    print("="*70)
    print("知识图谱构建工具")
    print("="*70)
    print(f"开始时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")

    data_dir = Path("data/industry")
    processed_dir = data_dir / "processed"

    # 步骤1: 加载实体词典
    print("【步骤1/8】加载实体词典...")
    try:
        dictionary = EntityDictionary(data_dir=str(data_dir))
        dictionary.create_product_dictionary()
        dictionary.create_policy_dictionary()
        print(f"✓ 实体词典已加载")
        print(f"  - 公司数: {len(dictionary.companies)}")
        print(f"  - 产品数: {len(dictionary.products)}")
        print(f"  - 政策数: {len(dictionary.policies)}")
    except Exception as e:
        print(f"✗ 加载失败: {e}")
        return False

    # 步骤2: 加载关系数据
    print("\n【步骤2/8】加载关系数据...")
    try:
        relations_file = processed_dir / "relations_candidates.parquet"
        if not relations_file.exists():
            print(f"✗ 关系文件不存在: {relations_file}")
            return False

        relations_df = pd.read_parquet(relations_file)
        print(f"✓ 已加载 {len(relations_df)} 条关系")

        # 显示关系分布
        type_dist = relations_df['relation_type'].value_counts()
        print(f"  关系类型分布:")
        for rel_type, count in type_dist.items():
            print(f"    - {rel_type}: {count}")

    except Exception as e:
        print(f"✗ 加载失败: {e}")
        return False

    # 步骤3: 构建图谱
    print("\n【步骤3/8】构建知识图谱...")
    try:
        builder = KnowledgeGraphBuilder(data_dir=str(data_dir))
        graph = builder.build_graph_from_relations(relations_df, dictionary)

        print(f"✓ 图谱构建完成")

    except Exception as e:
        print(f"✗ 构建失败: {e}")
        return False

    # 步骤4: 计算中心性指标
    print("\n【步骤4/8】计算中心性指标...")
    try:
        centrality = builder.calculate_centrality()

        # 显示Top节点
        print(f"\n  PageRank Top 5:")
        pagerank_sorted = sorted(
            centrality['pagerank'].items(),
            key=lambda x: x[1],
            reverse=True
        )[:5]
        for node_id, score in pagerank_sorted:
            name = graph.nodes[node_id].get('name', node_id)
            print(f"    - {name}: {score:.4f}")

    except Exception as e:
        print(f"✗ 计算失败: {e}")

    # 步骤5: 图谱统计
    print("\n【步骤5/8】生成图谱统计...")
    try:
        stats = builder.get_graph_statistics()

        print(f"✓ 图谱统计:")
        print(f"  - 节点数: {stats['nodes']}")
        print(f"  - 边数: {stats['edges']}")
        print(f"  - 密度: {stats['density']:.4f}")
        print(f"  - 是否连通: {stats['is_connected']}")

        if 'nodes_by_type' in stats:
            print(f"  节点类型分布:")
            for node_type, count in stats['nodes_by_type'].items():
                print(f"    - {node_type}: {count}")

        if 'edges_by_type' in stats:
            print(f"  边类型分布:")
            for edge_type, count in stats['edges_by_type'].items():
                print(f"    - {edge_type}: {count}")

    except Exception as e:
        print(f"✗ 统计失败: {e}")
        stats = {}

    # 步骤6: 保存图谱快照
    print("\n【步骤6/8】保存图谱快照...")
    try:
        pickle_file, json_file = builder.save_snapshot()

    except Exception as e:
        print(f"✗ 保存失败: {e}")
        return False

    # 步骤7: 导出可视化数据
    print("\n【步骤7/8】导出可视化数据...")
    try:
        # PyVis格式
        vis_data = builder.export_for_visualization('pyvis')
        vis_file = processed_dir / "graph_visualization_pyvis.json"
        with open(vis_file, 'w', encoding='utf-8') as f:
            json.dump(vis_data, f, ensure_ascii=False, indent=2)
        print(f"✓ PyVis数据已保存到: {vis_file}")

        # Plotly格式
        plotly_data = builder.export_for_visualization('plotly')
        plotly_file = processed_dir / "graph_visualization_plotly.json"
        with open(plotly_file, 'w', encoding='utf-8') as f:
            json.dump(plotly_data, f, ensure_ascii=False, indent=2)
        print(f"✓ Plotly数据已保存到: {plotly_file}")

    except Exception as e:
        print(f"✗ 导出失败: {e}")

    # 步骤8: 生成查询示例
    print("\n【步骤8/8】生成查询示例...")
    try:
        queries = GraphQueries(graph)

        examples = {
            'generated_at': datetime.now().isoformat(),
            'graph_statistics': stats,
            'query_examples': []
        }

        # 示例1: 获取公司关系
        company_nodes = [
            node for node, data in graph.nodes(data=True)
            if data.get('type') == 'company'
        ]

        if company_nodes:
            sample_company = company_nodes[0]
            company_name = graph.nodes[sample_company].get('name', sample_company)

            relations = queries.get_node_relations(sample_company)
            examples['query_examples'].append({
                'query_type': 'get_node_relations',
                'node': company_name,
                'node_id': sample_company,
                'result_count': len(relations),
                'sample_relations': relations[:3] if len(relations) > 3 else relations
            })

            # 示例2: 获取产品
            products = queries.get_products(sample_company)
            if products:
                examples['query_examples'].append({
                    'query_type': 'get_products',
                    'company': company_name,
                    'products': products
                })

            # 示例3: 获取竞争对手
            competitors = queries.get_competitors(sample_company)
            if competitors:
                examples['query_examples'].append({
                    'query_type': 'get_competitors',
                    'company': company_name,
                    'competitors': competitors
                })

        # 保存示例
        examples_file = processed_dir / "graph_query_examples.json"
        with open(examples_file, 'w', encoding='utf-8') as f:
            json.dump(examples, f, ensure_ascii=False, indent=2)

        print(f"✓ 查询示例已保存到: {examples_file}")
        print(f"  - 示例查询数: {len(examples['query_examples'])}")

    except Exception as e:
        print(f"✗ 生成示例失败: {e}")

    # 完成总结
    print("\n" + "="*70)
    print("知识图谱构建完成")
    print("="*70)

    print(f"\n生成的文件:")
    print(f"  1. {pickle_file}")
    print(f"  2. {json_file}")
    print(f"  3. {vis_file}")
    print(f"  4. {plotly_file}")
    print(f"  5. {examples_file}")

    print(f"\n图谱摘要:")
    print(f"  - 节点数: {stats.get('nodes', 0)}")
    print(f"  - 边数: {stats.get('edges', 0)}")
    print(f"  - 密度: {stats.get('density', 0):.4f}")
    print(f"  - 连通: {'是' if stats.get('is_connected', False) else '否'}")

    print(f"\n结束时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    return True


if __name__ == '__main__':
    from industry_core.cli import legacy_stage_main
    raise SystemExit(legacy_stage_main('graph'))
