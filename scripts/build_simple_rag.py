"""
简化版RAG索引构建（跳过Embedding，直接使用TF-IDF）
用于答辩演示，不依赖外部模型下载
"""
import sys
from pathlib import Path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

import pandas as pd
import numpy as np
import json
from datetime import datetime
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
import pickle

from config_llm import *


class SimplifiedRAGIndex:
    """简化版RAG索引（使用TF-IDF，不需要下载模型）"""

    def __init__(self):
        print("\n" + "="*70)
        print("简化版RAG索引构建器")
        print("="*70)
        print("  使用TF-IDF向量化（无需下载模型）")

        # TF-IDF向量化器
        self.vectorizer = TfidfVectorizer(
            max_features=500,
            ngram_range=(1, 2),
            min_df=1
        )

        self.document_vectors = None
        self.metadata = []

    def build_index(self, text_data, text_column='content', metadata_columns=None):
        """构建索引"""
        print("\n构建索引...")

        if metadata_columns is None:
            metadata_columns = ['document_id', 'stock_code', 'stock_name', 'title',
                              'doc_type', 'source', 'date', 'event_type']

        # 提取文本
        texts = text_data[text_column].tolist()
        print(f"  文本数量: {len(texts)}")

        # TF-IDF向量化
        print("  向量化中...")
        self.document_vectors = self.vectorizer.fit_transform(texts)
        print(f"  [OK] 向量维度: {self.document_vectors.shape}")

        # 保存元数据
        for idx, row in text_data.iterrows():
            meta = {col: str(row[col]) for col in metadata_columns if col in row}
            meta['text'] = str(row[text_column])[:500]
            meta['vector_id'] = len(self.metadata)
            self.metadata.append(meta)

        print(f"  元数据: {len(self.metadata)} 条")

        return self.document_vectors, self.metadata

    def search(self, query, top_k=5):
        """检索"""
        # 向量化查询
        query_vector = self.vectorizer.transform([query])

        # 计算相似度
        similarities = cosine_similarity(query_vector, self.document_vectors)[0]

        # 排序
        top_indices = similarities.argsort()[-top_k:][::-1]

        results = []
        for idx in top_indices:
            results.append({
                'similarity': float(similarities[idx]),
                'metadata': self.metadata[idx]
            })

        return results

    def save(self, base_path='data/text/simple_rag'):
        """保存索引"""
        Path(base_path).mkdir(parents=True, exist_ok=True)

        # 保存TF-IDF向量化器
        with open(f'{base_path}/vectorizer.pkl', 'wb') as f:
            pickle.dump(self.vectorizer, f)

        # 保存文档向量
        with open(f'{base_path}/document_vectors.pkl', 'wb') as f:
            pickle.dump(self.document_vectors, f)

        # 保存元数据
        with open(f'{base_path}/metadata.json', 'w', encoding='utf-8') as f:
            json.dump(self.metadata, f, ensure_ascii=False, indent=2)

        print(f"\n[OK] 索引已保存: {base_path}")

    def load(self, base_path='data/text/simple_rag'):
        """加载索引"""
        with open(f'{base_path}/vectorizer.pkl', 'rb') as f:
            self.vectorizer = pickle.load(f)

        with open(f'{base_path}/document_vectors.pkl', 'rb') as f:
            self.document_vectors = pickle.load(f)

        with open(f'{base_path}/metadata.json', 'r', encoding='utf-8') as f:
            self.metadata = json.load(f)

        print(f"[OK] 索引已加载: {len(self.metadata)} 条")


def main():
    """主函数"""
    print("="*70)
    print("简化版RAG索引构建")
    print("="*70)

    start_time = datetime.now()

    # 加载数据
    text_data_path = 'data/text/documents.csv'
    if not Path(text_data_path).exists():
        print(f"[Error] 文本数据不存在: {text_data_path}")
        return

    text_data = pd.read_csv(text_data_path, encoding='utf-8-sig')
    print(f"\n加载数据: {len(text_data)} 条")

    # 构建索引
    rag = SimplifiedRAGIndex()
    rag.build_index(text_data)

    # 保存
    rag.save()

    # 测试检索
    print("\n" + "="*70)
    print("测试检索")
    print("="*70)

    test_queries = [
        "贵州茅台业绩增长",
        "合作签约",
        "市场扩张"
    ]

    for query in test_queries:
        print(f"\n查询: {query}")
        results = rag.search(query, top_k=3)

        for i, result in enumerate(results):
            meta = result['metadata']
            print(f"\n  [{i+1}] 相似度: {result['similarity']:.4f}")
            print(f"      {meta.get('stock_name')} - {meta.get('title')}")
            print(f"      {meta.get('text', '')[:80]}...")

    elapsed = (datetime.now() - start_time).total_seconds()

    print("\n" + "="*70)
    print("完成！")
    print("="*70)
    print(f"  耗时: {elapsed:.1f}秒")
    print(f"  索引大小: {len(rag.metadata)} 条")
    print(f"  成本: ¥0（本地TF-IDF）")
    print("\n注意: 这是简化版，用于演示")
    print("      生产环境建议使用sentence-transformers")


if __name__ == '__main__':
    main()
