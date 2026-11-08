# factors/momentum_factors.py
# 股票多因子选股策略 - 动量因子

import pandas as pd
import numpy as np


class MomentumFactors:
    """
    动量因子类

    动量因子基于价格趋势，认为过去表现好的股票未来仍会表现好

    包含因子：
    1. return_20d: 20日收益率（月度动量）
    2. return_60d: 60日收益率（季度动量）
    3. return_120d: 120日收益率（半年动量）
    4. return_250d: 250日收益率（年度动量）

    理论基础：
    - 动量效应（Jegadeesh & Titman, 1993）
    - 行为金融学：羊群效应、锚定效应
    - 趋势追踪策略
    """

    @staticmethod
    def calculate_return(prices, period=20):
        """
        计算指定周期的收益率

        Return = (当前价格 - N日前价格) / N日前价格

        Parameters:
        -----------
        prices : pd.Series or pd.DataFrame
            价格序列（收盘价）
        period : int
            回溯周期（交易日）

        Returns:
        --------
        pd.Series or pd.DataFrame
            收益率（小数形式）

        注意：
        - 需要按日期排序
        - 跳过停牌日
        """
        if isinstance(prices, pd.DataFrame):
            # 多只股票
            returns = prices.pct_change(periods=period)
        else:
            # 单只股票
            returns = prices.pct_change(periods=period)

        return returns

    @staticmethod
    def calculate_return_20d(prices):
        """
        计算20日收益率（月度动量）

        Parameters:
        -----------
        prices : pd.Series
            价格序列

        Returns:
        --------
        pd.Series
            20日收益率

        适用场景：
        - 短期动量
        - 捕捉市场热点
        """
        return MomentumFactors.calculate_return(prices, period=20)

    @staticmethod
    def calculate_return_60d(prices):
        """
        计算60日收益率（季度动量）

        Parameters:
        -----------
        prices : pd.Series
            价格序列

        Returns:
        --------
        pd.Series
            60日收益率

        适用场景：
        - 中期动量
        - 更稳定，噪音更少
        """
        return MomentumFactors.calculate_return(prices, period=60)

    @staticmethod
    def calculate_return_120d(prices):
        """
        计算120日收益率（半年动量）

        Parameters:
        -----------
        prices : pd.Series
            价格序列

        Returns:
        --------
        pd.Series
            120日收益率
        """
        return MomentumFactors.calculate_return(prices, period=120)

    @staticmethod
    def calculate_return_250d(prices):
        """
        计算250日收益率（年度动量）

        Parameters:
        -----------
        prices : pd.Series
            价格序列

        Returns:
        --------
        pd.Series
            250日收益率

        适用场景：
        - 长期趋势
        - 巴菲特指标的一部分
        """
        return MomentumFactors.calculate_return(prices, period=250)

    @staticmethod
    def calculate_momentum_reversal(prices, short_period=20, long_period=250):
        """
        计算动量反转因子

        动量反转 = 短期收益率 - 长期收益率

        Parameters:
        -----------
        prices : pd.Series
            价格序列
        short_period : int
            短期周期（默认20天）
        long_period : int
            长期周期（默认250天）

        Returns:
        --------
        pd.Series
            动量反转因子

        理论：
        - 短期反转效应（1个月内）
        - 长期动量效应（3-12个月）
        - 超长期反转效应（3-5年）
        """
        short_return = MomentumFactors.calculate_return(prices, period=short_period)
        long_return = MomentumFactors.calculate_return(prices, period=long_period)

        reversal = short_return - long_return

        return reversal

    @staticmethod
    def calculate_max_drawdown(prices, window=60):
        """
        计算最大回撤

        最大回撤 = (谷值 - 峰值) / 峰值

        Parameters:
        -----------
        prices : pd.Series
            价格序列
        window : int
            回溯窗口（默认60天）

        Returns:
        --------
        pd.Series
            最大回撤（负值）

        理论：
        - 衡量下行风险
        - 风险调整后的收益
        """
        # 计算滚动最大值（峰值）
        rolling_max = prices.rolling(window=window, min_periods=1).max()

        # 计算回撤
        drawdown = (prices - rolling_max) / rolling_max

        # 计算最大回撤
        max_dd = drawdown.rolling(window=window, min_periods=1).min()

        return max_dd

    @staticmethod
    def calculate_sharpe_ratio(returns, risk_free_rate=0.03, window=60):
        """
        计算夏普比率（滚动）

        Sharpe Ratio = (收益率 - 无风险利率) / 收益率标准差

        Parameters:
        -----------
        returns : pd.Series
            收益率序列
        risk_free_rate : float
            年化无风险利率（默认3%）
        window : int
            滚动窗口

        Returns:
        --------
        pd.Series
            夏普比率

        理论：
        - 风险调整后收益
        - 高夏普比率表示高风险调整后收益
        """
        # 日化无风险利率
        daily_rf = risk_free_rate / 252

        # 超额收益
        excess_return = returns - daily_rf

        # 滚动均值和标准差
        mean_return = excess_return.rolling(window=window).mean()
        std_return = returns.rolling(window=window).std()

        # 夏普比率
        sharpe = mean_return / std_return * np.sqrt(252)  # 年化

        return sharpe


