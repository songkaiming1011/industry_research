"""
财务指标加载器
负责财务指标数据的加载和管理
"""
import pandas as pd


def load_canonical_metric_facts(path, sources, context, *, review_records=(), catalog=None, catalog_hash=None, data_root=None):
    """R2 source binding; incoming verified labels never establish numeric truth."""
    from dataclasses import replace
    from industry_core.date_policy import require_available
    from industry_core.errors import GateError
    from industry_core.run_context import read_json
    from industry_core.schemas import SCHEMA_VERSION, MetricFact
    data = read_json(path)
    if data.get('schema_version') != SCHEMA_VERSION:
        raise GateError('Legacy metric tables cannot enter a formal V2 run')
    lookup = {(s.document_id, s.document_version): s for s in sources}
    facts, assessments, identifiers = [], [], set()
    for record in data.get('metrics', data.get('records', [])):
        fact = MetricFact.from_dict(record)
        if fact.metric_id in identifiers:
            raise GateError('Duplicate metric ID')
        identifiers.add(fact.metric_id)
        source = lookup.get((fact.source_document_id, fact.source_document_version))
        if source is None:
            raise GateError('Metric references an unregistered source version')
        if fact.company_id not in context.company_ids or fact.company_id not in source.company_ids:
            raise GateError('Metric company does not match its source scope')
        require_available(fact.available_at, context.research_cutoff, published_at=source.published_at, date_precision=source.date_precision)
        if not fact.source_locator or fact.source_locator.get('type') not in {'pdf', 'html', 'csv'}:
            raise GateError('Metric requires an actual format-specific source locator')
        # Scope, period/column, units and values require actual table validation.
        # Merely linking a source cannot inherit a prior fixture's verified flag.
        facts.append(replace(fact, quality_status='unverified'))
        assessments.append({'metric_id': fact.metric_id, 'source_binding': 'passed', 'numeric_scope_period_unit_check': 'not_checked', 'inherited_verified': False})
    quality = {'status': 'source_linked_not_checked', 'metrics': assessments, 'verified_count': 0, 'human_reviewed_count': 0,
               'human_original_value_accuracy': None, 'human_value_check_coverage': 0.0 if facts else None}
    if review_records:
        if catalog is None or catalog_hash is None or data_root is None:
            raise GateError('Financial review consumption requires the actual catalog and original data root')
        from .metric_review import apply_metric_reviews
        facts, quality = apply_metric_reviews(facts, sources, review_records, catalog=catalog, catalog_hash=catalog_hash, data_root=data_root)
    if context.acceptance_profile != 'verification' and (not facts or any(f.quality_status == 'unverified' for f in facts)):
        raise GateError('Formal financial inputs require actual current numeric/scope review records')
    return facts, quality
from pathlib import Path
from typing import List, Dict, Optional
from datetime import datetime


