"""
RAG索引构建脚本
使用本地Embedding模型 + Faiss索引
"""
import sys
from pathlib import Path

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

import pandas as pd
import numpy as np
import json
from datetime import datetime
import faiss

from config_llm import *


class RAGIndexBuilder:
    """RAG索引构建器（本地Embedding + Faiss）"""

    def __init__(self, embedding_model=EMBEDDING_MODEL, dimension=EMBEDDING_DIMENSION):
        """
        初始化

        Parameters:
        -----------
        embedding_model : str
            Embedding模型名称
        dimension : int
            向量维度
        """
        from sentence_transformers import SentenceTransformer

        print("\n" + "="*70)
        print("RAG索引构建器初始化")
        print("="*70)

        self.dimension = dimension

        # 加载本地Embedding模型
        print(f"\n加载Embedding模型: {embedding_model}")
        print("  (首次运行会自动下载，约400MB，请耐心等待...)")

        self.embedding_model = SentenceTransformer(embedding_model)

        print(f"  [OK] 模型加载完成")
        print(f"  维度: {self.dimension}")
        print(f"  设备: {EMBEDDING_DEVICE}")

        # 初始化Faiss索引（使用余弦相似度）
        self.index = faiss.IndexFlatIP(self.dimension)  # 内积索引（余弦相似度）

        # 元数据存储
        self.metadata = []

    def embed_texts(self, texts, batch_size=EMBEDDING_BATCH_SIZE, show_progress=True):
        """
        向量化文本（本地计算，不调用API）

        Parameters:
        -----------
        texts : list of str
            文本列表
        batch_size : int
            批次大小
        show_progress : bool
            是否显示进度

        Returns:
        --------
        np.ndarray
            向量矩阵 (n_texts, dimension)
        """
        print(f"\n向量化文本: {len(texts)} 条")

        embeddings = self.embedding_model.encode(
            texts,
            batch_size=batch_size,
            normalize_embeddings=True,  # L2归一化（余弦相似度）
            show_progress_bar=show_progress,
            device=EMBEDDING_DEVICE
        )

        print(f"  [OK] 向量化完成，shape: {embeddings.shape}")

        return embeddings

    def build_index(self, text_data, text_column='content', metadata_columns=None):
        """
        构建RAG索引

        Parameters:
        -----------
        text_data : pd.DataFrame
            文本数据
        text_column : str
            文本内容列名
        metadata_columns : list, optional
            元数据列名

        Returns:
        --------
        tuple
            (索引, 元数据)
        """
        print("\n" + "="*70)
        print("构建RAG索引")
        print("="*70)

        if len(text_data) == 0:
            print("  [Error] 文本数据为空")
            return None, None

        # 默认元数据列
        if metadata_columns is None:
            metadata_columns = ['document_id', 'stock_code', 'stock_name', 'title',
                              'doc_type', 'source', 'date', 'event_type']

        print(f"  文本数量: {len(text_data)}")
        print(f"  文本列: {text_column}")
        print(f"  元数据列: {metadata_columns}")

        # 提取文本
        texts = text_data[text_column].tolist()

        # 向量化
        embeddings = self.embed_texts(texts)

        # 添加到Faiss索引
        print(f"\n添加到Faiss索引...")
        self.index.add(embeddings)

        print(f"  [OK] 索引大小: {self.index.ntotal} 条")

        # 保存元数据
        for idx, row in text_data.iterrows():
            meta = {col: str(row[col]) for col in metadata_columns if col in row}
            meta['text'] = str(row[text_column])[:500]  # 保存前500字符
            meta['vector_id'] = len(self.metadata)  # 向量ID
            self.metadata.append(meta)

        print(f"  元数据数量: {len(self.metadata)}")

        return self.index, self.metadata

    def save_index(self, index_path=FAISS_INDEX_PATH, metadata_path=FAISS_METADATA_PATH):
        """
        保存索引和元数据

        Parameters:
        -----------
        index_path : str
            索引保存路径
        metadata_path : str
            元数据保存路径
        """
        print("\n保存索引...")

        # 确保目录存在
        Path(index_path).parent.mkdir(parents=True, exist_ok=True)
        Path(metadata_path).parent.mkdir(parents=True, exist_ok=True)

        # 保存Faiss索引
        faiss.write_index(self.index, index_path)
        print(f"  Faiss索引保存至: {index_path}")

        # 保存元数据
        with open(metadata_path, 'w', encoding='utf-8') as f:
            json.dump(self.metadata, f, ensure_ascii=False, indent=2)
        print(f"  元数据保存至: {metadata_path}")

        # 保存索引信息
        info = {
            'created_at': datetime.now().isoformat(),
            'embedding_model': EMBEDDING_MODEL,
            'dimension': self.dimension,
            'index_type': FAISS_INDEX_TYPE,
            'total_documents': self.index.ntotal,
            'metadata_count': len(self.metadata)
        }

        info_path = Path(index_path).parent / 'index_info.json'
        with open(info_path, 'w', encoding='utf-8') as f:
            json.dump(info, f, ensure_ascii=False, indent=2)
        print(f"  索引信息保存至: {info_path}")

    def test_search(self, query, top_k=5):
        """
        测试检索

        Parameters:
        -----------
        query : str
            查询文本
        top_k : int
            返回数量

        Returns:
        --------
        list
            检索结果
        """
        print("\n" + "="*70)
        print("测试检索")
        print("="*70)
        print(f"  查询: {query}")

        # 向量化查询
        query_embedding = self.embed_texts([query], show_progress=False)

        # 检索
        distances, indices = self.index.search(query_embedding, top_k)

        # 整理结果
        results = []
        print(f"\n检索结果 (Top {top_k}):")
        for i, (dist, idx) in enumerate(zip(distances[0], indices[0])):
            if idx < len(self.metadata):
                meta = self.metadata[idx]
                results.append({
                    'rank': i + 1,
                    'similarity': float(dist),
                    'metadata': meta
                })

                print(f"\n  [{i+1}] 相似度: {dist:.4f}")
                print(f"      股票: {meta.get('stock_name', 'N/A')} ({meta.get('stock_code', 'N/A')})")
                print(f"      标题: {meta.get('title', 'N/A')}")
                print(f"      日期: {meta.get('date', 'N/A')}")
                print(f"      文本: {meta.get('text', 'N/A')[:100]}...")

        return results


