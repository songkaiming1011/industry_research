"""
研究问答系统
整合检索、图谱查询、财务数据和事实校验
"""
from typing import Dict, List, Optional, Tuple
import re
from pathlib import Path
from industry_reporting.report_schema import QuestionAnswer, Evidence, QUESTION_TYPES
from industry_reporting.fact_checker import FactChecker


class ResearchQA:
    """研究问答系统"""

    def __init__(
        self,
        hybrid_retriever,
        graph_queries,
        metric_calculator,
        fact_checker: FactChecker
    ):
        """
        初始化问答系统

        Args:
            hybrid_retriever: 混合检索器
            graph_queries: 图谱查询器
            metric_calculator: 财务指标计算器
            fact_checker: 事实校验器
        """
        self.retriever = hybrid_retriever
        self.graph_queries = graph_queries
        self.calculator = metric_calculator
        self.fact_checker = fact_checker

    def answer_question(
        self,
        question: str,
        use_llm: bool = False,
        company_filter: List[str] = None
    ) -> QuestionAnswer:
        """
        回答研究问题

        Args:
            question: 问题文本
            use_llm: 是否使用云端LLM
            company_filter: 公司过滤

        Returns:
            问答结果
        """
        # 1. 识别问题类型
        question_type = self._identify_question_type(question)

        # 2. 根据类型选择策略
        if question_type == 'fact':
            return self._answer_fact_question(question, use_llm, company_filter)
        elif question_type == 'comparison':
            return self._answer_comparison_question(question, use_llm, company_filter)
        elif question_type == 'relation':
            return self._answer_relation_question(question, use_llm, company_filter)
        elif question_type == 'risk':
            return self._answer_risk_question(question, use_llm, company_filter)
        else:
            return self._answer_general_question(question, use_llm, company_filter)

    def _identify_question_type(self, question: str) -> str:
        """
        识别问题类型

        Args:
            question: 问题文本

        Returns:
            问题类型
        """
        # 具体意图优先于“有哪些/多少”等通用词
        for qtype in ('risk', 'comparison', 'relation', 'fact'):
            for pattern in QUESTION_TYPES[qtype]['patterns']:
                if pattern in question:
                    return qtype

        return 'fact'  # 默认为事实查询

    def _answer_fact_question(
        self,
        question: str,
        use_llm: bool,
        company_filter: List[str]
    ) -> QuestionAnswer:
        """
        回答事实查询问题

        Args:
            question: 问题
            use_llm: 是否使用LLM
            company_filter: 公司过滤

        Returns:
            问答结果
        """
        # 检索证据
        evidences_raw = self.retriever.search(
            question,
            top_k=5,
            company_ids=company_filter
        )

        # 转换为Evidence对象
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

        # 检查证据充足性
        sufficient, reason = self.fact_checker.check_evidence_sufficiency(
            question, evidences_raw
        )

        if not sufficient:
            return QuestionAnswer(
                question=question,
                question_type='fact',
                answer=f"资料不足：{reason}",
                confidence=0.0,
                evidences=[],
                verification_status='insufficient'
            )

        # 生成回答
        if use_llm:
            answer = self._generate_answer_with_llm(question, evidences)
        else:
            answer = self._generate_answer_with_template(question, evidences)

        # 事实校验
        check_results, pending = self.fact_checker.check_answer(
            answer,
            [e.__dict__ for e in evidences]
        )

        verification_status = 'verified' if not pending else 'partial'

        return QuestionAnswer(
            question=question,
            question_type='fact',
            answer=answer,
            confidence=0.8 if use_llm else 0.6,
            evidences=evidences,
            uncertainties=pending,
            verification_status=verification_status
        )

    def _answer_comparison_question(
        self,
        question: str,
        use_llm: bool,
        company_filter: List[str]
    ) -> QuestionAnswer:
        """回答对比分析问题"""
        # 提取公司名
        companies = self._extract_companies(question)

        if len(companies) < 2:
            return QuestionAnswer(
                question=question,
                question_type='comparison',
                answer="无法识别要比较的公司，请明确指定",
                confidence=0.0,
                evidences=[],
                verification_status='insufficient'
            )

        # 检索证据
        evidences_raw = self.retriever.search(
            question,
            top_k=5,
            company_ids=companies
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

        # 查询财务数据：从指标表读取实际值并保留来源
        data_sources = self._metric_sources(question, companies)

        # 生成回答
        if use_llm:
            answer = self._generate_answer_with_llm(question, evidences, data_sources)
        else:
            answer = self._generate_comparison_template(companies, evidences, data_sources)

        return QuestionAnswer(
            question=question,
            question_type='comparison',
            answer=answer,
            confidence=0.75,
            evidences=evidences,
            data_sources=data_sources,
            uncertainties=self.fact_checker.check_answer(answer, [e.__dict__ for e in evidences], data_sources)[1],
            verification_status='partial' if data_sources else 'insufficient'
        )

    def _answer_relation_question(
        self,
        question: str,
        use_llm: bool,
        company_filter: List[str]
    ) -> QuestionAnswer:
        """回答关系查询问题"""
        # 提取公司
        companies = self._extract_companies(question)

        if not companies:
            return QuestionAnswer(
                question=question,
                question_type='relation',
                answer="无法识别公司实体",
                confidence=0.0,
                evidences=[],
                verification_status='insufficient'
            )

        # 查询图谱
        company_id = companies[0]
        relations = self.graph_queries.get_node_relations(company_id)

        # 检索补充证据
        evidences_raw = self.retriever.search(question, top_k=3)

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

        # 生成回答
        if relations:
            answer = self._format_relations(relations)
        else:
            answer = "未找到相关关系信息"

        return QuestionAnswer(
            question=question,
            question_type='relation',
            answer=answer,
            confidence=0.9 if relations else 0.3,
            evidences=evidences,
            verification_status='verified' if relations else 'insufficient'
        )

    def _answer_risk_question(
        self,
        question: str,
        use_llm: bool,
        company_filter: List[str]
    ) -> QuestionAnswer:
        """回答风险分析问题"""
        # 检索风险相关证据
        evidences_raw = self.retriever.search(
            question,
            top_k=5,
            source_types=['政策文件', '行业研究报告']  # 优先政策和研究报告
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

        if not evidences:
            return QuestionAnswer(
                question=question,
                question_type='risk',
                answer="资料不足：未找到相关风险信息",
                confidence=0.0,
                evidences=[],
                verification_status='insufficient'
            )

        # 生成回答
        if use_llm:
            answer = self._generate_answer_with_llm(question, evidences)
        else:
            answer = self._generate_risk_template(evidences)

        return QuestionAnswer(
            question=question,
            question_type='risk',
            answer=answer,
            confidence=0.7,
            evidences=evidences,
            uncertainties=["风险评估基于当前可获得资料"] + self.fact_checker.check_answer(answer, [e.__dict__ for e in evidences])[1],
            verification_status='partial'
        )

    def _answer_general_question(
        self,
        question: str,
        use_llm: bool,
        company_filter: List[str]
    ) -> QuestionAnswer:
        """回答一般问题"""
        return self._answer_fact_question(question, use_llm, company_filter)

    def _generate_answer_with_llm(
        self,
        question: str,
        evidences: List[Evidence],
        data_sources: List[Dict] = None
    ) -> str:
        """
        使用LLM生成回答（模拟）

        Args:
            question: 问题
            evidences: 证据列表
            data_sources: 数据来源

        Returns:
            回答文本
        """
        from industry_reporting.llm_client import LLMError, build_messages
        template = self._generate_answer_with_template(question, evidences)
        client = getattr(self, 'llm_client', None)
        if client is None:
            self.last_generation = {'effective_mode': 'local_template', 'fallback_reason': 'no LLM client configured'}
            return template + "\n（未配置模型，以上为本地模板回答）"
        rows = [{'id': e.chunk_id, 'text': e.text[:800]} for e in evidences]
        try:
            response, meta = client.complete(build_messages(question, 'legacy', rows, data_sources or []))
        except LLMError as exc:
            self.last_generation = {'effective_mode': 'local_template', 'fallback_reason': str(exc), 'attempts': getattr(exc, 'attempts', [])}
            return template + "\n（模型调用失败，已回退为本地模板回答）"
        allowed = {r['id'] for r in rows}
        cited = set(response['citation_ids']) | {c for claim in response['claims'] for c in claim['citation_ids']}
        if cited - allowed:
            self.last_generation = {'effective_mode': 'local_template', 'fallback_reason': 'citation outside supplied evidence'}
            return template + "\n（模型引用了未提供的证据，已回退为本地模板回答）"
        self.last_generation = {'effective_mode': 'cloud', 'model': client.settings.model, **meta}
        return response['answer']

    def _generate_answer_with_template(
        self,
        question: str,
        evidences: List[Evidence]
    ) -> str:
        """
        使用模板生成回答

        Args:
            question: 问题
            evidences: 证据列表

        Returns:
            回答文本
        """
        if not evidences:
            return "资料不足，无法回答该问题。"

        # 简单模板
        answer_parts = ["根据现有资料：\n"]

        for i, evidence in enumerate(evidences[:3], 1):
            answer_parts.append(f"\n{i}. {evidence.text[:100]}... [来源: {evidence.source_document} 第{evidence.page}页]")

        return "".join(answer_parts)

    def _metric_sources(self, question: str, companies: List[str]) -> List[Dict]:
        """读取问题所指指标在各公司最近期间的实际值；无数据时返回空列表。"""
        metrics_df = getattr(self.fact_checker, 'metrics_df', None)
        if metrics_df is None or metrics_df.empty:
            return []
        names = [m for m in metrics_df['metric_name'].unique() if m in question]
        rows = []
        for name in names:
            subset = metrics_df[(metrics_df['metric_name'] == name) & (metrics_df['company_id'].isin(companies))]
            if subset.empty:
                continue
            period = subset['period'].max()
            for _, row in subset[subset['period'] == period].iterrows():
                rows.append({'company_id': row['company_id'], 'metric_name': name, 'value': row['value'],
                             'unit': row.get('unit', ''), 'period': period,
                             'source_document_id': row.get('source_document_id', ''), 'source_page': row.get('source_page', '')})
        return rows

    def _generate_comparison_template(
        self,
        companies: List[str],
        evidences: List[Evidence],
        data_sources: List[Dict] = None
    ) -> str:
        """生成对比模板回答"""
        answer = f"关于{' 和 '.join(companies)}的对比：\n"
        for ds in data_sources or []:
            answer += f"\n- {ds['company_id']} {ds['period']} {ds['metric_name']}：{ds['value']}{ds['unit']}（来源 {ds['source_document_id']} 第{ds['source_page']}页）"

        for i, evidence in enumerate(evidences[:3], 1):
            answer += f"\n{i}. {evidence.text[:100]}... [来源: {evidence.source_document} 第{evidence.page}页]"

        return answer

    def _generate_risk_template(self, evidences: List[Evidence]) -> str:
        """生成风险分析模板回答"""
        answer = "主要风险因素包括：\n"

        for i, evidence in enumerate(evidences[:3], 1):
            answer += f"\n{i}. {evidence.text[:100]}... [来源: {evidence.source_document} 第{evidence.page}页]"

        return answer

    def _format_relations(self, relations: List[Dict]) -> str:
        """格式化关系信息"""
        if not relations:
            return "未找到相关关系"

        answer_parts = ["关系信息：\n"]

        for i, rel in enumerate(relations[:5], 1):
            if rel['direction'] == 'out':
                answer_parts.append(f"\n{i}. {rel['relation_type']} → {rel['target_name']}")
            else:
                answer_parts.append(f"\n{i}. {rel['source_name']} → {rel['relation_type']}")

        return "".join(answer_parts)

    def _extract_companies(self, text: str) -> List[str]:
        """
        提取公司名称

        Args:
            text: 文本

        Returns:
            公司ID列表
        """
        companies = []

        company_mapping = {
            '宁德时代': 'CATL',
            'CATL': 'CATL',
            '比亚迪': 'BYD',
            'BYD': 'BYD',
            '中创新航': 'CALB',
            'CALB': 'CALB',
            '亿纬锂能': 'EVE',
            'EVE': 'EVE',
            '国轩高科': 'GOTION',
            'GOTION': 'GOTION'
        }

        for name, company_id in company_mapping.items():
            if name in text and company_id not in companies:
                companies.append(company_id)

        return companies


if __name__ == "__main__":
    print("研究问答系统模块已加载")
