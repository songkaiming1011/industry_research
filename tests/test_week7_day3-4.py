"""
Week 7 Day 3-4: RAG系统测试
"""
import sys
sys.path.insert(0, '.')

import os
import pytest


def run_rag_system():
    """测试RAG系统"""
    print("="*70)
    print("Week 7 Day 3-4: RAG System Implementation Test")
    print("="*70)

    # 检查文本数据
    if not os.path.exists('data/text/financial_reports.csv'):
        print("\n[Warning] Text data not found")
        print("Generating mock data...")

        import importlib.util
        from pathlib import Path
        path = Path(__file__).with_name('test_week7_day1-2.py')
        spec = importlib.util.spec_from_file_location('legacy_text_fixture', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        generate_mock_data = module.generate_mock_data
        generate_mock_data()

    # 导入RAG系统
    from nlp.rag_system import RAGSystem

    # 初始化
    rag = RAGSystem()

    # 步骤1：加载模型
    print("\nStep 1: Load embedding model")
    print("-"*70)

    if not rag.initialize_model():
        print("\n[Error] Model loading failed")
        print("\nPlease install required packages:")
        print("  pip install sentence-transformers")
        print("  pip install faiss-cpu")
        print("\nNote: First time will download ~400MB model")
        return False

    # 步骤2：加载文本数据
    print("\nStep 2: Load text data")
    print("-"*70)

    df_texts = rag.load_text_data('data/text')
    if len(df_texts) == 0:
        print("[Error] No text data found")
        return False

    # 步骤3：构建向量索引
    print("\nStep 3: Build vector index")
    print("-"*70)

    success = rag.build_vector_index(df_texts)
    if not success:
        print("[Error] Index building failed")
        return False

    # 步骤4：测试检索
    print("\nStep 4: Test retrieval")
    print("-"*70)

    test_queries = [
        "业绩增长",
        "净利润",
        "股东增持",
    ]

    for query in test_queries:
        print(f"\nQuery: {query}")
        results, scores = rag.retrieve(query, top_k=3)

        if len(results) > 0:
            print(f"  Found {len(results)} results")
            for i, (result, score) in enumerate(zip(results, scores)):
                print(f"  [{i+1}] {result['stock_code']} | Similarity: {score:.3f}")

    print("\n" + "="*70)
    print("RAG System Test Complete!")
    print("="*70)

    return True


@pytest.mark.online
def test_rag_system():
    # This legacy test downloads its semantic model; it is explicitly online.
    assert run_rag_system(), 'Semantic model setup/index/retrieval failed'


def main():
    """主函数"""
    success = run_rag_system()

    print("\n" + "="*70)
    print("Week 7 Day 3-4 Summary")
    print("="*70)

    if success:
        print("\nCompleted tasks:")
        print("  [OK] RAG system implementation")
        print("      - Text embedding (sentence-transformers)")
        print("      - Vector database (Faiss)")
        print("      - Similarity retrieval")

        print("\n  [OK] System testing")
        print("      - Model loading")
        print("      - Index building")
        print("      - Query retrieval")

        print("\nGenerated files:")
        print("  - nlp/rag_system.py")
        print("  - data/text/faiss_index.bin")
        print("  - data/text/faiss_index_texts.pkl")

        print("\nNext steps:")
        print("  Week 7 Day 5: LLM factor extraction")
        print("  - Register Qwen API")
        print("  - Sentiment analysis")
        print("  - Event extraction")

    else:
        print("\n[Warning] Some tests failed")
        print("\nPlease install required packages:")
        print("  pip install sentence-transformers faiss-cpu")
        print("\nThen run again: python tests/test_week7_day3-4.py")


if __name__ == '__main__':
    main()
