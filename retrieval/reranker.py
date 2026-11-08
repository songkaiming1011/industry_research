"""
重排序器
基于来源质量和时间的重排序
"""
from typing import List, Dict, Tuple
from datetime import datetime


class Reranker:
    """重排序器"""

    def __init__(
        self,
        quality_weight: float = 0.3,
        time_weight: float = 0.2,
        relevance_weight: float = 0.5
    ):
        """
        初始化重排序器

        Args:
            quality_weight: 来源质量权重
            time_weight: 时间权重
            relevance_weight: 相关性权重
        """
        self.quality_weight = quality_weight
        self.time_weight = time_weight
        self.relevance_weight = relevance_weight

    def rerank(
        self,
        results: List[Tuple[str, float, Dict]],
        current_date: str = None
    ) -> List[Tuple[str, float, Dict, Dict]]:
        """
        重排序

        Args:
            results: 检索结果 [(chunk_id, score, metadata), ...]
            current_date: 当前日期（用于时间衰减）

        Returns:
            重排序结果 [(chunk_id, final_score, metadata, score_details), ...]
        """
        if not results:
            return []

        reranked = []

        for chunk_id, relevance_score, metadata in results:
            components = metadata.get('_components', {})
            metadata = {k: v for k, v in metadata.items() if k != '_components'}
            # 来源质量分数
            quality_score = metadata.get('source_quality', 0.5)

            # 时间分数（越新越好）；参考日为研究截止日，未给出时所有结果取同一中性值
            time_score = self._calculate_time_score(
                metadata.get('publish_date'),
                current_date
            ) if current_date else 0.5

            # 综合分数；零相关不因来源质量或时间被抬高
            if relevance_score <= 0:
                final_score = 0.0
            else:
                final_score = (
                    self.relevance_weight * relevance_score +
                    self.quality_weight * quality_score +
                    self.time_weight * time_score
                )

            score_details = {
                **components,
                'relevance_score': relevance_score,
                'quality_score': quality_score,
                'time_score': time_score,
                'final_score': final_score
            }

            reranked.append((chunk_id, final_score, metadata, score_details))

        # 按最终分数排序
        reranked.sort(key=lambda x: x[1], reverse=True)

        return reranked

    def _calculate_time_score(
        self,
        publish_date: str,
        current_date: str,
        decay_days: int = 365
    ) -> float:
        """
        计算时间分数（时间衰减）

        Args:
            publish_date: 发布日期
            current_date: 当前日期
            decay_days: 衰减天数

        Returns:
            时间分数 (0-1)
        """
        if not publish_date:
            return 0.5  # 无日期时给中等分数

        try:
            pub_dt = datetime.strptime(publish_date, '%Y-%m-%d')
            cur_dt = datetime.strptime(current_date, '%Y-%m-%d')

            # 计算天数差
            days_diff = (cur_dt - pub_dt).days

            if days_diff < 0:
                # 截止日之后的资料应已被硬过滤；万一漏入不给时间加分
                return 0.0

            # 指数衰减
            import math
            score = math.exp(-days_diff / decay_days)

            return max(0.0, min(1.0, score))

        except:
            return 0.5


if __name__ == "__main__":
    print("重排序器模块已加载")
