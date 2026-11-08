"""
报告数据结构定义
定义研究问答和报告的Schema
"""
from typing import Dict, List, Optional, Literal
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class Evidence:
    """证据结构"""
    chunk_id: str
    text: str
    source_document: str
    page: int
    confidence: float
    match_reason: str


@dataclass
class QuestionAnswer:
    """问答结构"""
    question: str
    question_type: Literal['fact', 'comparison', 'relation', 'risk']
    answer: str
    confidence: float
    evidences: List[Evidence]
    data_sources: List[Dict] = field(default_factory=list)  # 财务数据/图谱数据来源
    uncertainties: List[str] = field(default_factory=list)  # 不确定性说明
    verification_status: Literal['verified', 'partial', 'insufficient'] = 'verified'
    generated_at: str = field(default_factory=lambda: datetime.now().isoformat())


@dataclass
class FactCheckResult:
    """事实校验结果"""
    statement: str
    status: Literal['verified', 'unverified', 'conflict', 'missing_source']
    evidence_ids: List[str]
    issues: List[str] = field(default_factory=list)
    confidence: float = 1.0


@dataclass
class ReportSection:
    """报告章节"""
    title: str
    content: str
    facts: List[str] = field(default_factory=list)
    evidences: List[Evidence] = field(default_factory=list)
    fact_checks: List[FactCheckResult] = field(default_factory=list)


@dataclass
class ResearchReport:
    """研究报告"""
    title: str
    industry: str
    companies: List[str]
    as_of_date: str
    sections: List[ReportSection]
    summary: str
    evidence_coverage: float  # 证据覆盖率
    fact_check_pass_rate: float  # 事实校验通过率
    pending_reviews: List[str] = field(default_factory=list)  # 待核查项
    generated_at: str = field(default_factory=lambda: datetime.now().isoformat())


# 问题类型定义
QUESTION_TYPES = {
    'fact': {
        'name': '事实查询',
        'patterns': ['什么是', '是什么', '有哪些', '多少', '何时', '哪里'],
        'example': '宁德时代的主要产品有哪些？'
    },
    'comparison': {
        'name': '对比分析',
        'patterns': ['比较', '对比', '差异', '优势', '劣势', '谁更'],
        'example': '比亚迪和宁德时代的毛利率对比'
    },
    'relation': {
        'name': '关系查询',
        'patterns': ['关系', '供应商', '客户', '竞争', '合作', '影响'],
        'example': '宁德时代的主要客户是谁？'
    },
    'risk': {
        'name': '风险分析',
        'patterns': ['风险', '挑战', '威胁', '问题', '隐患', '不确定'],
        'example': '动力电池行业面临哪些风险？'
    }
}


# 报告模板结构
REPORT_TEMPLATE = {
    'sections': [
        {
            'id': 'overview',
            'title': '行业概览',
            'required': True,
            'components': ['industry_definition', 'market_size', 'key_drivers']
        },
        {
            'id': 'industry_chain',
            'title': '产业链分析',
            'required': True,
            'components': ['upstream', 'midstream', 'downstream']
        },
        {
            'id': 'competition',
            'title': '竞争格局',
            'required': True,
            'components': ['market_share', 'key_players', 'competitive_advantages']
        },
        {
            'id': 'company_comparison',
            'title': '公司比较',
            'required': True,
            'components': ['financial_metrics', 'operational_metrics', 'strengths_weaknesses']
        },
        {
            'id': 'risks',
            'title': '风险因素',
            'required': True,
            'components': ['policy_risks', 'market_risks', 'technology_risks']
        }
    ]
}


if __name__ == "__main__":
    print("报告Schema模块已加载")
    print(f"问题类型: {list(QUESTION_TYPES.keys())}")
    print(f"报告章节: {len(REPORT_TEMPLATE['sections'])}")