if __name__ == '__main__':
    # 测试代码
    print("="*70)
    print("动量因子测试")
    print("="*70)

    # 模拟价格数据
    n = 300  # 300个交易日
    np.random.seed(42)

    # 生成带趋势的价格数据
    dates = pd.date_range('2023-01-01', periods=n, freq='D')
    trend = np.linspace(100, 150, n)
    noise = np.random.randn(n) * 5
    prices = pd.Series(trend + noise, index=dates, name='price')

    # 计算因子
    print("\n计算动量因子...")

    return_20d = MomentumFactors.calculate_return_20d(prices)
    print(f"\n20日收益率:")
    print(f"  均值: {return_20d.mean():.4f} ({return_20d.mean()*100:.2f}%)")
    print(f"  中位数: {return_20d.median():.4f}")
    print(f"  最新值: {return_20d.iloc[-1]:.4f} ({return_20d.iloc[-1]*100:.2f}%)")

    return_60d = MomentumFactors.calculate_return_60d(prices)
    print(f"\n60日收益率:")
    print(f"  均值: {return_60d.mean():.4f} ({return_60d.mean()*100:.2f}%)")
    print(f"  最新值: {return_60d.iloc[-1]:.4f} ({return_60d.iloc[-1]*100:.2f}%)")

    return_120d = MomentumFactors.calculate_return_120d(prices)
    print(f"\n120日收益率:")
    print(f"  均值: {return_120d.mean():.4f} ({return_120d.mean()*100:.2f}%)")
    print(f"  最新值: {return_120d.iloc[-1]:.4f} ({return_120d.iloc[-1]*100:.2f}%)")

    max_dd = MomentumFactors.calculate_max_drawdown(prices, window=60)
    print(f"\n最大回撤 (60日):")
    print(f"  均值: {max_dd.mean():.4f} ({max_dd.mean()*100:.2f}%)")
    print(f"  最小值: {max_dd.min():.4f} ({max_dd.min()*100:.2f}%)")
    print(f"  最新值: {max_dd.iloc[-1]:.4f} ({max_dd.iloc[-1]*100:.2f}%)")

    # 计算日收益率用于夏普比率
    daily_returns = prices.pct_change()
    sharpe = MomentumFactors.calculate_sharpe_ratio(daily_returns, window=60)
    print(f"\n夏普比率 (60日滚动):")
    print(f"  均值: {sharpe.mean():.4f}")
    print(f"  最新值: {sharpe.iloc[-1]:.4f}")

    print("\n" + "="*70)
    print("动量因子测试完成！")
    print("="*70)
