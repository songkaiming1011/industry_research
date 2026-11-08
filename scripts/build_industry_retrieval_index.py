"""
构建行业检索索引脚本
整合BM25和向量索引构建
"""
import sys
from pathlib import Path
from typing import Dict, List

# 设置输出编码

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from retrieval.bm25_index import BM25Index
from retrieval.vector_index import VectorIndex
from retrieval.reranker import Reranker
from retrieval.hybrid_retriever import HybridRetriever
from retrieval.citation_builder import CitationBuilder
import pandas as pd
import json
from datetime import datetime


def build_retrieval_index():
    """
    构建检索索引主流程
    """
    print("="*70)
    print("行业检索索引构建工具")
    print("="*70)
    print(f"开始时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")

    data_dir = Path("data/industry")
    processed_dir = data_dir / "processed"
    indices_dir = processed_dir / "indices"
    indices_dir.mkdir(parents=True, exist_ok=True)

    # 步骤1: 加载文档片段
    print("【步骤1/6】加载文档片段...")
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

    # 步骤2: 构建BM25索引
    print("\n【步骤2/6】构建BM25索引...")
    try:
        bm25_index = BM25Index(k1=1.5, b=0.75)
        bm25_index.build_index(chunks_df)

        # 保存索引
        bm25_file = indices_dir / "bm25_index.pkl"
        bm25_index.save_index(str(bm25_file))

    except Exception as e:
        print(f"✗ 构建失败: {e}")
        return False

    # 步骤3: 构建向量索引
    print("\n【步骤3/6】构建向量索引...")
    try:
        vector_index = VectorIndex()
        vector_index.build_index(chunks_df)

        # 保存索引
        vector_file = indices_dir / "vector_index.pkl"
        vector_index.save_index(str(vector_file))

    except Exception as e:
        print(f"✗ 构建失败: {e}")
        return False

    # 步骤4: 测试检索
    print("\n【步骤4/6】测试混合检索...")
    try:
        reranker = Reranker(
            quality_weight=0.3,
            time_weight=0.2,
            relevance_weight=0.5
        )

        retriever = HybridRetriever(
            bm25_index=bm25_index,
            vector_index=vector_index,
            reranker=reranker,
            bm25_weight=0.5,
            vector_weight=0.5
        )

        # 测试查询
        test_queries = [
            "宁德时代的产品有哪些",
            "比亚迪和宁德时代的竞争关系",
            "动力电池的政策支持"
        ]

        test_results = {}

        for query in test_queries:
            results = retriever.search(query, top_k=3)
            test_results[query] = {
                'num_results': len(results),
                'top_scores': [r['score'] for r in results]
            }

            print(f"\n  查询: {query}")
            print(f"  结果数: {len(results)}")
            if results:
                print(f"  最高分: {results[0]['score']:.4f}")

        print(f"\n✓ 检索测试完成")

    except Exception as e:
        print(f"✗ 测试失败: {e}")
        import traceback
        traceback.print_exc()

    # 步骤5: 生成配置文件
    print("\n【步骤5/6】生成配置文件...")
    try:
        config = {
            'generated_at': datetime.now().isoformat(),
            'indices': {
                'bm25': str(bm25_file),
                'vector': str(vector_file)
            },
            'parameters': {
                'bm25': {'k1': 1.5, 'b': 0.75},
                'reranker': {
                    'quality_weight': 0.3,
                    'time_weight': 0.2,
                    'relevance_weight': 0.5
                },
                'hybrid': {
                    'bm25_weight': 0.5,
                    'vector_weight': 0.5
                }
            },
            'statistics': {
                'num_documents': len(chunks_df),
                'num_tokens': bm25_index.num_docs,
                'vocab_size': len(bm25_index.idf_scores)
            },
            'test_results': test_results
        }

        config_file = indices_dir / "retrieval_config.json"
        with open(config_file, 'w', encoding='utf-8') as f:
            json.dump(config, f, ensure_ascii=False, indent=2)

        print(f"✓ 配置文件已保存到: {config_file}")

    except Exception as e:
        print(f"✗ 保存失败: {e}")

    # 步骤6: 生成使用示例
    print("\n【步骤6/6】生成使用示例...")
    try:
        examples = {
            'basic_search': {
                'description': '基础检索',
                'code': '''
from retrieval.bm25_index import BM25Index
from retrieval.vector_index import VectorIndex
from retrieval.reranker import Reranker
from retrieval.hybrid_retriever import HybridRetriever

# 加载索引
bm25_index = BM25Index()
bm25_index.load_index('data/industry/processed/indices/bm25_index.pkl')

vector_index = VectorIndex()
vector_index.load_index('data/industry/processed/indices/vector_index.pkl')

# 创建检索器
retriever = HybridRetriever(
    bm25_index=bm25_index,
    vector_index=vector_index,
    reranker=Reranker()
)

# 检索
results = retriever.search("宁德时代的产品", top_k=5)
'''
            },
            'filtered_search': {
                'description': '带过滤的检索',
                'code': '''
# 按公司过滤
results = retriever.search(
    "营业收入",
    top_k=5,
    company_ids=["CATL", "BYD"]
)

# 按来源类型过滤
results = retriever.search(
    "研发投入",
    top_k=5,
    source_types=["年报", "季报"]
)

# 按日期过滤
results = retriever.search(
    "最新政策",
    top_k=5,
    as_of_date="2023-12-31"
)
'''
            }
        }

        examples_file = indices_dir / "usage_examples.json"
        with open(examples_file, 'w', encoding='utf-8') as f:
            json.dump(examples, f, ensure_ascii=False, indent=2)

        print(f"✓ 使用示例已保存到: {examples_file}")

    except Exception as e:
        print(f"✗ 保存失败: {e}")

    # 完成总结
    print("\n" + "="*70)
    print("检索索引构建完成")
    print("="*70)

    print(f"\n生成的文件:")
    print(f"  1. {bm25_file}")
    print(f"  2. {vector_file}")
    print(f"  3. {config_file}")
    print(f"  4. {examples_file}")

    print(f"\n索引统计:")
    print(f"  - 文档数: {len(chunks_df)}")
    print(f"  - BM25词汇量: {len(bm25_index.idf_scores)}")
    print(f"  - 向量维度: {vector_index.embedding_dim}")

    print(f"\n结束时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    return True


if __name__ == '__main__':
    from industry_core.cli import legacy_stage_main
    raise SystemExit(legacy_stage_main('index'))
