"""
事实校验器
校验回答中的引用、数字和报告期
"""
from typing import Dict, List, Optional, Tuple
import re
from pathlib import Path
import pandas as pd
from industry_reporting.report_schema import FactCheckResult


class FactChecker:
    """事实校验器"""

    def __init__(
        self,
        chunks_df: pd.DataFrame = None,
        metrics_df: pd.DataFrame = None
    ):
        """
        初始化校验器

        Args:
            chunks_df: 文档片段DataFrame
            metrics_df: 财务指标DataFrame
        """
        self.chunks_df = chunks_df
        self.metrics_df = metrics_df

    def check_answer(
        self,
        answer: str,
        evidences: List[Dict],
        data_sources: List[Dict] = None
    ) -> Tuple[List[FactCheckResult], List[str]]:
        """
        校验回答

        Args:
            answer: 回答文本
            evidences: 证据列表
            data_sources: 数据来源列表

        Returns:
            (校验结果列表, 待核查问题列表)
        """
        check_results = []
        pending_reviews = []

        # 1. 校验引用ID
        citation_issues = self._check_citations(answer, evidences)
        if citation_issues:
            check_results.append(FactCheckResult(
                statement='引用ID',
                status='unverified',
                evidence_ids=[],
                issues=citation_issues
            ))
            pending_reviews.extend(citation_issues)

        # 2. 校验数字和报告期
        number_issues = self._check_numbers(answer, data_sources)
        if number_issues:
            check_results.append(FactCheckResult(
                statement='数字和报告期',
                status='unverified',
                evidence_ids=[],
                issues=number_issues
            ))
            pending_reviews.extend(number_issues)

        # 3. 校验事实陈述与证据一致性
        fact_issues = self._check_facts_consistency(answer, evidences)
        if fact_issues:
            check_results.append(FactCheckResult(
                statement='事实一致性',
                status='conflict',
                evidence_ids=[e.get('chunk_id', '') for e in evidences],
                issues=fact_issues
            ))
            pending_reviews.extend(fact_issues)

        # 没有发现问题也只表示机器检查未发现冲突；没有引用或数字时不声称已核实
        if not check_results:
            has_checks = bool(re.findall(r'\[(\d+)\]', answer)) or bool(data_sources)
            check_results.append(FactCheckResult(
                statement='全部',
                status='verified' if has_checks else 'unverified',
                evidence_ids=[e.get('chunk_id', '') for e in evidences],
                confidence=1.0
            ))

        return check_results, pending_reviews

    def _check_citations(
        self,
        answer: str,
        evidences: List[Dict]
    ) -> List[str]:
        """
        校验引用ID

        Args:
            answer: 回答文本
            evidences: 证据列表

        Returns:
            问题列表
        """
        issues = []

        # 提取回答中的引用标记 [1], [2] 等
        citation_pattern = r'\[(\d+)\]'
        citations = re.findall(citation_pattern, answer)

        if not citations:
            return issues

        # 检查引用编号是否超出证据数量
        max_citation = max(int(c) for c in citations)
        if max_citation > len(evidences):
            issues.append(f"引用[{max_citation}]超出证据数量({len(evidences)})")

        # 被引用的证据必须在片段表中存在，且文本与片段表一致（不信任调用方传入的文本）
        for i, evidence in enumerate(evidences, 1):
            if str(i) not in citations:
                continue
            chunk_id = evidence.get('chunk_id')
            if not chunk_id:
                issues.append(f"引用[{i}]的证据缺少chunk_id")
            elif not self.verify_citation_exists(chunk_id):
                issues.append(f"引用[{i}]的chunk_id {chunk_id} 不在片段表中")
            else:
                canonical = self.chunks_df.loc[self.chunks_df['chunk_id'] == chunk_id, 'text'].iloc[0]
                quoted = ' '.join(str(evidence.get('text', '')).split())
                if quoted and quoted not in ' '.join(str(canonical).split()):
                    issues.append(f"引用[{i}]的文本与片段表不一致")

        return issues

    def _check_numbers(
        self,
        answer: str,
        data_sources: List[Dict]
    ) -> List[str]:
        """
        校验数字和报告期

        Args:
            answer: 回答文本
            data_sources: 数据来源

        Returns:
            问题列表
        """
        issues = []

        # 提取回答中的数字（包括小数和百分比）
        number_pattern = r'(\d+\.?\d*)\s*(亿元|万元|元|%|百分比)?'
        numbers = re.findall(number_pattern, answer)

        if not numbers:
            return issues

        # 提取报告期 YYYY-MM-DD
        date_pattern = r'(\d{4}[-年]\d{1,2}[-月]\d{1,2}日?|\d{4}[-年]\d{1,2}月?|\d{4}年?)'
        dates = re.findall(date_pattern, answer)

        # 检查是否有数字但没有报告期
        if numbers and not dates and not data_sources:
            issues.append("包含数字但未标注报告期")

        # 数据来源中的数值回查指标表；调用方传入的 value 不能自证
        for ds in data_sources or []:
            if 'value' not in ds or 'metric_name' not in ds:
                continue
            if self.metrics_df is None:
                issues.append(f"{ds['metric_name']}无法校验：指标表未加载")
                continue
            ok, message = self.verify_metric_value(ds.get('company_id'), ds['metric_name'], float(ds['value']), str(ds.get('period')))
            if not ok:
                issues.append(message)

        return issues

    def _check_facts_consistency(
        self,
        answer: str,
        evidences: List[Dict]
    ) -> List[str]:
        """
        检查事实陈述与证据的一致性

        Args:
            answer: 回答文本
            evidences: 证据列表

        Returns:
            问题列表
        """
        issues = []

        if not evidences:
            issues.append("回答缺少证据支持")
            return issues

        # 提取回答中的关键实体和数字
        answer_entities = self._extract_key_terms(answer)

        # 检查证据中是否包含这些关键实体
        evidence_texts = ' '.join([e.get('text', '') for e in evidences])
        evidence_entities = self._extract_key_terms(evidence_texts)

        # 找出回答中但证据中没有的关键实体
        unsupported_entities = answer_entities - evidence_entities

        if unsupported_entities and len(unsupported_entities) > len(answer_entities) * 0.3:
            issues.append(f"回答中部分关键信息未在证据中找到")

        return issues

    def _extract_key_terms(self, text: str) -> set:
        """
        提取关键词（公司名、产品名、数字等）

        Args:
            text: 文本

        Returns:
            关键词集合
        """
        terms = set()

        # 提取公司名（简单规则）
        company_pattern = r'(宁德时代|比亚迪|中创新航|亿纬锂能|国轩高科|CATL|BYD)'
        companies = re.findall(company_pattern, text)
        terms.update(companies)

        # 提取产品名
        product_pattern = r'(磷酸铁锂|三元锂|钠离子|固态电池|刀片电池|动力电池)'
        products = re.findall(product_pattern, text)
        terms.update(products)

        # 提取数字
        number_pattern = r'\d+\.?\d*'
        numbers = re.findall(number_pattern, text)
        terms.update(numbers)

        return terms

    def check_evidence_sufficiency(
        self,
        question: str,
        evidences: List[Dict],
        min_evidences: int = 1,
        min_confidence: float = 0.5
    ) -> Tuple[bool, str]:
        """
        检查证据充足性

        Args:
            question: 问题
            evidences: 证据列表
            min_evidences: 最小证据数量
            min_confidence: 最小置信度

        Returns:
            (是否充足, 原因说明)
        """
        if not evidences:
            return False, "未找到相关证据"

        if len(evidences) < min_evidences:
            return False, f"证据数量不足（需要至少{min_evidences}条）"

        # 检查平均置信度
        avg_confidence = sum(e.get('score', 0) for e in evidences) / len(evidences)
        if avg_confidence < min_confidence:
            return False, f"证据置信度过低（平均{avg_confidence:.2f}）"

        return True, "证据充足"

    def verify_citation_exists(
        self,
        chunk_id: str
    ) -> bool:
        """
        验证引用的chunk_id是否存在

        Args:
            chunk_id: 片段ID

        Returns:
            是否存在
        """
        if self.chunks_df is None:
            return False

        return chunk_id in self.chunks_df['chunk_id'].values

    def verify_metric_value(
        self,
        company_id: str,
        metric_name: str,
        value: float,
        period: str,
        tolerance: float = 0.01
    ) -> Tuple[bool, Optional[str]]:
        """
        验证财务指标值

        Args:
            company_id: 公司ID
            metric_name: 指标名称
            value: 声称的值
            period: 报告期
            tolerance: 容差

        Returns:
            (是否正确, 错误信息)
        """
        if self.metrics_df is None:
            return False, "指标数据库未加载"

        # 查找实际值
        actual = self.metrics_df[
            (self.metrics_df['company_id'] == company_id) &
            (self.metrics_df['metric_name'] == metric_name) &
            (self.metrics_df['period'] == period)
        ]

        if len(actual) == 0:
            return False, f"未找到{company_id}在{period}的{metric_name}数据"

        actual_value = actual.iloc[0]['value']

        # 检查差异
        if abs(actual_value - value) <= tolerance:
            return True, None
        else:
            return False, f"数值不匹配：声称{value}，实际{actual_value}"


if __name__ == "__main__":
    print("事实校验器模块已加载")
