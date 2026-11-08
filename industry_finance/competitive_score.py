"""
竞争评分模块
计算公司竞争力评分
"""
from typing import Dict, List, Optional
import pandas as pd


class CompetitiveScore:
    """竞争评分器"""

    def __init__(self):
        """初始化评分器"""
        self.lower_is_better = {'资产负债率'}
        # 评分权重配置
        self.dimension_weights = {
            'profitability': 0.30,  # 盈利能力
            'growth': 0.25,         # 成长性
            'efficiency': 0.20,     # 运营效率
            'innovation': 0.15,     # 创新能力
            'stability': 0.10       # 财务稳定性
        }

        # 指标到维度的映射
        self.metric_to_dimension = {
            '净利润': 'profitability',
            '毛利率': 'profitability',
            '营业收入': 'growth',
            '净利润增长率': 'growth',
            '资产周转率': 'efficiency',
            '存货周转率': 'efficiency',
            '研发投入': 'innovation',
            '研发占比': 'innovation',
            '资产负债率': 'stability',
            '流动比率': 'stability'
        }

    def calculate_competitive_score(
        self,
        df: pd.DataFrame,
        company_id: str,
        report_period: str,
        peer_ids: List[str]
    ) -> Dict:
        """
        计算竞争力评分

        Args:
            df: 指标DataFrame
            company_id: 公司ID
            report_period: 报告期
            peer_ids: 同业ID列表

        Returns:
            评分结果
        """
        dimension_scores = {}

        # 计算各维度得分
        for dimension, weight in self.dimension_weights.items():
            score = self._calculate_dimension_score(
                df, company_id, report_period, peer_ids, dimension
            )
            dimension_scores[dimension] = score

        # 缺失维度不计 0 分：按有效权重重新归一
        available = {dim: s for dim, s in dimension_scores.items() if s['score'] is not None}
        effective_weight = sum(self.dimension_weights[dim] for dim in available)
        if effective_weight == 0:
            total_score = None
        else:
            total_score = sum(s['score'] * self.dimension_weights[dim] for dim, s in available.items()) / effective_weight * 100

        return {
            'company_id': company_id,
            'report_period': report_period,
            'total_score': None if total_score is None else round(total_score, 1),
            'effective_weight': round(effective_weight, 4),
            'dimension_scores': dimension_scores,
            'grade': None if total_score is None else self._get_grade(total_score)
        }

    def _calculate_dimension_score(
        self,
        df: pd.DataFrame,
        company_id: str,
        report_period: str,
        peer_ids: List[str],
        dimension: str
    ) -> Dict:
        """
        计算维度得分

        Args:
            df: 指标DataFrame
            company_id: 公司ID
            report_period: 报告期
            peer_ids: 同业ID列表
            dimension: 维度名称

        Returns:
            维度得分
        """
        # 获取该维度的指标
        dimension_metrics = [
            metric for metric, dim in self.metric_to_dimension.items()
            if dim == dimension
        ]

        if not dimension_metrics:
            return {
                'score': None,
                'metrics': [],
                'reason': '无可用指标'
            }

        # 计算各指标的分位数
        metric_scores = []

        for metric in dimension_metrics:
            # 获取公司数据
            company_data = df[
                (df['company_id'] == company_id) &
                (df['metric_name'] == metric) &
                (df['period'] == report_period)
            ]

            if len(company_data) == 0:
                continue

            company_value = company_data.iloc[0]['value']

            # 获取同业数据
            all_companies = [company_id] + peer_ids
            period_data = df[
                (df['company_id'].isin(all_companies)) &
                (df['metric_name'] == metric) &
                (df['period'] == report_period)
            ]

            if len(period_data) < 2:
                continue

            # 计算分位数；负向指标（如资产负债率）越低越好
            all_values = period_data['value'].values
            if metric in self.lower_is_better:
                percentile = (all_values > company_value).sum() / len(all_values)
            else:
                percentile = (all_values < company_value).sum() / len(all_values)

            metric_scores.append({
                'metric': metric,
                'value': company_value,
                'percentile': percentile,
                'score': percentile  # 分位数即为得分(0-1)
            })

        if not metric_scores:
            return {
                'score': None,
                'metrics': [],
                'reason': '数据不足'
            }

        # 维度得分为各指标平均
        avg_score = sum(m['score'] for m in metric_scores) / len(metric_scores)

        return {
            'score': round(avg_score, 3),
            'metrics': metric_scores,
            'metric_count': len(metric_scores)
        }

    def _get_grade(self, score: float) -> str:
        """
        获取评级

        Args:
            score: 分数(0-100)

        Returns:
            评级
        """
        if score >= 90:
            return "A+"
        elif score >= 80:
            return "A"
        elif score >= 70:
            return "B+"
        elif score >= 60:
            return "B"
        elif score >= 50:
            return "C+"
        elif score >= 40:
            return "C"
        else:
            return "D"

    def compare_scores(
        self,
        df: pd.DataFrame,
        company_ids: List[str],
        report_period: str
    ) -> pd.DataFrame:
        """
        比较多家公司的评分

        Args:
            df: 指标DataFrame
            company_ids: 公司ID列表
            report_period: 报告期

        Returns:
            评分比较表
        """
        scores = []

        for company_id in company_ids:
            # 其他公司作为同业
            peer_ids = [cid for cid in company_ids if cid != company_id]

            score_result = self.calculate_competitive_score(
                df, company_id, report_period, peer_ids
            )

            scores.append({
                'company_id': company_id,
                'total_score': score_result['total_score'],
                'grade': score_result['grade'],
                **{
                    f"{dim}_score": score_result['dimension_scores'][dim]['score']
                    for dim in self.dimension_weights.keys()
                }
            })

        scores_df = pd.DataFrame(scores)
        scores_df = scores_df.sort_values('total_score', ascending=False, na_position='last')

        return scores_df

    def get_score_breakdown(
        self,
        score_result: Dict
    ) -> List[Dict]:
        """
        获取评分明细

        Args:
            score_result: 评分结果

        Returns:
            明细列表
        """
        breakdown = []

        for dimension, weight in self.dimension_weights.items():
            dim_score = score_result['dimension_scores'][dimension]

            item = {
                'dimension': dimension,
                'weight': weight,
                'score': dim_score['score'],
                'weighted_score': None if dim_score['score'] is None else dim_score['score'] * weight * 100,
                'metrics': dim_score.get('metrics', [])
            }

            breakdown.append(item)

        return breakdown


