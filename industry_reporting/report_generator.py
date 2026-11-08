"""
报告生成器
整合财务数据、图谱摘要、检索证据生成研究报告
"""
from typing import Dict, List, Optional
from pathlib import Path
import pandas as pd
from datetime import datetime
from industry_reporting.report_schema import (
    ResearchReport, ReportSection, Evidence, FactCheckResult, REPORT_TEMPLATE
)
from industry_reporting.fact_checker import FactChecker


class _CutoffRetriever:
    """Applies the report's as_of_date to every legacy search call."""

    def __init__(self, retriever, owner):
        self._retriever = retriever
        self._owner = owner

    def search(self, query, **kwargs):
        if self._owner._as_of_date and not kwargs.get('as_of_date'):
            kwargs['as_of_date'] = self._owner._as_of_date
        return self._retriever.search(query, **kwargs)

    def __getattr__(self, name):
        return getattr(self._retriever, name)


class ReportGenerator:
    """研究报告生成器"""

    def __init__(
        self,
        graph_queries,
        metric_calculator,
        hybrid_retriever,
        fact_checker: FactChecker
    ):
        """
        初始化生成器

        Args:
            graph_queries: 图谱查询器
            metric_calculator: 财务计算器
            hybrid_retriever: 混合检索器
            fact_checker: 事实校验器
        """
        self.graph_queries = graph_queries
        self.calculator = metric_calculator
        self.retriever = _CutoffRetriever(hybrid_retriever, self)
        self.fact_checker = fact_checker
        self._as_of_date = None

    def generate_report(
        self,
        industry: str,
        companies: List[str],
        as_of_date: str,
        use_llm: bool = False
    ) -> ResearchReport:
        """
        生成完整研究报告

        Args:
            industry: 行业名称
            companies: 公司列表
            as_of_date: 数据截止日期
            use_llm: 是否使用LLM组织文字

        Returns:
            研究报告对象
        """
        sections = []

        # 所有检索都以报告截止日为硬过滤
        self._as_of_date = as_of_date

        # 1. 行业概览
        overview = self._generate_overview_section(industry, use_llm)
        sections.append(overview)

        # 2. 产业链分析
        industry_chain = self._generate_industry_chain_section(industry, use_llm)
        sections.append(industry_chain)

        # 3. 竞争格局
        competition = self._generate_competition_section(companies, use_llm)
        sections.append(competition)

        # 4. 公司比较
        comparison = self._generate_company_comparison_section(companies, as_of_date, use_llm)
        sections.append(comparison)

        # 5. 风险因素
        risks = self._generate_risks_section(industry, use_llm)
        sections.append(risks)

        # 计算整体指标
        evidence_coverage = self._calculate_evidence_coverage(sections)
        fact_check_pass_rate = self._calculate_fact_check_pass_rate(sections)
        pending_reviews = self._collect_pending_reviews(sections)

        # 生成摘要
        summary = self._generate_summary(sections, use_llm)

        report = ResearchReport(
            title=f"{industry}行业研究报告",
            industry=industry,
            companies=companies,
            as_of_date=as_of_date,
            sections=sections,
            summary=summary,
            evidence_coverage=evidence_coverage,
            fact_check_pass_rate=fact_check_pass_rate,
            pending_reviews=pending_reviews
        )

        return report

    def _generate_overview_section(
        self,
        industry: str,
        use_llm: bool
    ) -> ReportSection:
        """生成行业概览章节"""
        # 检索行业概况
        evidences_raw = self.retriever.search(
            f"{industry}行业概况和市场规模",
            top_k=3
        )

        evidences = [
            Evidence(
                chunk_id=e['chunk_id'],
                text=e['text'],
                source_document=e['source']['document_id'],
                page=e['source']['page'],
                confidence=e['score'],
                match_reason=e['match_reason']
            )
            for e in evidences_raw
        ]

        # 程序生成内容
        facts = [
            f"行业名称: {industry}",
            f"研究资料数: {len(evidences_raw)} 份"
        ]

        # 组织文字
        if use_llm:
            content = self._format_with_llm(evidences)
        else:
            content = self._format_overview_template(industry, evidences)

        # 事实校验
        fact_checks, _ = self.fact_checker.check_answer(content, evidences_raw)

        return ReportSection(
            title="行业概览",
            content=content,
            facts=facts,
            evidences=evidences,
            fact_checks=fact_checks
        )

    def _generate_industry_chain_section(
        self,
        industry: str,
        use_llm: bool
    ) -> ReportSection:
        """生成产业链分析章节"""
        # 查询图谱
        try:
            chain = self.graph_queries.get_industry_chain()

            facts = [
                f"上游节点: {len(chain.get('upstream', []))}个",
                f"中游节点: {len(chain.get('midstream', []))}个",
                f"下游节点: {len(chain.get('downstream', []))}个"
            ]

            content = self._format_industry_chain(chain)

        except Exception as e:
            facts = ["产业链数据不可用"]
            content = f"产业链分析数据暂时不可用。"

        return ReportSection(
            title="产业链分析",
            content=content,
            facts=facts,
            evidences=[],
            fact_checks=[]
        )

    def _generate_competition_section(
        self,
        companies: List[str],
        use_llm: bool
    ) -> ReportSection:
        """生成竞争格局章节"""
        facts = [f"主要参与者: {len(companies)}家"]

        # 查询竞争关系
        content_parts = ["## 主要参与者\n"]
        for company in companies:
            content_parts.append(f"- {company}")

        # 检索竞争格局信息
        evidences_raw = self.retriever.search(
            "竞争格局和市场份额",
            top_k=3
        )

        evidences = [
            Evidence(
                chunk_id=e['chunk_id'],
                text=e['text'],
                source_document=e['source']['document_id'],
                page=e['source']['page'],
                confidence=e['score'],
                match_reason=e['match_reason']
            )
            for e in evidences_raw
        ]

        if evidences:
            content_parts.append("\n\n## 市场竞争特点\n")
            for i, evidence in enumerate(evidences[:2], 1):
                content_parts.append(f"\n{i}. {evidence.text[:200]}... [来源: {evidence.source_document}]")

        content = "".join(content_parts)

        return ReportSection(
            title="竞争格局",
            content=content,
            facts=facts,
            evidences=evidences,
            fact_checks=[]
        )

    def _generate_company_comparison_section(
        self,
        companies: List[str],
        as_of_date: str,
        use_llm: bool
    ) -> ReportSection:
        """生成公司比较章节"""
        # 加载财务数据
        try:
            metrics_df = self.calculator.load_metrics()

            # 筛选指定日期的数据
            period_data = metrics_df[metrics_df['period'] == as_of_date]

            facts = []
            fact_checks = []
            evidences = []
            content_parts = ["## 财务指标对比\n\n"]

            # 生成对比表：显示全部指标，每个值回查指标表并保留来源
            metrics = period_data['metric_name'].unique()

            content_parts.append("| 指标 | " + " | ".join(companies) + " |\n")
            content_parts.append("|---" + "|---" * len(companies) + "|\n")

            for metric in metrics:
                row_parts = [f"| {metric} "]

                for company in companies:
                    company_data = period_data[
                        (period_data['company_id'] == company) &
                        (period_data['metric_name'] == metric)
                    ]

                    if len(company_data) > 0:
                        row = company_data.iloc[0]
                        value = row['value']
                        unit = row['unit']
                        source = row.get('source_document_id', '')
                        page = row.get('source_page', '')
                        row_parts.append(f"| {value:.2f}{unit}（{source} 第{page}页） ")
                        ok, message = self.fact_checker.verify_metric_value(company, metric, float(value), as_of_date)
                        fact_checks.append(FactCheckResult(
                            statement=f"{company} {metric} {value}{unit}",
                            status='verified' if ok else 'unverified',
                            evidence_ids=[str(source)] if source else [],
                            issues=[] if ok else [message]
                        ))
                        if source:
                            evidences.append(Evidence(chunk_id=f"metric:{company}:{metric}:{as_of_date}", text=f"{metric} {value}{unit}",
                                                      source_document=str(source), page=page, confidence=1.0, match_reason='财务指标表'))
                    else:
                        row_parts.append("| — ")
                        fact_checks.append(FactCheckResult(statement=f"{company} {metric}", status='missing_source',
                                                           evidence_ids=[], issues=[f"{company} {metric} {as_of_date} 缺失"]))

                row_parts.append("|\n")
                content_parts.append("".join(row_parts))

            facts.append(f"比较指标: {len(metrics)}个")
            facts.append(f"报告期: {as_of_date}")

        except Exception as e:
            content_parts = [f"财务数据暂时不可用。"]
            facts = ["数据不可用"]
            fact_checks = [FactCheckResult(statement='财务数据', status='missing_source', evidence_ids=[], issues=['财务数据不可用'])]
            evidences = []

        content = "".join(content_parts)

        return ReportSection(
            title="公司比较",
            content=content,
            facts=facts,
            evidences=evidences,
            fact_checks=fact_checks
        )

    def _generate_risks_section(
        self,
        industry: str,
        use_llm: bool
    ) -> ReportSection:
        """生成风险因素章节"""
        # 检索风险信息
        evidences_raw = self.retriever.search(
            f"{industry}行业风险和挑战",
            top_k=3
        )

        evidences = [
            Evidence(
                chunk_id=e['chunk_id'],
                text=e['text'],
                source_document=e['source']['document_id'],
                page=e['source']['page'],
                confidence=e['score'],
                match_reason=e['match_reason']
            )
            for e in evidences_raw
        ]

        facts = [f"风险提示数: {len(evidences)}"]

        content_parts = ["## 主要风险因素\n"]
        for i, evidence in enumerate(evidences, 1):
            content_parts.append(f"\n{i}. {evidence.text[:200]}... [来源: {evidence.source_document} 第{evidence.page}页]")

        content = "".join(content_parts)

        return ReportSection(
            title="风险因素",
            content=content,
            facts=facts,
            evidences=evidences,
            fact_checks=[]
        )

    def _format_overview_template(
        self,
        industry: str,
        evidences: List[Evidence]
    ) -> str:
        """格式化行业概览模板"""
        parts = [f"## {industry}行业概览\n\n"]

        if evidences:
            parts.append("根据现有研究资料：\n")
            for i, evidence in enumerate(evidences[:2], 1):
                parts.append(f"\n{i}. {evidence.text[:200]}...")
                parts.append(f" [来源: {evidence.source_document} 第{evidence.page}页]")
        else:
            parts.append("暂无相关行业概览资料。")

        return "".join(parts)

    def _format_industry_chain(self, chain: Dict) -> str:
        """格式化产业链"""
        parts = ["## 产业链结构\n\n"]

        if 'upstream' in chain and chain['upstream']:
            parts.append("**上游:**\n")
            for node in chain['upstream'][:5]:
                parts.append(f"- {node.get('name', node.get('id'))}\n")

        if 'midstream' in chain and chain['midstream']:
            parts.append("\n**中游:**\n")
            for node in chain['midstream'][:5]:
                parts.append(f"- {node.get('name', node.get('id'))}\n")

        if 'downstream' in chain and chain['downstream']:
            parts.append("\n**下游:**\n")
            for node in chain['downstream'][:5]:
                parts.append(f"- {node.get('name', node.get('id'))}\n")

        return "".join(parts)

    def _format_with_llm(self, evidences: List[Evidence]) -> str:
        """使用LLM格式化（模拟）"""
        # 实际应该调用LLM API
        # 当前返回模板格式
        return self._format_overview_template("行业", evidences)

    def _generate_summary(
        self,
        sections: List[ReportSection],
        use_llm: bool
    ) -> str:
        """生成报告摘要"""
        summary_parts = [
            f"本报告共包含{len(sections)}个主要章节，",
            f"涵盖行业概览、产业链、竞争格局、公司比较和风险分析。"
        ]

        return "".join(summary_parts)

    def _calculate_evidence_coverage(self, sections: List[ReportSection]) -> float:
        """计算证据覆盖率"""
        total_sections = len(sections)
        sections_with_evidence = sum(1 for s in sections if s.evidences)

        if total_sections == 0:
            return None

        return sections_with_evidence / total_sections

    def _calculate_fact_check_pass_rate(self, sections: List[ReportSection]) -> float:
        """计算事实校验通过率"""
        total_checks = sum(len(s.fact_checks) for s in sections)

        if total_checks == 0:
            return None  # 没有检查时无可用统计，不能显示 100%

        passed_checks = sum(
            1 for s in sections
            for check in s.fact_checks
            if check.status == 'verified'
        )

        return passed_checks / total_checks

    def _collect_pending_reviews(self, sections: List[ReportSection]) -> List[str]:
        """收集待核查项"""
        pending = []

        for section in sections:
            for check in section.fact_checks:
                if check.status != 'verified':
                    pending.extend(check.issues)

        return pending


if __name__ == "__main__":
    print("报告生成器模块已加载")
