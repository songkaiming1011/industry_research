"""
财务指标计算器
负责指标计算、单位统一和时间序列分析
"""
from typing import Dict, List, Optional, Tuple
import pandas as pd
from pathlib import Path
import json


class MetricCalculator:
    """财务指标计算器"""

    def __init__(self, data_dir: str = "data/industry"):
        """
        初始化计算器

        Args:
            data_dir: 数据目录
        """
        self.data_dir = Path(data_dir)
        self.financials_dir = self.data_dir / "financials"

        # 单位转换表
        self.unit_conversions = {
            '亿元': 1.0,
            '万元': 0.0001,
            '元': 0.00000001,
            '%': 1.0,
            '百分比': 1.0
        }

    def load_metrics(self) -> pd.DataFrame:
        """
        加载财务指标数据

        Returns:
            指标DataFrame
        """
        metrics_file = self.financials_dir / "financial_metrics.csv"

        if not metrics_file.exists():
            raise FileNotFoundError(f"财务指标文件不存在: {metrics_file}")

        df = pd.read_csv(metrics_file, encoding='utf-8-sig')

        # 统一单位
        df = self._normalize_units(df)

        return df

    def _normalize_units(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        统一单位

        Args:
            df: 原始DataFrame

        Returns:
            单位统一后的DataFrame
        """
        df = df.copy()

        # 检查是否有currency和unit列
        if 'value' in df.columns and 'unit' in df.columns:
            # 统一金额单位到亿元
            for idx, row in df.iterrows():
                unit = row.get('unit', '亿元')
                if unit in self.unit_conversions:
                    conversion_factor = self.unit_conversions[unit]
                    df.at[idx, 'value_normalized'] = row['value'] * conversion_factor
                    df.at[idx, 'unit_normalized'] = '亿元' if unit != '%' else '%'
                else:
                    df.at[idx, 'value_normalized'] = row['value']
                    df.at[idx, 'unit_normalized'] = unit

        return df

    @staticmethod
    def _series(df, metric_name, company_id):
        rows = df[(df['company_id'] == company_id) & (df['metric_name'] == metric_name)].copy()
        rows['_end'] = pd.to_datetime(rows['period'].astype(str), errors='coerce')
        return rows.dropna(subset=['_end']).sort_values('_end')

    @staticmethod
    def _relative_growth(current, base) -> Optional[float]:
        # 零基数无定义；负基数/盈亏反转不给普通增长率（V2 见 calculations.growth）
        if base is None or current is None or base <= 0 or current < 0:
            return None
        return round((current - base) / base * 100, 2)

    def _pick(self, rows, end, period_type):
        match = rows[rows['_end'] == end]
        if 'period_type' in rows.columns and period_type is not None:
            match = match[match['period_type'] == period_type]
        if len(match) != 1:
            return None
        return float(match.iloc[0]['value'])

    def calculate_yoy_growth(
        self,
        df: pd.DataFrame,
        metric_name: str,
        company_id: str,
        report_period: Optional[str] = None
    ) -> Optional[float]:
        """同比：本期与上年相同期末、相同期间类型比较；无基期返回 None。"""
        rows = self._series(df, metric_name, company_id)
        if rows.empty:
            return None
        current = rows.iloc[-1] if report_period is None else rows[rows['_end'] == pd.Timestamp(report_period)]
        if isinstance(current, pd.DataFrame):
            if len(current) != 1:
                return None
            current = current.iloc[0]
        period_type = current.get('period_type') if 'period_type' in rows.columns else None
        base_end = current['_end'] - pd.DateOffset(years=1)
        base = self._pick(rows, base_end, period_type)
        return self._relative_growth(float(current['value']), base)

    def calculate_qoq_growth(
        self,
        df: pd.DataFrame,
        metric_name: str,
        company_id: str,
        report_period: Optional[str] = None
    ) -> Optional[float]:
        """环比：仅限单季，与紧邻上一单季比较；缺相邻季度返回 None，不跨期冒算。"""
        rows = self._series(df, metric_name, company_id)
        if 'period_type' in rows.columns:
            rows = rows[rows['period_type'].isin(['单季', 'quarter'])]
        if rows.empty:
            return None
        current = rows.iloc[-1] if report_period is None else rows[rows['_end'] == pd.Timestamp(report_period)]
        if isinstance(current, pd.DataFrame):
            if len(current) != 1:
                return None
            current = current.iloc[0]
        base_end = (current['_end'] - pd.offsets.QuarterEnd(1)).normalize()
        period_type = current.get('period_type') if 'period_type' in rows.columns else None
        base = self._pick(rows, base_end, period_type)
        return self._relative_growth(float(current['value']), base)

    def calculate_industry_percentile(
        self,
        df: pd.DataFrame,
        metric_name: str,
        company_id: str,
        report_period: str
    ) -> Optional[float]:
        """
        计算行业分位数

        Args:
            df: 指标DataFrame
            metric_name: 指标名称
            company_id: 公司ID
            report_period: 报告期

        Returns:
            分位数（0-100）
        """
        # 获取同期所有公司的数据
        period_metrics = df[
            (df['metric_name'] == metric_name) &
            (df['period'] == report_period)
        ]

        if len(period_metrics) < 2:
            return None

        # 获取目标公司的值
        company_value = period_metrics[
            period_metrics['company_id'] == company_id
        ]['value'].values

        if len(company_value) == 0:
            return None

        company_value = company_value[0]

        # 计算分位数
        all_values = period_metrics['value'].values
        percentile = (all_values < company_value).sum() / len(all_values) * 100

        return round(percentile, 1)

    def get_metric_with_calculation(
        self,
        df: pd.DataFrame,
        metric_name: str,
        company_id: str,
        report_period: str
    ) -> Dict:
        """
        获取指标及其计算信息

        Args:
            df: 指标DataFrame
            metric_name: 指标名称
            company_id: 公司ID
            report_period: 报告期

        Returns:
            指标详情字典
        """
        # 获取基础数据
        metric_data = df[
            (df['company_id'] == company_id) &
            (df['metric_name'] == metric_name) &
            (df['period'] == report_period)
        ]

        if len(metric_data) == 0:
            return {
                'status': 'missing',
                'value': None,
                'reason': '数据缺失'
            }

        row = metric_data.iloc[0]

        # 构建结果
        result = {
            'status': 'available',
            'value': row['value'],
            'unit': row.get('unit', ''),
            'report_period': report_period,
            'source': {
                'document_id': row.get('source_document_id', ''),
                'page': row.get('source_page', '')
            },
            'calculation': {
                'formula': self._get_metric_formula(metric_name),
                'yoy_growth': self.calculate_yoy_growth(df, metric_name, company_id, report_period),
                'industry_percentile': self.calculate_industry_percentile(
                    df, metric_name, company_id, report_period
                )
            }
        }

        return result

    def _get_metric_formula(self, metric_name: str) -> str:
        """
        获取指标计算公式

        Args:
            metric_name: 指标名称

        Returns:
            公式说明
        """
        formulas = {
            '营业收入': '企业在一定时期内通过销售商品、提供劳务等获得的收入总额',
            '净利润': '营业收入 - 营业成本 - 费用 - 税金',
            '毛利率': '(营业收入 - 营业成本) / 营业收入 × 100%',
            '研发投入': '研发费用总额',
            '经营现金流': '经营活动产生的现金流量净额',
            '资产负债率': '负债总额 / 资产总额 × 100%'
        }

        return formulas.get(metric_name, '直接从财报提取')

    def handle_missing_data(
        self,
        df: pd.DataFrame,
        metric_name: str,
        company_id: str,
        report_period: str
    ) -> Dict:
        """
        处理缺失数据

        Args:
            df: 指标DataFrame
            metric_name: 指标名称
            company_id: 公司ID
            report_period: 报告期

        Returns:
            缺失处理结果
        """
        result = {
            'has_data': False,
            'reason': '',
            'alternatives': []
        }

        # 检查是否有数据
        metric_data = df[
            (df['company_id'] == company_id) &
            (df['metric_name'] == metric_name) &
            (df['period'] == report_period)
        ]

        if len(metric_data) > 0:
            result['has_data'] = True
            return result

        # 数据缺失，查找原因
        result['reason'] = '该公司该期间未披露此指标'

        # 查找相近期间的数据
        company_metrics = df[
            (df['company_id'] == company_id) &
            (df['metric_name'] == metric_name)
        ]

        if len(company_metrics) > 0:
            for _, row in company_metrics.iterrows():
                result['alternatives'].append({
                    'report_period': row['period'],
                    'value': row['value'],
                    'note': '其他报告期数据'
                })

        return result

    def detect_conflicts(
        self,
        df: pd.DataFrame,
        metric_name: str,
        company_id: str,
        report_period: str
    ) -> List[Dict]:
        """
        检测数据冲突

        Args:
            df: 指标DataFrame
            metric_name: 指标名称
            company_id: 公司ID
            report_period: 报告期

        Returns:
            冲突列表
        """
        conflicts = []

        # 检查是否有多个来源的数据
        metric_data = df[
            (df['company_id'] == company_id) &
            (df['metric_name'] == metric_name) &
            (df['period'] == report_period)
        ]

        if len(metric_data) > 1:
            # 检查值是否一致
            values = metric_data['value'].unique()
            if len(values) > 1:
                conflicts.append({
                    'type': 'value_mismatch',
                    'values': values.tolist(),
                    'sources': metric_data['source_document_id'].tolist()
                })

        return conflicts


if __name__ == "__main__":
    # 测试计算器
    calculator = MetricCalculator()

    try:
        df = calculator.load_metrics()
        print(f"已加载 {len(df)} 条指标")

        if len(df) > 0:
            # 测试计算
            sample = df.iloc[0]
            result = calculator.get_metric_with_calculation(
                df,
                sample['metric_name'],
                sample['company_id'],
                sample['report_period']
            )
            print(f"\n指标示例:")
            print(json.dumps(result, ensure_ascii=False, indent=2))

    except Exception as e:
        print(f"测试失败: {e}")
