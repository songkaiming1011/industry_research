"""
构建研究问答系统脚本
整合检索、图谱、财务和事实校验
"""
import sys
from pathlib import Path

# 设置输出编码

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from retrieval.bm25_index import BM25Index
from retrieval.vector_index import VectorIndex
from retrieval.reranker import Reranker
from retrieval.hybrid_retriever import HybridRetriever
from knowledge.graph_builder import KnowledgeGraphBuilder
from knowledge.graph_queries import GraphQueries
from industry_finance.metric_calculator import MetricCalculator
from industry_reporting.fact_checker import FactChecker
from industry_reporting.research_qa import ResearchQA
import pandas as pd
import json
from datetime import datetime


def build_research_qa():
    """
    构建研究问答系统主流程
    """
    print("="*70)
    print("研究问答系统构建工具")
    print("="*70)
    print(f"开始时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")

    data_dir = Path("data/industry")
    processed_dir = data_dir / "processed"
    indices_dir = processed_dir / "indices"

    # 步骤1: 加载所有组件
    print("【步骤1/4】加载系统组件...")
    try:
        # 加载检索索引
        bm25 = BM25Index()
        bm25.load_index(str(indices_dir / "bm25_index.pkl"))

        vector = VectorIndex()
        vector.load_index(str(indices_dir / "vector_index.pkl"))

        retriever = HybridRetriever(
            bm25_index=bm25,
            vector_index=vector,
            reranker=Reranker()
        )
        print(f"  ✓ 检索器已加载")

        # 加载图谱
        graph_builder = KnowledgeGraphBuilder(data_dir=str(data_dir))
        snapshot_files = list((data_dir / "snapshots").glob("knowledge_graph_*.pkl"))
        if snapshot_files:
            latest_snapshot = max(snapshot_files, key=lambda p: p.stat().st_mtime)
            graph = graph_builder.load_snapshot(str(latest_snapshot))
            graph_queries = GraphQueries(graph)
            print(f"  ✓ 图谱已加载")
        else:
            graph_queries = None
            print(f"  ⚠ 图谱快照未找到")

        # 加载财务计算器
        calculator = MetricCalculator(data_dir=str(data_dir))
        metrics_df = calculator.load_metrics()
        print(f"  ✓ 财务计算器已加载")

        # 加载文档片段
        chunks_df = pd.read_parquet(processed_dir / "document_chunks.parquet")
        print(f"  ✓ 文档片段已加载")

        # 初始化事实校验器
        fact_checker = FactChecker(chunks_df=chunks_df, metrics_df=metrics_df)
        print(f"  ✓ 事实校验器已初始化")

    except Exception as e:
        print(f"✗ 加载失败: {e}")
        import traceback
        traceback.print_exc()
        return False

    # 步骤2: 创建问答系统
    print("\n【步骤2/4】初始化问答系统...")
    try:
        qa_system = ResearchQA(
            hybrid_retriever=retriever,
            graph_queries=graph_queries,
            metric_calculator=calculator,
            fact_checker=fact_checker
        )
        print(f"  ✓ 问答系统已初始化")

    except Exception as e:
        print(f"✗ 初始化失败: {e}")
        return False

    # 步骤3: 测试问答
    print("\n【步骤3/4】测试问答功能...")

    test_questions = [
        {"question": "宁德时代的主要产品有哪些？", "type": "事实查询"},
        {"question": "比亚迪和宁德时代的毛利率对比", "type": "对比分析"},
        {"question": "宁德时代的主要客户是谁？", "type": "关系查询"},
        {"question": "动力电池行业面临哪些风险？", "type": "风险分析"}
    ]

    results = []

    for item in test_questions:
        question = item['question']
        qtype = item['type']

        try:
            answer = qa_system.answer_question(question, use_llm=False)

            print(f"\n  问题 ({qtype}): {question}")
            print(f"    识别类型: {answer.question_type}")
            print(f"    证据数: {len(answer.evidences)}")
            print(f"    验证状态: {answer.verification_status}")
            print(f"    回答: {answer.answer[:100]}...")

            results.append({
                'question': question,
                'expected_type': qtype,
                'detected_type': answer.question_type,
                'num_evidences': len(answer.evidences),
                'verification_status': answer.verification_status,
                'confidence': answer.confidence,
                'answer_preview': answer.answer[:200]
            })

        except Exception as e:
            print(f"  ✗ 问题失败: {e}")
            import traceback
            traceback.print_exc()

    print(f"\n  ✓ 完成 {len(results)}/{len(test_questions)} 个测试")

    # 步骤4: 保存结果
    print("\n【步骤4/4】保存测试结果...")
    try:
        output_data = {
            'generated_at': datetime.now().isoformat(),
            'test_questions': len(test_questions),
            'successful_answers': len(results),
            'results': results
        }

        output_file = processed_dir / "research_qa_test_results.json"
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(output_data, f, ensure_ascii=False, indent=2)

        print(f"  ✓ 结果已保存到: {output_file}")

    except Exception as e:
        print(f"  ✗ 保存失败: {e}")

    # 完成总结
    print("\n" + "="*70)
    print("研究问答系统构建完成")
    print("="*70)

    print(f"\n功能摘要:")
    print(f"  - 支持问题类型: 4种 (事实、对比、关系、风险)")
    print(f"  - 测试问题: {len(test_questions)}")
    print(f"  - 成功回答: {len(results)}")
    print(f"  - 平均证据数: {sum(r['num_evidences'] for r in results) / len(results):.1f}")

    print(f"\n结束时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    return True


if __name__ == '__main__':
    from industry_core.cli import legacy_stage_main
    raise SystemExit(legacy_stage_main('qa'))
