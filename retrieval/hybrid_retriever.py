"""
混合检索器
结合BM25和向量检索
"""
from typing import List, Dict, Optional
from retrieval.bm25_index import BM25Index
from retrieval.vector_index import VectorIndex
from retrieval.reranker import Reranker
import json
from datetime import datetime
from pathlib import Path


class HybridRetriever:
    """混合检索器"""

    def __init__(
        self,
        bm25_index: BM25Index,
        vector_index: VectorIndex,
        reranker: Reranker = None,
        bm25_weight: float = 0.5,
        vector_weight: float = 0.5,
        log_dir: str = "data/industry/logs"
    ):
        """
        初始化混合检索器

        Args:
            bm25_index: BM25索引
            vector_index: 向量索引
            reranker: 重排序器
            bm25_weight: BM25权重
            vector_weight: 向量权重
            log_dir: 日志目录
        """
        self.bm25_index = bm25_index
        self.vector_index = vector_index
        self.reranker = reranker or Reranker()
        self.bm25_weight = bm25_weight
        self.vector_weight = vector_weight

        # 日志
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)

    def search(
        self,
        query: str,
        top_k: int = 5,
        company_ids: Optional[List[str]] = None,
        source_types: Optional[List[str]] = None,
        as_of_date: Optional[str] = None,
        min_score: float = 0.0
    ) -> List[Dict]:
        """
        混合检索

        Args:
            query: 查询文本
            top_k: 返回top K结果
            company_ids: 公司ID过滤
            source_types: 来源类型过滤
            as_of_date: 截止日期过滤
            min_score: 最小分数阈值

        Returns:
            证据列表
        """
        if not query or not query.strip():
            self._log_search(query or '', {}, [])
            return []

        # 构建过滤器
        filters = {}
        if company_ids:
            filters['company_ids'] = company_ids
        if source_types:
            filters['source_types'] = source_types
        if as_of_date:
            filters['as_of_date'] = as_of_date

        # BM25检索
        bm25_results = self.bm25_index.search(query, top_k=top_k * 2, filters=filters)

        # 向量检索
        vector_results = self.vector_index.search(query, top_k=top_k * 2, filters=filters)

        # 合并结果
        merged_results = self._merge_results(bm25_results, vector_results)

        # 重排序
        reranked_results = self.reranker.rerank(
            merged_results,
            current_date=as_of_date
        )

        # 过滤低分结果
        filtered_results = [
            (chunk_id, score, metadata, score_details)
            for chunk_id, score, metadata, score_details in reranked_results
            if score >= min_score
        ]

        # 取Top K
        top_results = filtered_results[:top_k]

        # 转换为证据格式
        evidences = []
        for chunk_id, score, metadata, score_details in top_results:
            evidence = self._create_evidence(
                chunk_id, score, metadata, score_details, query
            )
            evidences.append(evidence)

        # 记录日志
        self._log_search(query, filters, evidences)

        return evidences

    def _merge_results(
        self,
        bm25_results: List,
        vector_results: List
    ) -> List:
        """
        合并BM25和向量检索结果

        Args:
            bm25_results: BM25结果
            vector_results: 向量结果

        Returns:
            合并后的结果
        """
        raw_bm25 = {chunk_id: score for chunk_id, score, _ in bm25_results}
        raw_vector = {chunk_id: score for chunk_id, score, _ in vector_results}
        # 归一化分数
        bm25_normalized = self._normalize_scores(bm25_results)
        vector_normalized = self._normalize_scores(vector_results)

        # 合并
        merged = {}

        for chunk_id, score, metadata in bm25_normalized:
            merged[chunk_id] = {
                'bm25_score': score,
                'vector_score': 0.0,
                'metadata': metadata
            }

        for chunk_id, score, metadata in vector_normalized:
            if chunk_id in merged:
                merged[chunk_id]['vector_score'] = score
            else:
                merged[chunk_id] = {
                    'bm25_score': 0.0,
                    'vector_score': score,
                    'metadata': metadata
                }

        # 计算综合分数；组件原分随结果传给重排器，不在合并时丢失
        results = []
        for chunk_id, data in merged.items():
            combined_score = (
                self.bm25_weight * data['bm25_score'] +
                self.vector_weight * data['vector_score']
            )
            components = {
                'bm25_raw': raw_bm25.get(chunk_id, 0.0), 'bm25_score': data['bm25_score'],
                'vector_raw': raw_vector.get(chunk_id, 0.0), 'vector_score': data['vector_score'],
            }
            results.append((chunk_id, combined_score, {**data['metadata'], '_components': components}))

        return results

    def _normalize_scores(self, results: List) -> List:
        """按最大值归一化到 (0, 1]；正分不会被压成 0，全等或单结果为 1。"""
        if not results:
            return []
        max_score = max(score for _, score, _ in results)
        if max_score <= 0:
            return [(chunk_id, 0.0, metadata) for chunk_id, _, metadata in results]
        return [(chunk_id, score / max_score, metadata) for chunk_id, score, metadata in results]

    def _create_evidence(
        self,
        chunk_id: str,
        score: float,
        metadata: Dict,
        score_details: Dict,
        query: str
    ) -> Dict:
        """
        创建证据字典

        Args:
            chunk_id: 片段ID
            score: 综合分数
            metadata: 元数据
            score_details: 分数详情
            query: 查询文本

        Returns:
            证据字典
        """
        # 获取文本
        text = ""
        for doc in self.bm25_index.documents:
            if doc['chunk_id'] == chunk_id:
                text = doc['text']
                break

        evidence = {
            'chunk_id': chunk_id,
            'text': text,
            'source': {
                'document_id': metadata.get('document_id'),
                'page': metadata.get('page'),
                'title_path': metadata.get('title_path'),
                'source_type': metadata.get('source_type'),
                'publish_date': metadata.get('publish_date'),
                'as_of_date': metadata.get('as_of_date')
            },
            'score': score,
            'score_details': {
                'bm25_raw': score_details.get('bm25_raw', 0.0),
                'bm25_score': score_details.get('bm25_score', 0.0),
                'vector_raw': score_details.get('vector_raw', 0.0),
                'vector_score': score_details.get('vector_score', 0.0),
                'quality_score': score_details.get('quality_score', 0.0),
                'time_score': score_details.get('time_score', 0.0),
                'relevance_score': score_details.get('relevance_score', 0.0),
                'final_score': score
            },
            'match_reason': self._generate_match_reason(score_details)
        }

        return evidence

    def _generate_match_reason(self, score_details: Dict) -> str:
        """
        生成匹配原因

        Args:
            score_details: 分数详情

        Returns:
            匹配原因文本
        """
        reasons = []

        if score_details.get('relevance_score', 0) > 0.7:
            reasons.append("高相关性")

        if score_details.get('quality_score', 0) > 0.8:
            reasons.append("高质量来源")

        if score_details.get('time_score', 0) > 0.8:
            reasons.append("最新发布")

        if not reasons:
            reasons.append("匹配查询")

        return "、".join(reasons)

    def _log_search(
        self,
        query: str,
        filters: Dict,
        evidences: List[Dict]
    ):
        """
        记录检索日志

        Args:
            query: 查询
            filters: 过滤条件
            evidences: 证据列表
            score_details: 分数详情
        """
        log_entry = {
            'timestamp': datetime.now().isoformat(),
            'query': query,
            'filters': filters,
            'num_results': len(evidences),
            'results': [
                {
                    'chunk_id': ev['chunk_id'],
                    'score': ev['score'],
                    'source': ev['source']['document_id']
                }
                for ev in evidences
            ]
        }

        # 追加到日志文件
        log_file = self.log_dir / f"retrieval_log_{datetime.now().strftime('%Y%m%d')}.jsonl"
        with open(log_file, 'a', encoding='utf-8') as f:
            f.write(json.dumps(log_entry, ensure_ascii=False) + '\n')


if __name__ == "__main__":
    print("混合检索器模块已加载")
