"""
证据卡片构建器
生成格式化的证据卡片
"""
from typing import List, Dict


class CitationBuilder:
    """证据引用构建器"""

    def __init__(self):
        """初始化构建器"""
        pass

    def build_citation_card(self, evidence: Dict) -> Dict:
        """
        构建证据卡片

        Args:
            evidence: 证据字典

        Returns:
            格式化的证据卡片
        """
        card = {
            'content': evidence['text'],
            'citation': self._format_citation(evidence['source']),
            'metadata': {
                'chunk_id': evidence['chunk_id'],
                'document_id': evidence['source']['document_id'],
                'page': evidence['source']['page'],
                'source_type': evidence['source']['source_type'],
                'publish_date': evidence['source']['publish_date']
            },
            'quality': {
                'relevance_score': evidence['score'],
                'match_reason': evidence['match_reason']
            }
        }

        return card

    def _format_citation(self, source: Dict) -> str:
        """
        格式化引用

        Args:
            source: 来源信息

        Returns:
            引用文本
        """
        parts = []

        # 文档ID
        if source.get('document_id'):
            parts.append(source['document_id'])

        # 页码
        if source.get('page'):
            parts.append(f"第{source['page']}页")

        # 发布日期
        if source.get('publish_date'):
            parts.append(source['publish_date'])

        return " | ".join(parts)

    def build_evidence_list(self, evidences: List[Dict]) -> List[Dict]:
        """
        构建证据列表

        Args:
            evidences: 证据列表

        Returns:
            证据卡片列表
        """
        cards = []
        for evidence in evidences:
            card = self.build_citation_card(evidence)
            cards.append(card)

        return cards

    def format_as_markdown(self, evidence_card: Dict) -> str:
        """
        格式化为Markdown

        Args:
            evidence_card: 证据卡片

        Returns:
            Markdown文本
        """
        lines = []

        # 内容
        lines.append(f"**证据内容**:")
        lines.append(f"> {evidence_card['content']}")
        lines.append("")

        # 引用
        lines.append(f"**来源**: {evidence_card['citation']}")

        # 质量信息
        lines.append(f"**相关性**: {evidence_card['quality']['relevance_score']:.2f}")
        lines.append(f"**匹配原因**: {evidence_card['quality']['match_reason']}")

        return "\n".join(lines)


if __name__ == "__main__":
    print("证据构建器模块已加载")
