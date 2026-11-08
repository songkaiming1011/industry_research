# factors/growth_factors.py
# 股票多因子选股策略 - 成长因子

import pandas as pd
import numpy as np


class GrowthFactors:
    """
    成长因子类

    成长因子衡量企业的盈利增长能力，高成长企业往往有更好的投资回报

    包含因子：
    1. ROE: 净资产收益率
    2. revenue_growth: 营收增长率（同比）
    3. profit_growth: 净利润增长率（同比）
    4. gross_margin: 毛利率

    理论基础：
    - 成长股投资理论（彼得·林奇）
    - 高增长企业有更高的估值溢价
    - 盈利能力的持续改善是股价上涨的动力
    """

    @staticmethod
    def calculate_roe(net_profit, total_equity):
        """
        计算ROE（净资产收益率）

        ROE = 净利润 / 股东权益 × 100%

        Parameters:
        -----------
        net_profit : pd.Series
            净利润（归属母公司）
        total_equity : pd.Series
            股东权益（净资产）

        Returns:
        --------
        pd.Series
            ROE（百分比）

        理论：
        - 巴菲特最看重的指标之一
        - 衡量企业使用股东资本的效率
        - ROE>15%通常认为是优质企业
        """
        roe = (net_profit / total_equity) * 100

        # 过滤异常值
        roe = roe[(roe > -100) & (roe < 100)]

        return roe

    @staticmethod
    def calculate_roa(net_profit, total_assets):
        """
        计算ROA（总资产收益率）

        ROA = 净利润 / 总资产 × 100%

        Parameters:
        -----------
        net_profit : pd.Series
            净利润
        total_assets : pd.Series
            总资产

        Returns:
        --------
        pd.Series
            ROA（百分比）

        理论：
        - 衡量企业使用全部资产的效率
        - 不受杠杆影响，更能反映经营能力
        """
        roa = (net_profit / total_assets) * 100
        roa = roa[(roa > -50) & (roa < 50)]

        return roa

    @staticmethod
    def calculate_revenue_growth(revenue_current, revenue_last_year):
        """
        计算营收增长率（同比）

        增长率 = (当期营收 - 去年同期营收) / 去年同期营收 × 100%

        Parameters:
        -----------
        revenue_current : pd.Series
            当期营业收入
        revenue_last_year : pd.Series
            去年同期营业收入

        Returns:
        --------
        pd.Series
            营收增长率（百分比）

        理论：
        - 营收增长是企业成长的基础
        - 持续的营收增长往往伴随股价上涨
        """
        growth = ((revenue_current - revenue_last_year) / revenue_last_year) * 100

        # 过滤异常值
        growth = growth[(growth > -100) & (growth < 500)]

        return growth

    @staticmethod
    def calculate_profit_growth(profit_current, profit_last_year):
        """
        计算净利润增长率（同比）

        增长率 = (当期净利润 - 去年同期净利润) / 去年同期净利润 × 100%

        Parameters:
        -----------
        profit_current : pd.Series
            当期净利润
        profit_last_year : pd.Series
            去年同期净利润

        Returns:
        --------
        pd.Series
            净利润增长率（百分比）

        注意：
        - 基数效应：去年基数很小时增长率会很高
        - 需要结合多期数据判断趋势
        """
        # 处理分母为0的情况
        valid_idx = (profit_last_year != 0) & (profit_last_year.notna())

        growth = pd.Series(np.nan, index=profit_current.index)
        growth[valid_idx] = ((profit_current[valid_idx] - profit_last_year[valid_idx]) /
                             profit_last_year[valid_idx].abs()) * 100

        # 过滤异常值
        growth = growth[(growth > -100) & (growth < 1000)]

        return growth

    @staticmethod
    def calculate_gross_margin(gross_profit, revenue):
        """
        计算毛利率

        毛利率 = (营业收入 - 营业成本) / 营业收入 × 100%
               = 毛利润 / 营业收入 × 100%

        Parameters:
        -----------
        gross_profit : pd.Series
            毛利润
        revenue : pd.Series
            营业收入

        Returns:
        --------
        pd.Series
            毛利率（百分比）

        理论：
        - 反映产品的竞争力和定价权
        - 高毛利率意味着强大的护城河
        - 毛利率改善是盈利能力增强的信号
        """
        margin = (gross_profit / revenue) * 100

        # 过滤异常值
        margin = margin[(margin >= 0) & (margin <= 100)]

        return margin

    @staticmethod
    def calculate_roe_trend(roe_current, roe_last_year):
        """
        计算ROE变化趋势

        ROE趋势 = 当期ROE - 去年同期ROE

        Parameters:
        -----------
        roe_current : pd.Series
            当期ROE
        roe_last_year : pd.Series
            去年同期ROE

        Returns:
        --------
        pd.Series
            ROE变化值（正值表示改善）

        理论：
        - ROE持续改善的公司往往有更好表现
        - 杜邦分析：ROE = 净利率 × 总资产周转率 × 权益乘数
        """
        trend = roe_current - roe_last_year

        return trend


if __name__ == '__main__':
    # 测试代码
    print("="*70)
    print("成长因子测试")
    print("="*70)

    # 模拟数据
    n = 100
    np.random.seed(42)

    net_profit = pd.Series(np.random.uniform(1e7, 1e9, n), name='net_profit')
    total_equity = pd.Series(np.random.uniform(1e8, 1e10, n), name='equity')
    total_assets = pd.Series(np.random.uniform(1e9, 1e11, n), name='assets')
    revenue_curr = pd.Series(np.random.uniform(1e8, 1e10, n), name='revenue_curr')
    revenue_last = pd.Series(np.random.uniform(1e8, 1e10, n), name='revenue_last')
    profit_curr = pd.Series(np.random.uniform(1e7, 1e9, n), name='profit_curr')
    profit_last = pd.Series(np.random.uniform(1e7, 1e9, n), name='profit_last')
    gross_profit = pd.Series(np.random.uniform(1e7, 5e9, n), name='gross_profit')

    # 计算因子
    print("\n计算成长因子...")

    roe = GrowthFactors.calculate_roe(net_profit, total_equity)
    print(f"\nROE:")
    print(f"  均值: {roe.mean():.2f}%")
    print(f"  中位数: {roe.median():.2f}%")
    print(f"  范围: [{roe.min():.2f}%, {roe.max():.2f}%]")

    revenue_growth = GrowthFactors.calculate_revenue_growth(revenue_curr, revenue_last)
    print(f"\n营收增长率:")
    print(f"  均值: {revenue_growth.mean():.2f}%")
    print(f"  中位数: {revenue_growth.median():.2f}%")
    print(f"  正增长比例: {(revenue_growth > 0).sum() / len(revenue_growth) * 100:.1f}%")

    profit_growth = GrowthFactors.calculate_profit_growth(profit_curr, profit_last)
    print(f"\n净利润增长率:")
    print(f"  均值: {profit_growth.mean():.2f}%")
    print(f"  中位数: {profit_growth.median():.2f}%")
    print(f"  正增长比例: {(profit_growth > 0).sum() / len(profit_growth) * 100:.1f}%")

    gross_margin = GrowthFactors.calculate_gross_margin(gross_profit, revenue_curr)
    print(f"\n毛利率:")
    print(f"  均值: {gross_margin.mean():.2f}%")
    print(f"  中位数: {gross_margin.median():.2f}%")

    print("\n" + "="*70)
    print("成长因子测试完成！")
    print("="*70)
