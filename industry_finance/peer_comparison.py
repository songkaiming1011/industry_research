"""
同业比较模块
实现公司间横向比较
"""
from typing import Dict, List, Optional
import pandas as pd
from pathlib import Path
import json


class PeerComparison:
    """同业比较器"""

    def __init__(self, metric_calculator):
        """
        初始化比较器

        Args:
            metric_calculator: 指标计算器实例
        """
        self.calculator = metric_calculator

    def create_comparison_table(
        self,
        df: pd.DataFrame,
        metric_names: List[str],
        company_ids: List[str],
        report_period: str
    ) -> pd.DataFrame:
        """
        创建公司横向比较表

        Args:
            df: 指标DataFrame
            metric_names: 指标名称列表
            company_ids: 公司ID列表
            report_period: 报告期

        Returns:
            比较表DataFrame
        """
        comparison_data = []

        for metric_name in metric_names:
            row = {'指标': metric_name}

            for company_id in company_ids:
                # 获取指标值
                metric_data = df[
                    (df['company_id'] == company_id) &
                    (df['metric_name'] == metric_name) &
                    (df['period'] == report_period)
                ]

                if len(metric_data) > 0:
                    value = metric_data.iloc[0]['value']
                    unit = metric_data.iloc[0].get('unit', '')

                    # 计算同比
                    yoy = self.calculator.calculate_yoy_growth(
                        df, metric_name, company_id, report_period
                    )

                    # 格式化显示
                    if yoy is not None:
                        row[company_id] = f"{value:.2f} ({yoy:+.1f}%)"
                    else:
                        row[company_id] = f"{value:.2f}"
                else:
                    row[company_id] = "—"

            comparison_data.append(row)

        comparison_df = pd.DataFrame(comparison_data)
        return comparison_df

    def calculate_relative_performance(
        self,
        df: pd.DataFrame,
        metric_name: str,
        company_id: str,
        peer_ids: List[str],
        report_period: str
    ) -> Dict:
        """
        计算相对同业表现

        Args:
            df: 指标DataFrame
            metric_name: 指标名称
            company_id: 目标公司ID
            peer_ids: 同业公司ID列表
            report_period: 报告期

        Returns:
            相对表现分析
        """
        # 获取目标公司数据
        target_data = df[
            (df['company_id'] == company_id) &
            (df['metric_name'] == metric_name) &
            (df['period'] == report_period)
        ]

        if len(target_data) == 0:
            return {
                'status': 'missing',
                'reason': '目标公司数据缺失'
            }

        target_value = target_data.iloc[0]['value']

        # 获取同业数据
        peer_values = []
        for peer_id in peer_ids:
            peer_data = df[
                (df['company_id'] == peer_id) &
                (df['metric_name'] == metric_name) &
                (df['period'] == report_period)
            ]

            if len(peer_data) > 0:
                peer_values.append({
                    'company_id': peer_id,
                    'value': peer_data.iloc[0]['value']
                })

        if not peer_values:
            return {
                'status': 'no_peers',
                'reason': '同业数据不足'
            }

        # 计算统计
        values = [p['value'] for p in peer_values]
        peer_mean = sum(values) / len(values)
        peer_max = max(values)
        peer_min = min(values)

        # 相对位置
        if metric_name in {'资产负债率'}:
            better_count = sum(1 for v in values if target_value < v)
        else:
            better_count = sum(1 for v in values if target_value > v)
        # 名次 1 为最优：排在目标前面的是严格优于目标的同业
        if metric_name in {'资产负债率'}:
            ahead = sum(1 for v in values if v < target_value)
        else:
            ahead = sum(1 for v in values if v > target_value)
        rank = ahead + 1
        percentile = (better_count / len(values)) * 100

        return {
            'status': 'available',
            'target_value': target_value,
            'peer_statistics': {
                'count': len(values),
                'mean': peer_mean,
                'max': peer_max,
                'min': peer_min
            },
            'relative_position': {
                'rank': rank,
                'total': len(values) + 1,
                'percentile': round(percentile, 1),
                'vs_mean': round(((target_value - peer_mean) / peer_mean) * 100, 1) if peer_mean > 0 else None
            }
        }

    def identify_strengths_weaknesses(
        self,
        df: pd.DataFrame,
        company_id: str,
        peer_ids: List[str],
        report_period: str,
        metrics: List[str]
    ) -> Dict:
        """
        识别公司的优势和劣势指标

        Args:
            df: 指标DataFrame
            company_id: 公司ID
            peer_ids: 同业ID列表
            report_period: 报告期
            metrics: 指标列表

        Returns:
            优劣势分析
        """
        strengths = []
        weaknesses = []
        neutral = []

        for metric_name in metrics:
            perf = self.calculate_relative_performance(
                df, metric_name, company_id, peer_ids, report_period
            )

            if perf['status'] != 'available':
                continue

            percentile = perf['relative_position']['percentile']

            if percentile >= 75:
                strengths.append({
                    'metric': metric_name,
                    'percentile': percentile,
                    'rank': perf['relative_position']['rank']
                })
            elif percentile <= 25:
                weaknesses.append({
                    'metric': metric_name,
                    'percentile': percentile,
                    'rank': perf['relative_position']['rank']
                })
            else:
                neutral.append({
                    'metric': metric_name,
                    'percentile': percentile
                })

        return {
            'strengths': sorted(strengths, key=lambda x: x['percentile'], reverse=True),
            'weaknesses': sorted(weaknesses, key=lambda x: x['percentile']),
            'neutral': neutral
        }

    def generate_comparison_summary(
        self,
        df: pd.DataFrame,
        company_id: str,
        peer_ids: List[str],
        report_period: str
    ) -> Dict:
        """
        生成比较摘要

        Args:
            df: 指标DataFrame
            company_id: 公司ID
            peer_ids: 同业ID列表
            report_period: 报告期

        Returns:
            比较摘要
        """
        # 获取所有指标
        all_metrics = df['metric_name'].unique().tolist()

        # 识别优劣势
        analysis = self.identify_strengths_weaknesses(
            df, company_id, peer_ids, report_period, all_metrics
        )

        # 构建摘要
        summary = {
            'company_id': company_id,
            'report_period': report_period,
            'peer_count': len(peer_ids),
            'metrics_analyzed': len(all_metrics),
            'analysis': analysis,
            'overall_assessment': self._assess_overall(analysis)
        }

        return summary

    def _assess_overall(self, analysis: Dict) -> str:
        """
        综合评估

        Args:
            analysis: 优劣势分析

        Returns:
            评估结论
        """
        strength_count = len(analysis['strengths'])
        weakness_count = len(analysis['weaknesses'])

        if strength_count > weakness_count * 2:
            return "整体表现优于同业"
        elif weakness_count > strength_count * 2:
            return "整体表现弱于同业"
        else:
            return "整体表现与同业持平"


if __name__ == "__main__":
    print("同业比较模块已加载")
