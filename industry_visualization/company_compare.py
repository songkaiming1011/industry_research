"""
公司横向比较可视化
"""
import plotly.graph_objects as go
import pandas as pd
from typing import List


class CompanyCompareVisualizer:
    """公司比较可视化器"""

    def __init__(self, metrics_df: pd.DataFrame):
        """
        初始化

        Args:
            metrics_df: 财务指标DataFrame
        """
        self.metrics_df = metrics_df

    def create_comparison_table(
        self,
        company_ids: List[str],
        metrics: List[str],
        period: str
    ) -> go.Figure:
        """
        创建比较表

        Args:
            company_ids: 公司ID列表
            metrics: 指标列表
            period: 报告期

        Returns:
            Plotly表格对象
        """
        # 筛选数据
        data = self.metrics_df[
            (self.metrics_df['company_id'].isin(company_ids)) &
            (self.metrics_df['metric_name'].isin(metrics)) &
            (self.metrics_df['period'] == period)
        ]

        # 构建表格数据
        table_data = []
        for metric in metrics:
            row = [metric]
            for company in company_ids:
                value = data[
                    (data['company_id'] == company) &
                    (data['metric_name'] == metric)
                ]
                if len(value) > 0:
                    val = value.iloc[0]['value']
                    unit = value.iloc[0]['unit']
                    row.append(f"{val:.2f}{unit}")
                else:
                    row.append("—")
            table_data.append(row)

        fig = go.Figure(data=[go.Table(
            header=dict(
                values=['指标'] + company_ids,
                fill_color='#3498db',
                font=dict(color='white', size=12),
                align='left'
            ),
            cells=dict(
                values=list(zip(*table_data)),
                fill_color='#ecf0f1',
                align='left'
            )
        )])

        fig.update_layout(
            title=f"公司对比 ({period})",
            height=400
        )

        return fig

    def create_metrics_radar(
        self,
        company_ids: List[str],
        period: str
    ) -> go.Figure:
        """
        创建指标雷达图

        Args:
            company_ids: 公司ID列表
            period: 报告期

        Returns:
            Plotly雷达图
        """
        fig = go.Figure()

        # 获取所有指标
        metrics = self.metrics_df['metric_name'].unique()[:6]

        for company in company_ids:
            company_data = self.metrics_df[
                (self.metrics_df['company_id'] == company) &
                (self.metrics_df['period'] == period)
            ]

            # 每个指标在同一公司群内标准化；缺失为 None，不画成 0
            values = []
            for metric in metrics:
                metric_data = company_data[company_data['metric_name'] == metric]
                group = self.metrics_df[(self.metrics_df['period'] == period) &
                                        (self.metrics_df['company_id'].isin(company_ids)) &
                                        (self.metrics_df['metric_name'] == metric)]['value']
                if len(metric_data) == 0 or group.empty:
                    values.append(None)
                    continue
                low, high = group.min(), group.max()
                value = metric_data.iloc[0]['value']
                values.append(50.0 if high == low else (value - low) / (high - low) * 100)

            fig.add_trace(go.Scatterpolar(
                r=values + [values[0]],
                theta=list(metrics) + [metrics[0]],
                fill='toself',
                name=company
            ))

        fig.update_layout(
            polar=dict(radialaxis=dict(visible=True, range=[0, 100])),
            showlegend=True,
            title="指标对比雷达图",
            height=500
        )

        return fig


def score_radar(score_period):
    """V2 radar from research_scores output: dimensions standardized across the same company group.

    Missing dimensions are gaps (None), not zeros.
    """
    dimensions = list(score_period['weights'])
    fig = go.Figure()
    for company in score_period['companies']:
        values = [None if company['dimension_scores'][d] is None else float(company['dimension_scores'][d]) for d in dimensions]
        fig.add_trace(go.Scatterpolar(r=values + values[:1], theta=dimensions + dimensions[:1], name=company['company_id'],
                                      connectgaps=False, customdata=[company['effective_weight']] * (len(dimensions) + 1),
                                      hovertemplate='%{theta}: %{r}<br>有效权重 %{customdata}<extra>%{fullData.name}</extra>'))
    note = score_period['ranking_reason'] or '同公司群 min-max 标准化'
    fig.update_layout(polar=dict(radialaxis=dict(visible=True, range=[0, 100])), showlegend=True,
                      title=f"研究评分维度 ({score_period['period']}，{score_period['scope']})<br><sup>{note}；缺失维度留空，不计 0</sup>",
                      height=500)
    return fig


if __name__ == "__main__":
    print("公司比较可视化模块已加载")
