# analysis/factor_test.py
# 股票多因子选股策略 - 因子有效性检验

import pandas as pd
import numpy as np
from scipy import stats
import matplotlib.pyplot as plt
import seaborn as sns


class FactorTest:
    """
    因子有效性检验类

    功能：
    1. IC分析 (Information Coefficient)
    2. 分层回测
    3. 因子相关性分析
    4. 单调性检验

    理论基础：
    - IC > 0.03 为有效因子
    - ICIR > 0.5 为较好因子
    - 分组收益单调性
    """

    def __init__(self):
        """初始化检验器"""
        print("[FactorTest] 因子检验器初始化完成")

    def calculate_ic(self, factor_values, returns, method='rank'):
        """
        计算IC (Information Coefficient)

        IC衡量因子值与未来收益的相关性

        Parameters:
        -----------
        factor_values : pd.Series
            因子值
        returns : pd.Series
            未来收益率（如下期收益）
        method : str
            'rank': Rank IC (Spearman相关系数，推荐)
            'normal': Normal IC (Pearson相关系数)

        Returns:
        --------
        float
            IC值 (-1 到 1)

        理论：
        - IC > 0.03: 有效因子
        - IC > 0.05: 较好因子
        - IC > 0.08: 优秀因子
        - Rank IC更稳健，不受极值影响
        """
        # 过滤缺失值
        valid_data = pd.DataFrame({
            'factor': factor_values,
            'return': returns
        }).dropna()

        if len(valid_data) < 10:
            return np.nan

        if method == 'rank':
            # Spearman 秩相关系数
            ic, p_value = stats.spearmanr(
                valid_data['factor'],
                valid_data['return']
            )
        elif method == 'normal':
            # Pearson 相关系数
            ic, p_value = stats.pearsonr(
                valid_data['factor'],
                valid_data['return']
            )
        else:
            raise ValueError("method必须是'rank'或'normal'")

        return ic

    def calculate_ic_series(self, factor_data, return_data, method='rank'):
        """
        计算IC时间序列

        Parameters:
        -----------
        factor_data : pd.DataFrame
            因子值矩阵 (日期 × 股票)
        return_data : pd.DataFrame
            收益率矩阵 (日期 × 股票)
        method : str
            'rank' 或 'normal'

        Returns:
        --------
        pd.Series
            IC时间序列

        用于：
        - 观察IC稳定性
        - 计算ICIR
        - 判断因子衰减
        """
        ic_series = []
        dates = []

        for date in factor_data.index:
            if date in return_data.index:
                factor_values = factor_data.loc[date]
                returns = return_data.loc[date]

                ic = self.calculate_ic(factor_values, returns, method=method)
                ic_series.append(ic)
                dates.append(date)

        return pd.Series(ic_series, index=dates, name='IC')

    def calculate_icir(self, ic_series):
        """
        计算ICIR (IC Information Ratio)

        ICIR = IC均值 / IC标准差

        Parameters:
        -----------
        ic_series : pd.Series
            IC时间序列

        Returns:
        --------
        float
            ICIR值

        理论：
        - ICIR衡量IC的稳定性
        - ICIR > 0.5: 较好因子
        - ICIR > 1.0: 优秀因子
        - 类比夏普比率
        """
        ic_mean = ic_series.mean()
        ic_std = ic_series.std()

        if ic_std == 0:
            return np.nan

        icir = ic_mean / ic_std

        return icir

    def layered_backtest(self, factor_values, returns, n_groups=5):
        """
        分层回测

        将股票按因子值分为N组，比较各组收益

        Parameters:
        -----------
        factor_values : pd.Series
            因子值
        returns : pd.Series
            未来收益率
        n_groups : int
            分组数量（默认5组）

        Returns:
        --------
        dict
            包含各组收益、多空收益等信息

        理论：
        - 第1组（最小因子值）vs 第5组（最大因子值）
        - 多空收益 = 第5组 - 第1组
        - 单调性：组间收益递增
        """
        # 合并数据并过滤缺失值
        data = pd.DataFrame({
            'factor': factor_values,
            'return': returns
        }).dropna()

        if len(data) < n_groups * 2:
            return None

        # 按因子值分组
        data['group'] = pd.qcut(
            data['factor'],
            q=n_groups,
            labels=False,
            duplicates='drop'
        ) + 1  # 从1开始编号

        # 计算各组平均收益
        group_returns = data.groupby('group')['return'].mean()

        # 多空收益（做多最高组，做空最低组）
        if n_groups in group_returns.index and 1 in group_returns.index:
            long_short = group_returns.loc[n_groups] - group_returns.loc[1]
        else:
            long_short = np.nan

        # 单调性检验（是否递增）
        is_monotonic = self._check_monotonicity(group_returns)

        result = {
            'group_returns': group_returns,
            'long_short': long_short,
            'is_monotonic': is_monotonic,
            'n_samples': len(data)
        }

        return result

    def _check_monotonicity(self, group_returns):
        """
        检验单调性

        理想情况：组1 < 组2 < 组3 < 组4 < 组5
        """
        # 计算相邻组的差值
        diffs = group_returns.diff().dropna()

        # 如果所有差值都>0，则严格递增
        strict_monotonic = (diffs > 0).all()

        # 如果大部分差值>0，则大致递增
        mostly_monotonic = (diffs > 0).sum() / len(diffs) >= 0.6

        return {
            'strict': strict_monotonic,
            'mostly': mostly_monotonic,
            'ratio': (diffs > 0).sum() / len(diffs) if len(diffs) > 0 else 0
        }

    def batch_layered_backtest(self, factor_data, return_data, n_groups=5):
        """
        批量分层回测（多期）

        Parameters:
        -----------
        factor_data : pd.DataFrame
            因子值矩阵 (日期 × 股票)
        return_data : pd.DataFrame
            收益率矩阵 (日期 × 股票)
        n_groups : int
            分组数量

        Returns:
        --------
        dict
            包含各期回测结果的汇总
        """
        all_results = []

        for date in factor_data.index:
            if date in return_data.index:
                factor_values = factor_data.loc[date]
                returns = return_data.loc[date]

                result = self.layered_backtest(factor_values, returns, n_groups)
                if result:
                    result['date'] = date
                    all_results.append(result)

        # 汇总统计
        long_short_returns = [r['long_short'] for r in all_results if not pd.isna(r['long_short'])]

        summary = {
            'n_periods': len(all_results),
            'avg_long_short': np.mean(long_short_returns) if long_short_returns else np.nan,
            'std_long_short': np.std(long_short_returns) if long_short_returns else np.nan,
            'win_rate': sum([x > 0 for x in long_short_returns]) / len(long_short_returns) if long_short_returns else 0,
            't_stat': None
        }

        # t检验：多空收益是否显著不为0
        if long_short_returns and len(long_short_returns) > 1:
            t_stat, p_value = stats.ttest_1samp(long_short_returns, 0)
            summary['t_stat'] = t_stat
            summary['p_value'] = p_value

        return summary, all_results

    def calculate_factor_correlation(self, factor_data_dict):
        """
        计算因子相关性矩阵

        Parameters:
        -----------
        factor_data_dict : dict
            因子字典 {因子名: pd.Series/pd.DataFrame}

        Returns:
        --------
        pd.DataFrame
            相关性矩阵

        用途：
        - 发现高度相关的因子
        - 因子去重
        - 因子正交化
        """
        # 整理数据
        factor_df = pd.DataFrame(factor_data_dict)

        # 计算Spearman相关系数（更稳健）
        corr_matrix = factor_df.corr(method='spearman')

        return corr_matrix

    def factor_summary(self, factor_values, returns, factor_name='Factor'):
        """
        因子完整评估报告

        Parameters:
        -----------
        factor_values : pd.Series
            因子值
        returns : pd.Series
            收益率
        factor_name : str
            因子名称

        Returns:
        --------
        dict
            完整评估指标
        """
        print(f"\n[FactorTest] 评估因子: {factor_name}")
        print("-" * 60)

        # 1. IC分析
        rank_ic = self.calculate_ic(factor_values, returns, method='rank')
        normal_ic = self.calculate_ic(factor_values, returns, method='normal')

        print(f"Rank IC: {rank_ic:.4f}")
        print(f"Normal IC: {normal_ic:.4f}")

        # 2. 分层回测
        backtest_result = self.layered_backtest(factor_values, returns, n_groups=5)

        if backtest_result:
            print(f"\n分层回测 (5组):")
            for group, ret in backtest_result['group_returns'].items():
                print(f"  组{group}: {ret:.4f} ({ret*100:.2f}%)")

            print(f"\n多空收益: {backtest_result['long_short']:.4f} ({backtest_result['long_short']*100:.2f}%)")
            print(f"单调性: {'是' if backtest_result['is_monotonic']['strict'] else '否'}")

        summary = {
            'factor_name': factor_name,
            'rank_ic': rank_ic,
            'normal_ic': normal_ic,
            'long_short': backtest_result['long_short'] if backtest_result else np.nan,
            'monotonic': backtest_result['is_monotonic']['strict'] if backtest_result else False
        }

        return summary


