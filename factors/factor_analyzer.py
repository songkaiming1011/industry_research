# factors/factor_analyzer.py
# 股票多因子选股策略 - 因子分析器

import pandas as pd
import numpy as np
from scipy import stats
from scipy.stats import spearmanr, pearsonr
import warnings
warnings.filterwarnings('ignore')


class FactorAnalyzer:
    """
    因子分析器

    功能：
    1. IC分析 (Information Coefficient)
    2. 分层回测
    3. 因子相关性分析
    4. 单调性检验
    """

    def __init__(self):
        print("[FactorAnalyzer] 因子分析器初始化完成")

    @staticmethod
    def calculate_ic(factor_values, future_returns, method='rank'):
        """
        计算信息系数 (IC)

        Parameters:
        -----------
        factor_values : pd.Series
            因子值
        future_returns : pd.Series
            未来期收益率
        method : str
            计算方法
            'rank': Rank IC (秩相关系数，更稳健)
            'pearson': Pearson相关系数

        Returns:
        --------
        float
            IC值 (-1到1)
        """
        # 移除NaN
        valid_idx = factor_values.notna() & future_returns.notna()
        factor = factor_values[valid_idx]
        returns = future_returns[valid_idx]

        if len(factor) < 3:
            return np.nan

        if method == 'rank':
            # Rank IC (秩相关系数)
            ic, _ = spearmanr(factor.rank(), returns.rank())
        else:
            # Pearson相关系数
            ic, _ = pearsonr(factor, returns)

        return ic

    @staticmethod
    def calculate_ic_series(factor_data, returns_data, periods=20, method='rank'):
        """
        计算IC时序

        Parameters:
        -----------
        factor_data : pd.DataFrame
            因子值矩阵 (dates x stocks)
        returns_data : pd.DataFrame
            收益率矩阵 (dates x stocks)
        periods : int
            回溯周期
        method : str
            IC计算方法

        Returns:
        --------
        pd.Series
            IC时序
        """
        ic_series = []
        dates = []

        for i in range(len(factor_data) - periods):
            factor = factor_data.iloc[i]
            future_return = returns_data.iloc[i + periods]

            ic = FactorAnalyzer.calculate_ic(factor, future_return, method)
            ic_series.append(ic)
            dates.append(factor_data.index[i])

        return pd.Series(ic_series, index=dates)

    @staticmethod
    def calculate_ic_stats(ic_series):
        """
        计算IC统计量

        Parameters:
        -----------
        ic_series : pd.Series
            IC时序

        Returns:
        --------
        dict
            包含mean, std, t_value, p_value等
        """
        ic_mean = ic_series.mean()
        ic_std = ic_series.std()

        # t统计量
        t_value = ic_mean / (ic_std / np.sqrt(len(ic_series)))
        p_value = 2 * (1 - stats.t.cdf(abs(t_value), len(ic_series) - 1))

        # ICIR (IC Information Ratio)
        icir = ic_mean / ic_std if ic_std > 0 else 0

        # 正比例
        pos_ratio = (ic_series > 0).sum() / len(ic_series)

        return {
            'ic_mean': ic_mean,
            'ic_std': ic_std,
            'ic_min': ic_series.min(),
            'ic_max': ic_series.max(),
            't_value': t_value,
            'p_value': p_value,
            'icir': icir,
            'positive_ratio': pos_ratio,
            'ic_count': len(ic_series)
        }

    @staticmethod
    def stratified_backtest(factor_values, future_returns, n_groups=5):
        """
        分层回测

        按因子值分层，计算各层的平均收益率

        Parameters:
        -----------
        factor_values : pd.Series
            因子值
        future_returns : pd.Series
            未来期收益率
        n_groups : int
            分组数（默认5分组）

        Returns:
        --------
        dict
            各分组的统计结果
        """
        # 移除NaN
        valid_idx = factor_values.notna() & future_returns.notna()
        factor = factor_values[valid_idx]
        returns = future_returns[valid_idx]

        # 分组
        groups = pd.qcut(factor, q=n_groups, duplicates='drop')

        # 计算各分组的平均收益
        group_returns = returns.groupby(groups).agg([
            'mean', 'std', 'count', 'min', 'max'
        ])

        # 多空收益（顶层-底层）
        top_group = groups.cat.categories[-1]
        bottom_group = groups.cat.categories[0]

        top_return = returns[groups == top_group].mean()
        bottom_return = returns[groups == bottom_group].mean()
        long_short_return = top_return - bottom_return

        return {
            'group_returns': group_returns,
            'top_return': top_return,
            'bottom_return': bottom_return,
            'long_short_return': long_short_return,
            'monotonic': long_short_return > 0
        }

    @staticmethod
    def factor_correlation(factor_data):
        """
        计算因子相关性矩阵

        Parameters:
        -----------
        factor_data : pd.DataFrame
            因子数据 (samples x factors)

        Returns:
        --------
        pd.DataFrame
            相关性矩阵
        """
        correlation = factor_data.corr(method='spearman')
        return correlation


if __name__ == '__main__':
    print("因子分析器模块测试\n" + "="*70)

    # 创建分析器
    analyzer = FactorAnalyzer()

    # 测试1: 计算单个IC
    print("\n测试1: 计算单个IC值")
    print("-"*70)

    np.random.seed(42)
    n = 100
    factor = pd.Series(np.random.randn(n), name='factor')
    future_returns = factor + np.random.randn(n) * 0.5  # 有相关性

    ic = FactorAnalyzer.calculate_ic(factor, future_returns, method='rank')
    print(f"Rank IC: {ic:.4f}")

    # 测试2: IC统计
    print("\n测试2: IC统计分析")
    print("-"*70)

    # 生成IC时序
    dates = pd.date_range('2023-01-01', periods=100)
    ic_series = pd.Series(
        np.random.randn(100) * 0.1 + 0.05,  # 均值0.05，标准差0.1
        index=dates
    )

    ic_stats = FactorAnalyzer.calculate_ic_stats(ic_series)
    print(f"IC均值: {ic_stats['ic_mean']:.4f}")
    print(f"IC标准差: {ic_stats['ic_std']:.4f}")
    print(f"ICIR: {ic_stats['icir']:.4f}")
    print(f"t值: {ic_stats['t_value']:.4f}")
    print(f"p值: {ic_stats['p_value']:.4f}")
    print(f"正IC比例: {ic_stats['positive_ratio']:.2%}")

    # 测试3: 分层回测
    print("\n测试3: 分层回测")
    print("-"*70)

    backtest_result = FactorAnalyzer.stratified_backtest(factor, future_returns, n_groups=5)
    print("\n各分组平均收益率:")
    print(backtest_result['group_returns']['mean'])
    print(f"\n多空收益: {backtest_result['long_short_return']:.4f}")
    print(f"单调性: {'满足' if backtest_result['monotonic'] else '不满足'}")

    # 测试4: 因子相关性
    print("\n测试4: 因子相关性分析")
    print("-"*70)

    factor_data = pd.DataFrame({
        'factor1': np.random.randn(100),
        'factor2': np.random.randn(100),
        'factor3': np.random.randn(100),
    })

    corr = FactorAnalyzer.factor_correlation(factor_data)
    print("\n因子相关性矩阵:")
    print(corr)

    print("\n" + "="*70)
    print("因子分析器测试完成！")
    print("="*70)