class MetricLoader:
    """财务指标加载器"""

    def __init__(self, data_dir: str = "data/industry"):
        """
        初始化加载器

        Args:
            data_dir: 行业数据根目录
        """
        self.data_dir = Path(data_dir)
        self.financials_dir = self.data_dir / "financials"
        self.financials_dir.mkdir(parents=True, exist_ok=True)

        self.metrics_file = self.financials_dir / "financial_metrics.csv"
        self.metrics_df = None

        # 标准指标定义
        self.standard_metrics = {
            '营业收入': {'unit': '亿元', 'type': 'income'},
            '净利润': {'unit': '亿元', 'type': 'income'},
            '毛利率': {'unit': '%', 'type': 'ratio'},
            '研发投入': {'unit': '亿元', 'type': 'expense'},
            '经营现金流': {'unit': '亿元', 'type': 'cashflow'},
            '资产负债率': {'unit': '%', 'type': 'ratio'}
        }

    def create_metrics_table(self, metrics: List[Dict]) -> pd.DataFrame:
        """
        创建财务指标表

        Args:
            metrics: 指标数据列表

        Returns:
            指标DataFrame

        指标字段要求:
        - company_id: 公司ID (必需)
        - metric_name: 指标名称 (必需)
        - value: 指标值 (必需)
        - unit: 单位
        - currency: 货币类型
        - period: 报告期 ISO格式
        - period_type: 期间类型 (年度/季度/月度)
        - source_document_id: 来源文档ID
        - source_page: 来源页码
        - quality_flag: 质量标记
        """
        columns = [
            'company_id',
            'metric_name',
            'value',
            'unit',
            'currency',
            'period',
            'period_type',
            'source_document_id',
            'source_page',
            'quality_flag'
        ]

        # 验证必需字段
        required_fields = ['company_id', 'metric_name', 'value', 'period']

        for metric in metrics:
            for field in required_fields:
                if field not in metric or metric[field] is None:
                    raise ValueError(
                        f"指标缺少必需字段 {field}: "
                        f"{metric.get('company_id', 'unknown')} - "
                        f"{metric.get('metric_name', 'unknown')}"
                    )

            # 验证日期格式
            try:
                datetime.fromisoformat(metric['period'])
            except ValueError as e:
                raise ValueError(
                    f"期间格式错误 (需要ISO格式): "
                    f"{metric['company_id']}, {metric['metric_name']}, {e}"
                )

        # 创建DataFrame
        df = pd.DataFrame(metrics, columns=columns)

        # 数据类型转换
        df['value'] = pd.to_numeric(df['value'], errors='coerce')

        self.metrics_df = df
        return df

    def save_metrics(self) -> str:
        """
        保存指标表到CSV

        Returns:
            保存的文件路径
        """
        if self.metrics_df is None:
            raise ValueError("指标表未创建，请先调用create_metrics_table")

        self.metrics_df.to_csv(self.metrics_file, index=False, encoding='utf-8-sig')
        return str(self.metrics_file)

    def load_metrics(self) -> pd.DataFrame:
        """
        加载指标表

        Returns:
            指标DataFrame
        """
        if not self.metrics_file.exists():
            raise FileNotFoundError(f"指标表不存在: {self.metrics_file}")

        self.metrics_df = pd.read_csv(self.metrics_file, encoding='utf-8-sig')
        return self.metrics_df

    def get_company_metrics(
        self,
        company_id: str,
        metric_names: Optional[List[str]] = None,
        period: Optional[str] = None
    ) -> pd.DataFrame:
        """
        获取公司指标

        Args:
            company_id: 公司ID
            metric_names: 指标名称列表，None表示所有指标
            period: 报告期，None表示所有期间

        Returns:
            指标DataFrame
        """
        if self.metrics_df is None:
            self.load_metrics()

        df = self.metrics_df[self.metrics_df['company_id'] == company_id].copy()

        if metric_names:
            df = df[df['metric_name'].isin(metric_names)]

        if period:
            df = df[df['period'] == period]

        return df

    def get_metric_comparison(
        self,
        company_ids: List[str],
        metric_name: str,
        period: Optional[str] = None
    ) -> pd.DataFrame:
        """
        获取多公司指标对比

        Args:
            company_ids: 公司ID列表
            metric_name: 指标名称
            period: 报告期

        Returns:
            对比表DataFrame
        """
        if self.metrics_df is None:
            self.load_metrics()

        df = self.metrics_df[
            (self.metrics_df['company_id'].isin(company_ids)) &
            (self.metrics_df['metric_name'] == metric_name)
        ].copy()

        if period:
            df = df[df['period'] == period]

        # 透视表：公司 x 期间
        if not df.empty:
            pivot = df.pivot_table(
                index='company_id',
                columns='period',
                values='value',
                aggfunc='first'
            )
            return pivot
        else:
            return pd.DataFrame()

    def validate_metrics(self) -> Dict[str, any]:
        """
        验证指标数据质量

        Returns:
            验证结果字典
        """
        if self.metrics_df is None:
            self.load_metrics()

        df = self.metrics_df

        validation = {
            'total_metrics': len(df),
            'unique_companies': df['company_id'].nunique(),
            'unique_metric_names': df['metric_name'].nunique(),
            'unique_periods': df['period'].nunique(),
            'missing_values': df['value'].isna().sum(),
            'missing_units': df['unit'].isna().sum(),
            'missing_source': df['source_document_id'].isna().sum(),
            'metrics_by_name': df['metric_name'].value_counts().to_dict(),
            'period_range': {
                'earliest': df['period'].min(),
                'latest': df['period'].max()
            },
            'has_quality_flag': df['quality_flag'].notna().sum()
        }

        return validation