if __name__ == '__main__':
    # 测试代码
    print("="*70)
    print("因子有效性检验测试")
    print("="*70)

    np.random.seed(42)

    # 模拟数据：100只股票，50个交易日
    n_stocks = 100
    n_days = 50

    # 生成因子值（带有一定预测能力）
    factor_matrix = pd.DataFrame(
        np.random.randn(n_days, n_stocks),
        columns=[f'stock_{i}' for i in range(n_stocks)],
        index=pd.date_range('2023-01-01', periods=n_days, freq='D')
    )

    # 生成收益率（与因子正相关）
    return_matrix = pd.DataFrame(
        factor_matrix.values * 0.02 + np.random.randn(n_days, n_stocks) * 0.03,
        columns=factor_matrix.columns,
        index=factor_matrix.index
    )

    # 创建检验器
    tester = FactorTest()

    # 测试1: IC分析
    print("\n测试1: IC分析")
    print("-"*70)

    # 取某一天的数据
    sample_date = factor_matrix.index[10]
    sample_factor = factor_matrix.loc[sample_date]
    sample_return = return_matrix.loc[sample_date]

    rank_ic = tester.calculate_ic(sample_factor, sample_return, method='rank')
    normal_ic = tester.calculate_ic(sample_factor, sample_return, method='normal')

    print(f"Rank IC: {rank_ic:.4f}")
    print(f"Normal IC: {normal_ic:.4f}")

    # 测试2: IC时间序列
    print("\n测试2: IC时间序列")
    print("-"*70)

    ic_series = tester.calculate_ic_series(factor_matrix, return_matrix)
    icir = tester.calculate_icir(ic_series)

    print(f"IC均值: {ic_series.mean():.4f}")
    print(f"IC标准差: {ic_series.std():.4f}")
    print(f"ICIR: {icir:.4f}")
    print(f"IC>0的比例: {(ic_series > 0).sum() / len(ic_series) * 100:.1f}%")

    # 测试3: 分层回测
    print("\n测试3: 分层回测")
    print("-"*70)

    backtest_result = tester.layered_backtest(sample_factor, sample_return, n_groups=5)

    if backtest_result:
        print(f"各组收益:")
        for group, ret in backtest_result['group_returns'].items():
            print(f"  组{group}: {ret:.4f} ({ret*100:.2f}%)")

        print(f"\n多空收益: {backtest_result['long_short']:.4f} ({backtest_result['long_short']*100:.2f}%)")
        print(f"严格单调性: {'是' if backtest_result['is_monotonic']['strict'] else '否'}")
        print(f"大致单调性: {'是' if backtest_result['is_monotonic']['mostly'] else '否'}")

    # 测试4: 批量分层回测
    print("\n测试4: 批量分层回测")
    print("-"*70)

    summary, all_results = tester.batch_layered_backtest(
        factor_matrix.iloc[:20],  # 取前20期
        return_matrix.iloc[:20],
        n_groups=5
    )

    print(f"测试期数: {summary['n_periods']}")
    print(f"平均多空收益: {summary['avg_long_short']:.4f} ({summary['avg_long_short']*100:.2f}%)")
    print(f"多空收益标准差: {summary['std_long_short']:.4f}")
    print(f"胜率: {summary['win_rate']*100:.1f}%")
    if summary['t_stat']:
        print(f"t统计量: {summary['t_stat']:.4f}")
        print(f"p值: {summary['p_value']:.4f}")

    # 测试5: 因子相关性
    print("\n测试5: 因子相关性")
    print("-"*70)

    # 创建3个因子
    factor1 = factor_matrix.iloc[0]
    factor2 = factor_matrix.iloc[0] * 0.8 + np.random.randn(n_stocks) * 0.2  # 与factor1高度相关
    factor3 = pd.Series(np.random.randn(n_stocks), index=factor1.index)  # 独立因子

    factor_dict = {
        'Factor1': factor1,
        'Factor2': factor2,
        'Factor3': factor3
    }

    corr_matrix = tester.calculate_factor_correlation(factor_dict)
    print("\n因子相关性矩阵:")
    print(corr_matrix)

    print("\n" + "="*70)
    print("因子有效性检验测试完成！")
    print("="*70)
