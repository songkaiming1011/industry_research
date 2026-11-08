"""
BM25索引
基于关键词的稀疏检索
"""
from typing import List, Dict, Tuple
import math
from collections import Counter
import pickle
from pathlib import Path
import pandas as pd


class BM25Index:
    """BM25索引器"""

    def __init__(self, k1: float = 1.5, b: float = 0.75):
        """
        初始化BM25索引

        Args:
            k1: 词频饱和度参数
            b: 长度归一化参数
        """
        self.k1 = k1
        self.b = b

        # 索引数据
        self.documents = []  # 文档列表
        self.doc_lengths = []  # 文档长度
        self.avg_doc_length = 0  # 平均文档长度
        self.doc_freqs = {}  # 词的文档频率
        self.idf_scores = {}  # IDF分数
        self.num_docs = 0  # 文档总数

    def build_index(self, chunks_df: pd.DataFrame):
        """
        构建BM25索引

        Args:
            chunks_df: 文档片段DataFrame
        """
        print(f"开始构建BM25索引，共 {len(chunks_df)} 个文档...")

        self.documents = []
        self.doc_lengths = []

        for idx, row in chunks_df.iterrows():
            doc = {
                'chunk_id': row['chunk_id'],
                'text': row['text'],
                'tokens': self._tokenize(row['text']),
                'metadata': {
                    'document_id': row.get('document_id'),
                    'page': row.get('page'),
                    'title_path': row.get('title_path'),
                    'company_ids': row.get('company_ids'),
                    'source_type': row.get('source_type'),
                    'publish_date': row.get('publish_date'),
                    'as_of_date': row.get('as_of_date'),
                    'source_quality': row.get('source_quality', 0.5)
                }
            }
            self.documents.append(doc)
            self.doc_lengths.append(len(doc['tokens']))

        self.num_docs = len(self.documents)
        self.avg_doc_length = sum(self.doc_lengths) / self.num_docs if self.num_docs > 0 else 0

        # 计算文档频率和IDF
        self._calculate_idf()

        print(f"[OK] BM25索引构建完成")
        print(f"  - 文档数: {self.num_docs}")
        print(f"  - 平均长度: {self.avg_doc_length:.1f} tokens")
        print(f"  - 词汇量: {len(self.idf_scores)}")

    def _tokenize(self, text: str) -> List[str]:
        """
        分词

        Args:
            text: 文本

        Returns:
            词列表
        """
        # 简单分词：按字符和标点分割
        import re

        # 保留中文字符、英文字母、数字
        tokens = []

        # 中文按字分
        for char in text:
            if '一' <= char <= '鿿':  # 中文字符
                tokens.append(char)

        # 英文单词
        words = re.findall(r'[a-zA-Z]+', text.lower())
        tokens.extend(words)

        # 数字
        numbers = re.findall(r'\d+\.?\d*', text)
        tokens.extend(numbers)

        return tokens

    def _calculate_idf(self):
        """计算IDF分数"""
        self.doc_freqs = {}

        # 统计每个词出现在多少文档中
        for doc in self.documents:
            unique_tokens = set(doc['tokens'])
            for token in unique_tokens:
                self.doc_freqs[token] = self.doc_freqs.get(token, 0) + 1

        # 计算IDF
        self.idf_scores = {}
        for token, doc_freq in self.doc_freqs.items():
            # IDF = log((N - df + 0.5) / (df + 0.5) + 1)
            idf = math.log((self.num_docs - doc_freq + 0.5) / (doc_freq + 0.5) + 1)
            self.idf_scores[token] = idf

    def search(
        self,
        query: str,
        top_k: int = 10,
        filters: Dict = None
    ) -> List[Tuple[str, float, Dict]]:
        """
        BM25检索

        Args:
            query: 查询文本
            top_k: 返回top K结果
            filters: 过滤条件

        Returns:
            [(chunk_id, score, metadata), ...]
        """
        query_tokens = self._tokenize(query)

        # 计算每个文档的BM25分数
        scores = []

        for idx, doc in enumerate(self.documents):
            # 应用过滤
            if filters and not self._match_filters(doc['metadata'], filters):
                continue

            score = self._calculate_bm25_score(query_tokens, doc['tokens'], idx)

            if score > 0:
                scores.append((doc['chunk_id'], score, doc['metadata']))

        # 排序
        scores.sort(key=lambda x: x[1], reverse=True)

        return scores[:top_k]

    def _calculate_bm25_score(
        self,
        query_tokens: List[str],
        doc_tokens: List[str],
        doc_idx: int
    ) -> float:
        """
        计算BM25分数

        Args:
            query_tokens: 查询词列表
            doc_tokens: 文档词列表
            doc_idx: 文档索引

        Returns:
            BM25分数
        """
        score = 0.0
        doc_length = self.doc_lengths[doc_idx]

        # 统计文档中的词频
        doc_token_counts = Counter(doc_tokens)

        for token in query_tokens:
            if token not in doc_token_counts:
                continue

            # 词频
            tf = doc_token_counts[token]

            # IDF
            idf = self.idf_scores.get(token, 0)

            # 长度归一化
            norm = 1 - self.b + self.b * (doc_length / self.avg_doc_length)

            # BM25公式
            token_score = idf * (tf * (self.k1 + 1)) / (tf + self.k1 * norm)
            score += token_score

        return score

    def _match_filters(self, metadata: Dict, filters: Dict) -> bool:
        """
        检查是否匹配过滤条件

        Args:
            metadata: 文档元数据
            filters: 过滤条件

        Returns:
            是否匹配
        """
        # 公司按 ID 集合匹配；时间按披露日期（可用时间）过滤
        from retrieval.legacy_filters import match_filters
        return match_filters(metadata, filters)

    def save_index(self, filepath: str):
        """
        保存索引

        Args:
            filepath: 文件路径
        """
        index_data = {
            'k1': self.k1,
            'b': self.b,
            'documents': self.documents,
            'doc_lengths': self.doc_lengths,
            'avg_doc_length': self.avg_doc_length,
            'doc_freqs': self.doc_freqs,
            'idf_scores': self.idf_scores,
            'num_docs': self.num_docs
        }

        with open(filepath, 'wb') as f:
            pickle.dump(index_data, f)

        print(f"[OK] BM25索引已保存到: {filepath}")

    def load_index(self, filepath: str):
        """
        加载索引

        Args:
            filepath: 文件路径
        """
        with open(filepath, 'rb') as f:
            index_data = pickle.load(f)

        self.k1 = index_data['k1']
        self.b = index_data['b']
        self.documents = index_data['documents']
        self.doc_lengths = index_data['doc_lengths']
        self.avg_doc_length = index_data['avg_doc_length']
        self.doc_freqs = index_data['doc_freqs']
        self.idf_scores = index_data['idf_scores']
        self.num_docs = index_data['num_docs']

        print(f"[OK] BM25索引已加载: {filepath}")
        print(f"  - 文档数: {self.num_docs}")


if __name__ == "__main__":
    # 测试BM25索引
    import pandas as pd

    # 创建测试数据
    test_chunks = pd.DataFrame([
        {
            'chunk_id': 'test_001',
            'text': '宁德时代是全球领先的动力电池制造商',
            'document_id': 'doc_001',
            'page': 1,
            'company_ids': '["CATL"]',
            'source_type': '年报'
        },
        {
            'chunk_id': 'test_002',
            'text': '比亚迪生产磷酸铁锂电池和三元锂电池',
            'document_id': 'doc_002',
            'page': 2,
            'company_ids': '["BYD"]',
            'source_type': '年报'
        }
    ])

    # 构建索引
    bm25 = BM25Index()
    bm25.build_index(test_chunks)

    # 搜索
    results = bm25.search('宁德时代动力电池', top_k=5)

    print(f"\n搜索结果:")
    for chunk_id, score, metadata in results:
        print(f"  {chunk_id}: {score:.4f}")
