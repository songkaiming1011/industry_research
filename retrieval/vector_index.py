"""本地、确定性的 TF-IDF 字符 n-gram 向量索引。"""
from typing import Dict, List, Tuple
import pickle
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer


class VectorIndex:
    """基于本地 TF-IDF 字符 n-gram 的确定性向量索引。"""

    def __init__(self):
        self.documents: List[Dict] = []
        self.embeddings = None
        self.embedding_dim = 0
        self.vectorizer = None
        self.backend = "tfidf_char"

    def build_index(self, chunks_df: pd.DataFrame):
        print(f"开始构建向量索引，共 {len(chunks_df)} 个文档...")
        self.documents = []
        for _, row in chunks_df.iterrows():
            self.documents.append({
                'chunk_id': row['chunk_id'],
                'text': str(row.get('text', '') or ''),
                'metadata': {
                    'document_id': row.get('document_id'),
                    'page': row.get('page'),
                    'title_path': row.get('title_path'),
                    'company_ids': row.get('company_ids'),
                    'source_type': row.get('source_type'),
                    'publish_date': row.get('publish_date'),
                    'as_of_date': row.get('as_of_date'),
                    'source_quality': row.get('source_quality', 0.5),
                }
            })
        texts = [doc['text'] for doc in self.documents]
        if not texts or not any(texts):
            self.vectorizer = None
            self.embeddings = np.zeros((0, 0), dtype=np.float32)
            self.embedding_dim = 0
            print("[WARN] 文档为空，未构建向量索引")
            return
        self.vectorizer = TfidfVectorizer(
            analyzer='char', ngram_range=(2, 5), min_df=1,
            max_features=384, norm='l2'
        )
        self.embeddings = self.vectorizer.fit_transform(texts).toarray().astype(np.float32)
        self.embedding_dim = int(self.embeddings.shape[1])
        print("[OK] 向量索引构建完成")
        print(f"  - 文档数: {len(self.documents)}")
        print(f"  - 向量维度: {self.embedding_dim}")
        print(f"  - 向量后端: {self.backend}")

    def search(self, query: str, top_k: int = 10, filters: Dict = None) -> List[Tuple[str, float, Dict]]:
        if not query or not query.strip() or self.vectorizer is None:
            return []
        query_embedding = self.vectorizer.transform([query]).toarray()[0].astype(np.float32)
        if not np.any(query_embedding):
            return []
        scores = []
        for idx, doc in enumerate(self.documents):
            if filters and not self._match_filters(doc['metadata'], filters):
                continue
            score = float(np.dot(query_embedding, self.embeddings[idx]))
            if score > 0:
                scores.append((doc['chunk_id'], score, doc['metadata']))
        scores.sort(key=lambda item: item[1], reverse=True)
        return scores[:top_k]

    def _match_filters(self, metadata: Dict, filters: Dict) -> bool:
        from retrieval.legacy_filters import match_filters
        return match_filters(metadata, filters)

    def save_index(self, filepath: str):
        index_data = {
            'documents': self.documents,
            'embeddings': self.embeddings,
            'embedding_dim': self.embedding_dim,
            'vectorizer': self.vectorizer,
            'backend': self.backend,
        }
        with open(filepath, 'wb') as f:
            pickle.dump(index_data, f)
        print(f"[OK] 向量索引已保存到: {filepath}")

    def load_index(self, filepath: str):
        with open(filepath, 'rb') as f:
            index_data = pickle.load(f)
        self.documents = index_data['documents']
        self.embeddings = index_data['embeddings']
        self.embedding_dim = index_data['embedding_dim']
        self.vectorizer = index_data.get('vectorizer')
        self.backend = index_data.get('backend', 'legacy_hash')
        if self.vectorizer is None:
            raise ValueError(
                "检测到旧版不可复现向量索引，请重新运行 "
                "python scripts/build_industry_retrieval_index.py"
            )
        print(f"[OK] 向量索引已加载: {filepath}")
        print(f"  - 文档数: {len(self.documents)}")
        print(f"  - 向量后端: {self.backend}")


if __name__ == "__main__":
    print("向量索引模块已加载")
