# factors/quality_factors.py
# 股票多因子选股策略 - 质量因子

import pandas as pd
import numpy as np


class QualityFactors:
    """
    质量因子类

    质量因子衡量企业的财务质量和经营稳定性

    包含因子：
    1. roa: 总资产收益率
    2. debt_to_asset: 资产负债率（越低越好）
    3. current_ratio: 流动比率（流动资产/流动负债）
    4. profit_margin: 净利率

    理论基础：
    - 质量投资理论（高质量公司长期表现更好）
    - 巴菲特的"护城河"理论
    - 财务安全边际
    """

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
        - 不受杠杆影响
        - ROA>5%通常认为良好
        """
        roa = (net_profit / total_assets) * 100

        # 过滤异常值
        roa = roa[(roa > -50) & (roa < 50)]

        return roa

    @staticmethod
    def calculate_debt_to_asset(total_debt, total_assets):
        """
        计算资产负债率

        资产负债率 = 总负债 / 总资产 × 100%

        Parameters:
        -----------
        total_debt : pd.Series
            总负债
        total_assets : pd.Series
            总资产

        Returns:
        --------
        pd.Series
            资产负债率（百分比）

        理论：
        - 衡量企业负债水平
        - 比率越低，财务越稳健
        - <50%较安全，>70%需警惕
        """
        ratio = (total_debt / total_assets) * 100

        # 过滤异常值
        ratio = ratio[(ratio >= 0) & (ratio <= 100)]

        return ratio

    @staticmethod
    def calculate_current_ratio(current_assets, current_liabilities):
        """
        计算流动比率

        流动比率 = 流动资产 / 流动负债

        Parameters:
        -----------
        current_assets : pd.Series
            流动资产
        current_liabilities : pd.Series
            流动负债

        Returns:
        --------
        pd.Series
            流动比率

        理论：
        - 衡量短期偿债能力
        - >2 较好，1-2 正常，<1 可能有流动性风险
        - 不同行业标准不同
        """
        ratio = current_assets / current_liabilities

        # 过滤异常值
        ratio = ratio[(ratio > 0) & (ratio < 10)]

        return ratio

    @staticmethod
    def calculate_quick_ratio(current_assets, inventory, current_liabilities):
        """
        计算速动比率

        速动比率 = (流动资产 - 存货) / 流动负债

        Parameters:
        -----------
        current_assets : pd.Series
            流动资产
        inventory : pd.Series
            存货
        current_liabilities : pd.Series
            流动负债

        Returns:
        --------
        pd.Series
            速动比率

        理论：
        - 比流动比率更严格
        - 排除了变现能力较差的存货
        - >1 较安全
        """
        ratio = (current_assets - inventory) / current_liabilities

        ratio = ratio[(ratio > 0) & (ratio < 10)]

        return ratio

    @staticmethod
    def calculate_profit_margin(net_profit, revenue):
        """
        计算净利率

        净利率 = 净利润 / 营业收入 × 100%

        Parameters:
        -----------
        net_profit : pd.Series
            净利润
        revenue : pd.Series
            营业收入

        Returns:
        --------
        pd.Series
            净利率（百分比）

        理论：
        - 衡量盈利能力
        - 高净利率意味着强大的成本控制能力
        - 不同行业差异很大
        """
        margin = (net_profit / revenue) * 100

        # 过滤异常值
        margin = margin[(margin > -100) & (margin < 100)]

        return margin

    @staticmethod
    def calculate_asset_turnover(revenue, total_assets):
        """
        计算总资产周转率

        总资产周转率 = 营业收入 / 总资产

        Parameters:
        -----------
        revenue : pd.Series
            营业收入
        total_assets : pd.Series
            总资产

        Returns:
        --------
        pd.Series
            总资产周转率

        理论：
        - 衡量资产使用效率
        - 越高越好（轻资产模式）
        - 杜邦分析的一部分
        """
        turnover = revenue / total_assets

        turnover = turnover[(turnover > 0) & (turnover < 10)]

        return turnover

    @staticmethod
    def calculate_interest_coverage(ebit, interest_expense):
        """
        计算利息保障倍数

        利息保障倍数 = EBIT / 利息费用

        Parameters:
        -----------
        ebit : pd.Series
            息税前利润
        interest_expense : pd.Series
            利息费用

        Returns:
        --------
        pd.Series
            利息保障倍数

        理论：
        - 衡量偿还利息的能力
        - >3 较安全
        - <1.5 有违约风险
        """
        # 处理分母为0的情况
        valid_idx = (interest_expense > 0) & (interest_expense.notna())

        coverage = pd.Series(np.nan, index=ebit.index)
        coverage[valid_idx] = ebit[valid_idx] / interest_expense[valid_idx]

        # 过滤异常值
        coverage = coverage[(coverage > -10) & (coverage < 100)]

        return coverage

    @staticmethod
    def calculate_piotroski_score(roe, roa, operating_cash_flow,
                                  debt_to_asset, current_ratio,
                                  net_profit, revenue):
        """
        计算Piotroski F-Score（简化版）

        F-Score是9个财务指标的综合评分（0-9分）
        分数越高，财务质量越好

        Parameters:
        -----------
        roe : pd.Series
            净资产收益率
        roa : pd.Series
            总资产收益率
        operating_cash_flow : pd.Series
            经营现金流
        debt_to_asset : pd.Series
            资产负债率
        current_ratio : pd.Series
            流动比率
        net_profit : pd.Series
            净利润
        revenue : pd.Series
            营业收入

        Returns:
        --------
        pd.Series
            Piotroski F-Score (0-9)

        理论：
        - 价值投资大师Piotroski提出
        - >7分为高质量，<3分为低质量
        - 适合筛选低估值但高质量的股票
        """
        score = pd.Series(0, index=roe.index)

        # 1. ROA > 0
        score += (roa > 0).astype(int)

        # 2. 经营现金流 > 0
        score += (operating_cash_flow > 0).astype(int)

        # 3. ROA改善（这里简化为ROA>5%）
        score += (roa > 5).astype(int)

        # 4. 资产负债率下降（这里简化为<60%）
        score += (debt_to_asset < 60).astype(int)

        # 5. 流动比率改善（这里简化为>1.5）
        score += (current_ratio > 1.5).astype(int)

        # 6. 净利润 > 0
        score += (net_profit > 0).astype(int)

        # 7. ROE > 0
        score += (roe > 0).astype(int)

        return score


if __name__ == '__main__':
    # 测试代码
    print("="*70)
    print("质量因子测试")
    print("="*70)

    # 模拟数据
    n = 100
    np.random.seed(42)

    net_profit = pd.Series(np.random.uniform(1e7, 1e9, n), name='net_profit')
    total_assets = pd.Series(np.random.uniform(1e9, 1e11, n), name='assets')
    total_debt = pd.Series(np.random.uniform(1e8, 5e10, n), name='debt')
    current_assets = pd.Series(np.random.uniform(1e8, 5e10, n), name='current_assets')
    current_liabilities = pd.Series(np.random.uniform(1e7, 3e10, n), name='current_liab')
    revenue = pd.Series(np.random.uniform(1e8, 1e10, n), name='revenue')
    total_equity = pd.Series(np.random.uniform(1e8, 1e10, n), name='equity')

    # 计算因子
    print("\n计算质量因子...")

    roa = QualityFactors.calculate_roa(net_profit, total_assets)
    print(f"\nROA:")
    print(f"  均值: {roa.mean():.2f}%")
    print(f"  中位数: {roa.median():.2f}%")
    print(f"  优秀比例(>5%): {(roa > 5).sum() / len(roa) * 100:.1f}%")

    debt_ratio = QualityFactors.calculate_debt_to_asset(total_debt, total_assets)
    print(f"\n资产负债率:")
    print(f"  均值: {debt_ratio.mean():.2f}%")
    print(f"  中位数: {debt_ratio.median():.2f}%")
    print(f"  安全比例(<50%): {(debt_ratio < 50).sum() / len(debt_ratio) * 100:.1f}%")

    current_ratio = QualityFactors.calculate_current_ratio(current_assets, current_liabilities)
    print(f"\n流动比率:")
    print(f"  均值: {current_ratio.mean():.2f}")
    print(f"  中位数: {current_ratio.median():.2f}")
    print(f"  优秀比例(>2): {(current_ratio > 2).sum() / len(current_ratio) * 100:.1f}%")

    profit_margin = QualityFactors.calculate_profit_margin(net_profit, revenue)
    print(f"\n净利率:")
    print(f"  均值: {profit_margin.mean():.2f}%")
    print(f"  中位数: {profit_margin.median():.2f}%")

    # 计算Piotroski F-Score
    roe = (net_profit / total_equity) * 100
    operating_cf = pd.Series(np.random.uniform(1e7, 1e9, n), name='cf')

    f_score = QualityFactors.calculate_piotroski_score(
        roe, roa, operating_cf, debt_ratio, current_ratio,
        net_profit, revenue
    )
    print(f"\nPiotroski F-Score:")
    print(f"  均值: {f_score.mean():.2f}")
    print(f"  中位数: {f_score.median():.0f}")
    print(f"  高质量比例(>=7): {(f_score >= 7).sum() / len(f_score) * 100:.1f}%")
    print(f"  低质量比例(<=3): {(f_score <= 3).sum() / len(f_score) * 100:.1f}%")

    print("\n" + "="*70)
    print("质量因子测试完成！")
    print("="*70)