SCORE_ENGINE_VERSION = 'research-score-v1'


def research_scores(calculator, config, *, company_ids, period, scope, currency):
    """V2 six-dimension score: min-max per indicator across the same company group.

    lower_is_better indicators are reversed; missing values are excluded (never 0)
    and reduce the effective weight. Below the configured coverage no total/rank.
    """
    from decimal import Decimal
    from industry_core.schemas import MetricRequest
    from .calculations import compare_companies

    catalog = calculator.catalog
    weights = {d['dimension']: Decimal(str(d['weight'])) for d in config['dimensions']}
    if sum(weights.values()) != 1:
        raise ValueError('Dimension weights must sum to 1')
    minimum_weight = Decimal(str(config['minimum_effective_weight']))
    indicator_rows, per_company = [], {c: {} for c in company_ids}
    for dimension in config['dimensions']:
        for indicator in dimension['indicators']:
            code = indicator['metric_code']
            request = MetricRequest(company_ids=tuple(company_ids), metric_code=code, period=period,
                                    scope=indicator.get('scope', scope), currency=currency)
            table = compare_companies(calculator, request, transform=indicator['transform'])
            values = {r['company_id']: Decimal(r['value']) for r in table['rows'] if r['status'] == 'computed'}
            direction = catalog.metric(code)['direction']
            normalized, note = {}, None
            if len(values) < 2:
                note = '可比公司少于 2 家，不标准化'
            else:
                low, high = min(values.values()), max(values.values())
                for company_id, value in values.items():
                    score = Decimal('0.5') if high == low else (value - low) / (high - low)
                    normalized[company_id] = 1 - score if direction == 'lower_is_better' else score
            indicator_rows.append({'dimension': dimension['dimension'], 'metric_code': code, 'transform': indicator['transform'],
                                   'direction': direction, 'scope': request.scope, 'note': note,
                                   'values': {c: (str(values[c]) if c in values else None) for c in company_ids},
                                   'normalized': {c: (str(normalized[c].quantize(Decimal('0.0001'))) if c in normalized else None) for c in company_ids},
                                   'statuses': {r['company_id']: {'status': r['status'], 'reason': r['reason']} for r in table['rows']},
                                   'inputs': {r['company_id']: r['inputs'] for r in table['rows']}})
            for company_id, score in normalized.items():
                per_company[company_id].setdefault(dimension['dimension'], []).append(score)
    companies = []
    for company_id in company_ids:
        dims = {d: sum(s) / len(s) for d, s in per_company[company_id].items()}
        effective = sum((weights[d] for d in dims), Decimal(0))
        total = None if effective == 0 else sum(dims[d] * weights[d] for d in dims) / effective * 100
        companies.append({'company_id': company_id, 'effective_weight': str(effective),
                          'coverage_ok': effective >= minimum_weight,
                          'dimension_scores': {d['dimension']: (str((dims[d['dimension']] * 100).quantize(Decimal('0.1'))) if d['dimension'] in dims else None) for d in config['dimensions']},
                          'missing_dimensions': [d['dimension'] for d in config['dimensions'] if d['dimension'] not in dims],
                          'total_score': None if total is None else str(total.quantize(Decimal('0.1')))})
    ranking, reason = None, None
    if len(company_ids) < config['minimum_companies']:
        reason = f'公司数少于 {config["minimum_companies"]}，不排名'
    elif not all(c['coverage_ok'] for c in companies):
        reason = '存在有效权重低于 {} 的公司，不给总排名'.format(config['minimum_effective_weight'])
    else:
        ordered = sorted(companies, key=lambda c: Decimal(c['total_score']), reverse=True)
        ranking = [{'rank': i + 1, 'company_id': c['company_id'], 'total_score': c['total_score']} for i, c in enumerate(ordered)]
    return {'score_engine_version': SCORE_ENGINE_VERSION, 'score_version': config['score_version'], 'period': period,
            'scope': scope, 'currency': currency, 'normalization': config['normalization'],
            'weights': {d: str(w) for d, w in weights.items()}, 'companies': companies, 'indicators': indicator_rows,
            'ranking': ranking, 'ranking_reason': reason,
            'disclaimer': '公司群内结构化研究评分，不代表投资评级或市场份额'}


if __name__ == "__main__":
    print("竞争评分模块已加载")