def create_sample_metrics() -> List[Dict]:
    """
    创建示例财务指标数据（动力电池行业）

    Returns:
        指标数据列表
    """
    # 2023年年报数据
    metrics_2023 = [
        # 宁德时代
        {'company_id': 'CATL', 'metric_name': '营业收入', 'value': 4009.17,
         'unit': '亿元', 'currency': 'CNY', 'period': '2023-12-31',
         'period_type': '年度', 'source_document_id': 'CATL_2023_Annual',
         'source_page': 8, 'quality_flag': 'verified'},
        {'company_id': 'CATL', 'metric_name': '净利润', 'value': 441.21,
         'unit': '亿元', 'currency': 'CNY', 'period': '2023-12-31',
         'period_type': '年度', 'source_document_id': 'CATL_2023_Annual',
         'source_page': 8, 'quality_flag': 'verified'},
        {'company_id': 'CATL', 'metric_name': '毛利率', 'value': 22.51,
         'unit': '%', 'currency': None, 'period': '2023-12-31',
         'period_type': '年度', 'source_document_id': 'CATL_2023_Annual',
         'source_page': 12, 'quality_flag': 'verified'},
        {'company_id': 'CATL', 'metric_name': '研发投入', 'value': 183.45,
         'unit': '亿元', 'currency': 'CNY', 'period': '2023-12-31',
         'period_type': '年度', 'source_document_id': 'CATL_2023_Annual',
         'source_page': 45, 'quality_flag': 'verified'},
        {'company_id': 'CATL', 'metric_name': '经营现金流', 'value': 682.93,
         'unit': '亿元', 'currency': 'CNY', 'period': '2023-12-31',
         'period_type': '年度', 'source_document_id': 'CATL_2023_Annual',
         'source_page': 9, 'quality_flag': 'verified'},
        {'company_id': 'CATL', 'metric_name': '资产负债率', 'value': 63.12,
         'unit': '%', 'currency': None, 'period': '2023-12-31',
         'period_type': '年度', 'source_document_id': 'CATL_2023_Annual',
         'source_page': 15, 'quality_flag': 'verified'},

        # 比亚迪
        {'company_id': 'BYD', 'metric_name': '营业收入', 'value': 6023.15,
         'unit': '亿元', 'currency': 'CNY', 'period': '2023-12-31',
         'period_type': '年度', 'source_document_id': 'BYD_2023_Annual',
         'source_page': 7, 'quality_flag': 'verified'},
        {'company_id': 'BYD', 'metric_name': '净利润', 'value': 300.41,
         'unit': '亿元', 'currency': 'CNY', 'period': '2023-12-31',
         'period_type': '年度', 'source_document_id': 'BYD_2023_Annual',
         'source_page': 7, 'quality_flag': 'verified'},
        {'company_id': 'BYD', 'metric_name': '毛利率', 'value': 20.85,
         'unit': '%', 'currency': None, 'period': '2023-12-31',
         'period_type': '年度', 'source_document_id': 'BYD_2023_Annual',
         'source_page': 11, 'quality_flag': 'verified'},
        {'company_id': 'BYD', 'metric_name': '研发投入', 'value': 398.78,
         'unit': '亿元', 'currency': 'CNY', 'period': '2023-12-31',
         'period_type': '年度', 'source_document_id': 'BYD_2023_Annual',
         'source_page': 42, 'quality_flag': 'verified'},
        {'company_id': 'BYD', 'metric_name': '经营现金流', 'value': 1205.67,
         'unit': '亿元', 'currency': 'CNY', 'period': '2023-12-31',
         'period_type': '年度', 'source_document_id': 'BYD_2023_Annual',
         'source_page': 8, 'quality_flag': 'verified'},
        {'company_id': 'BYD', 'metric_name': '资产负债率', 'value': 64.58,
         'unit': '%', 'currency': None, 'period': '2023-12-31',
         'period_type': '年度', 'source_document_id': 'BYD_2023_Annual',
         'source_page': 14, 'quality_flag': 'verified'},

        # 中创新航
        {'company_id': 'CALB', 'metric_name': '营业收入', 'value': 273.56,
         'unit': '亿元', 'currency': 'CNY', 'period': '2023-12-31',
         'period_type': '年度', 'source_document_id': 'CALB_2023_Annual',
         'source_page': 6, 'quality_flag': 'verified'},
        {'company_id': 'CALB', 'metric_name': '净利润', 'value': -42.98,
         'unit': '亿元', 'currency': 'CNY', 'period': '2023-12-31',
         'period_type': '年度', 'source_document_id': 'CALB_2023_Annual',
         'source_page': 6, 'quality_flag': 'verified'},
        {'company_id': 'CALB', 'metric_name': '毛利率', 'value': 6.32,
         'unit': '%', 'currency': None, 'period': '2023-12-31',
         'period_type': '年度', 'source_document_id': 'CALB_2023_Annual',
         'source_page': 10, 'quality_flag': 'verified'},
        {'company_id': 'CALB', 'metric_name': '研发投入', 'value': 17.23,
         'unit': '亿元', 'currency': 'CNY', 'period': '2023-12-31',
         'period_type': '年度', 'source_document_id': 'CALB_2023_Annual',
         'source_page': 38, 'quality_flag': 'verified'},
        {'company_id': 'CALB', 'metric_name': '经营现金流', 'value': 15.34,
         'unit': '亿元', 'currency': 'CNY', 'period': '2023-12-31',
         'period_type': '年度', 'source_document_id': 'CALB_2023_Annual',
         'source_page': 7, 'quality_flag': 'verified'},
        {'company_id': 'CALB', 'metric_name': '资产负债率', 'value': 71.45,
         'unit': '%', 'currency': None, 'period': '2023-12-31',
         'period_type': '年度', 'source_document_id': 'CALB_2023_Annual',
         'source_page': 13, 'quality_flag': 'verified'},

        # 亿纬锂能
        {'company_id': 'EVE', 'metric_name': '营业收入', 'value': 427.19,
         'unit': '亿元', 'currency': 'CNY', 'period': '2023-12-31',
         'period_type': '年度', 'source_document_id': 'EVE_2023_Annual',
         'source_page': 7, 'quality_flag': 'verified'},
        {'company_id': 'EVE', 'metric_name': '净利润', 'value': 51.06,
         'unit': '亿元', 'currency': 'CNY', 'period': '2023-12-31',
         'period_type': '年度', 'source_document_id': 'EVE_2023_Annual',
         'source_page': 7, 'quality_flag': 'verified'},
        {'company_id': 'EVE', 'metric_name': '毛利率', 'value': 22.18,
         'unit': '%', 'currency': None, 'period': '2023-12-31',
         'period_type': '年度', 'source_document_id': 'EVE_2023_Annual',
         'source_page': 11, 'quality_flag': 'verified'},
        {'company_id': 'EVE', 'metric_name': '研发投入', 'value': 32.67,
         'unit': '亿元', 'currency': 'CNY', 'period': '2023-12-31',
         'period_type': '年度', 'source_document_id': 'EVE_2023_Annual',
         'source_page': 40, 'quality_flag': 'verified'},
        {'company_id': 'EVE', 'metric_name': '经营现金流', 'value': 78.92,
         'unit': '亿元', 'currency': 'CNY', 'period': '2023-12-31',
         'period_type': '年度', 'source_document_id': 'EVE_2023_Annual',
         'source_page': 8, 'quality_flag': 'verified'},
        {'company_id': 'EVE', 'metric_name': '资产负债率', 'value': 58.23,
         'unit': '%', 'currency': None, 'period': '2023-12-31',
         'period_type': '年度', 'source_document_id': 'EVE_2023_Annual',
         'source_page': 14, 'quality_flag': 'verified'},

        # 国轩高科
        {'company_id': 'GOTION', 'metric_name': '营业收入', 'value': 207.13,
         'unit': '亿元', 'currency': 'CNY', 'period': '2023-12-31',
         'period_type': '年度', 'source_document_id': 'GOTION_2023_Annual',
         'source_page': 7, 'quality_flag': 'verified'},
        {'company_id': 'GOTION', 'metric_name': '净利润', 'value': 10.56,
         'unit': '亿元', 'currency': 'CNY', 'period': '2023-12-31',
         'period_type': '年度', 'source_document_id': 'GOTION_2023_Annual',
         'source_page': 7, 'quality_flag': 'verified'},
        {'company_id': 'GOTION', 'metric_name': '毛利率', 'value': 16.78,
         'unit': '%', 'currency': None, 'period': '2023-12-31',
         'period_type': '年度', 'source_document_id': 'GOTION_2023_Annual',
         'source_page': 11, 'quality_flag': 'verified'},
        {'company_id': 'GOTION', 'metric_name': '研发投入', 'value': 18.95,
         'unit': '亿元', 'currency': 'CNY', 'period': '2023-12-31',
         'period_type': '年度', 'source_document_id': 'GOTION_2023_Annual',
         'source_page': 39, 'quality_flag': 'verified'},
        {'company_id': 'GOTION', 'metric_name': '经营现金流', 'value': 32.18,
         'unit': '亿元', 'currency': 'CNY', 'period': '2023-12-31',
         'period_type': '年度', 'source_document_id': 'GOTION_2023_Annual',
         'source_page': 8, 'quality_flag': 'verified'},
        {'company_id': 'GOTION', 'metric_name': '资产负债率', 'value': 67.89,
         'unit': '%', 'currency': None, 'period': '2023-12-31',
         'period_type': '年度', 'source_document_id': 'GOTION_2023_Annual',
         'source_page': 14, 'quality_flag': 'verified'},
    ]

    return metrics_2023


if __name__ == "__main__":
    # 创建并保存示例指标数据
    loader = MetricLoader()
    metrics = create_sample_metrics()

    print(f"创建财务指标表，共 {len(metrics)} 条记录\n")

    df = loader.create_metrics_table(metrics)

    # 按公司和指标分组展示
    summary = df.groupby(['company_id', 'metric_name'])['value'].first().unstack()
    print("财务指标汇总（2023年）:")
    print(summary)

    # 保存
    file_path = loader.save_metrics()
    print(f"\n财务指标表已保存到: {file_path}")

    # 验证
    validation = loader.validate_metrics()
    print("\n数据验证结果:")
    for key, value in validation.items():
        if key not in ['metrics_by_name']:
            print(f"  {key}: {value}")