def main():
    """主函数"""
    print("="*70)
    print("RAG索引构建脚本")
    print("="*70)

    start_time = datetime.now()

    # 1. 加载文本数据
    text_data_path = DATA_DIR / 'text' / 'documents.csv'

    if not text_data_path.exists():
        print(f"\n[Error] 文本数据不存在: {text_data_path}")
        print("请先运行: python scripts/generate_complete_data.py")
        return

    print(f"\n加载文本数据: {text_data_path}")
    text_data = pd.read_csv(text_data_path, encoding='utf-8-sig')
    print(f"  [OK] 加载完成: {len(text_data)} 条")

    # 2. 构建索引
    builder = RAGIndexBuilder()
    index, metadata = builder.build_index(text_data)

    if index is None:
        print("\n[Error] 索引构建失败")
        return

    # 3. 保存索引
    builder.save_index()

    # 4. 测试检索
    test_queries = [
        "贵州茅台业绩增长",
        "合作签约",
        "市场扩张"
    ]

    for query in test_queries:
        builder.test_search(query, top_k=3)

    # 完成
    elapsed = (datetime.now() - start_time).total_seconds()

    print("\n" + "="*70)
    print("RAG索引构建完成！")
    print("="*70)
    print(f"  耗时: {elapsed:.1f}秒")
    print(f"  索引大小: {builder.index.ntotal} 条")
    print(f"  元数据: {len(builder.metadata)} 条")
    print(f"  成本: ¥0 (本地Embedding，不调用API)")

    print("\n下一步:")
    print("  1. 在策略中使用RAG检索")
    print("  2. 结合LLM生成策略解释")
    print("  3. Dashboard中展示检索结果")


if __name__ == '__main__':
    main()
