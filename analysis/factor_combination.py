# analysis/factor_combination.py
# 股票多因子选股策略 - 因子合成

import pandas as pd
import numpy as np
from scipy import stats


class FactorCombination:
    """
    因子合成类

    功能：
    1. 因子筛选（基于IC、ICIR）
    2. 等权合成
    3. IC加权合成
    4. 最优化加权（可选）

    理论基础：
    - 多因子合成可以降低单因子风险
    - IC加权赋予预测能力强的因子更高权重
    - 因子去重避免冗余信息
    """

    def __init__(self):
        """初始化因子合成器"""
        print("[FactorCombination] 因子合成器初始化完成")

    def select_factors(self, factor_ic_dict, ic_threshold=0.02, icir_threshold=0.5):
        """
        因子筛选

        根据IC和ICIR筛选有效因子

        Parameters:
        -----------
        factor_ic_dict : dict
            因子IC统计字典 {因子名: {'ic_mean': x, 'ic_std': y, 'icir': z}}
        ic_threshold : float
            IC均值阈值（默认0.02）
        icir_threshold : float
            ICIR阈值（默认0.5）

        Returns:
        --------
        list
            通过筛选的因子名列表

        筛选标准：
        - IC均值 > ic_threshold
        - ICIR > icir_threshold
        - IC均值为正
        """
        selected_factors = []

        print(f"\n[FactorCombination] 因子筛选中...")
        print(f"  筛选标准: IC > {ic_threshold}, ICIR > {icir_threshold}")

        for factor_name, ic_stats in factor_ic_dict.items():
            ic_mean = ic_stats.get('ic_mean', 0)
            icir = ic_stats.get('icir', 0)

            # 判断是否通过筛选
            if ic_mean > ic_threshold and icir > icir_threshold:
                selected_factors.append(factor_name)
                print(f"  [OK] {factor_name}: IC={ic_mean:.4f}, ICIR={icir:.4f}")
            else:
                print(f"  [X] {factor_name}: IC={ic_mean:.4f}, ICIR={icir:.4f} (未通过)")

        print(f"\n  筛选结果: {len(selected_factors)}/{len(factor_ic_dict)} 个因子通过")

        return selected_factors

    def remove_correlated_factors(self, factor_data_dict, corr_threshold=0.7):
        """
        去除高相关因子

        当两个因子相关性 > threshold时，保留IC更高的因子

        Parameters:
        -----------
        factor_data_dict : dict
            因子数据字典 {因子名: pd.Series}
        corr_threshold : float
            相关性阈值（默认0.7）

        Returns:
        --------
        list
            去重后的因子名列表
        """
        print(f"\n[FactorCombination] 因子去重中...")
        print(f"  相关性阈值: {corr_threshold}")

        # 计算相关性矩阵
        factor_df = pd.DataFrame(factor_data_dict)
        corr_matrix = factor_df.corr(method='spearman')

        # 找出高相关对
        high_corr_pairs = []
        for i in range(len(corr_matrix)):
            for j in range(i+1, len(corr_matrix)):
                if abs(corr_matrix.iloc[i, j]) > corr_threshold:
                    factor1 = corr_matrix.index[i]
                    factor2 = corr_matrix.columns[j]
                    corr_value = corr_matrix.iloc[i, j]
                    high_corr_pairs.append((factor1, factor2, corr_value))
                    print(f"  发现高相关: {factor1} vs {factor2} = {corr_value:.4f}")

        # 简单策略：移除第二个因子
        factors_to_remove = set()
        for factor1, factor2, _ in high_corr_pairs:
            if factor2 not in factors_to_remove:
                factors_to_remove.add(factor2)
                print(f"  移除因子: {factor2}")

        # 保留的因子
        remaining_factors = [f for f in factor_data_dict.keys() if f not in factors_to_remove]

        print(f"\n  去重结果: 保留 {len(remaining_factors)}/{len(factor_data_dict)} 个因子")

        return remaining_factors

    def equal_weight_combination(self, factor_data_dict):
        """
        等权合成

        简单平均所有因子

        Parameters:
        -----------
        factor_data_dict : dict
            因子数据字典 {因子名: pd.Series}

        Returns:
        --------
        pd.Series
            合成因子

        优点：
        - 简单稳健
        - 不依赖历史IC
        - 避免过拟合

        缺点：
        - 未考虑因子质量差异
        """
        print(f"\n[FactorCombination] 等权合成...")

        # 标准化每个因子
        standardized_factors = {}
        for name, factor in factor_data_dict.items():
            mean = factor.mean()
            std = factor.std()
            if std > 0:
                standardized_factors[name] = (factor - mean) / std
            else:
                standardized_factors[name] = factor - mean

        # 等权平均
        factor_df = pd.DataFrame(standardized_factors)
        combined_factor = factor_df.mean(axis=1)

        print(f"  合成因子数量: {len(factor_data_dict)}")
        print(f"  合成因子均值: {combined_factor.mean():.4f}")
        print(f"  合成因子标准差: {combined_factor.std():.4f}")

        return combined_factor

    def ic_weight_combination(self, factor_data_dict, ic_dict, half_life=12):
        """
        IC加权合成

        根据历史IC对因子加权

        Parameters:
        -----------
        factor_data_dict : dict
            因子数据字典 {因子名: pd.Series}
        ic_dict : dict
            因子IC字典 {因子名: IC均值}
        half_life : int
            IC半衰期（月数），用于指数加权

        Returns:
        --------
        pd.Series
            合成因子

        权重计算：
        - 权重 ∝ IC均值
        - 负IC因子权重为0（不使用反向因子）
        - 归一化使权重和为1

        优点：
        - 自动赋予好因子更高权重
        - 理论上优于等权

        缺点：
        - 依赖历史IC
        - 可能不稳定
        """
        print(f"\n[FactorCombination] IC加权合成...")

        # 计算权重
        weights = {}
        total_ic = 0

        for name in factor_data_dict.keys():
            ic_value = ic_dict.get(name, 0)

            # 只使用正IC因子
            if ic_value > 0:
                weights[name] = ic_value
                total_ic += ic_value
            else:
                weights[name] = 0

        # 归一化权重
        if total_ic > 0:
            for name in weights:
                weights[name] /= total_ic
        else:
            # 如果所有IC都<=0，退化为等权
            n = len(weights)
            for name in weights:
                weights[name] = 1.0 / n

        # 显示权重
        print(f"  因子权重:")
        for name, weight in weights.items():
            print(f"    {name}: {weight:.4f}")

        # 标准化并加权
        standardized_factors = {}
        for name, factor in factor_data_dict.items():
            mean = factor.mean()
            std = factor.std()
            if std > 0:
                standardized_factors[name] = (factor - mean) / std
            else:
                standardized_factors[name] = factor - mean

        # 加权合成
        combined_factor = pd.Series(0, index=list(factor_data_dict.values())[0].index)

        for name, factor in standardized_factors.items():
            combined_factor += factor * weights[name]

        print(f"  合成因子均值: {combined_factor.mean():.4f}")
        print(f"  合成因子标准差: {combined_factor.std():.4f}")

        return combined_factor

    def ir_weight_combination(self, factor_data_dict, icir_dict):
        """
        ICIR加权合成

        根据ICIR（IC信息比率）对因子加权

        Parameters:
        -----------
        factor_data_dict : dict
            因子数据字典
        icir_dict : dict
            因子ICIR字典 {因子名: ICIR值}

        Returns:
        --------
        pd.Series
            合成因子

        理论：
        - ICIR = IC均值 / IC标准差
        - ICIR高表示因子稳定性好
        - 比单纯IC加权更稳健
        """
        print(f"\n[FactorCombination] ICIR加权合成...")

        # 计算权重
        weights = {}
        total_icir = 0

        for name in factor_data_dict.keys():
            icir_value = icir_dict.get(name, 0)

            # 只使用正ICIR因子
            if icir_value > 0:
                weights[name] = icir_value
                total_icir += icir_value
            else:
                weights[name] = 0

        # 归一化权重
        if total_icir > 0:
            for name in weights:
                weights[name] /= total_icir
        else:
            n = len(weights)
            for name in weights:
                weights[name] = 1.0 / n

        # 显示权重
        print(f"  因子权重:")
        for name, weight in weights.items():
            print(f"    {name}: {weight:.4f}")

        # 标准化并加权
        standardized_factors = {}
        for name, factor in factor_data_dict.items():
            mean = factor.mean()
            std = factor.std()
            if std > 0:
                standardized_factors[name] = (factor - mean) / std
            else:
                standardized_factors[name] = factor - mean

        # 加权合成
        combined_factor = pd.Series(0, index=list(factor_data_dict.values())[0].index)

        for name, factor in standardized_factors.items():
            combined_factor += factor * weights[name]

        print(f"  合成因子均值: {combined_factor.mean():.4f}")
        print(f"  合成因子标准差: {combined_factor.std():.4f}")

        return combined_factor

    def rank_combination(self, factor_data_dict):
        """
        排名合成

        先将每个因子转换为排名，再平均

        Parameters:
        -----------
        factor_data_dict : dict
            因子数据字典

        Returns:
        --------
        pd.Series
            合成因子（排名形式）

        优点：
        - 对极值不敏感
        - 非线性转换
        - 稳健性好
        """
        print(f"\n[FactorCombination] 排名合成...")

        # 转换为排名
        ranked_factors = {}
        for name, factor in factor_data_dict.items():
            ranked_factors[name] = factor.rank(pct=True)  # 百分位排名

        # 平均排名
        factor_df = pd.DataFrame(ranked_factors)
        combined_factor = factor_df.mean(axis=1)

        print(f"  合成因子数量: {len(factor_data_dict)}")
        print(f"  合成因子范围: [{combined_factor.min():.4f}, {combined_factor.max():.4f}]")

        return combined_factor

    def generate_factor_score(self, combined_factor, n_groups=10):
        """
        生成因子得分

        将合成因子转换为1-10分

        Parameters:
        -----------
        combined_factor : pd.Series
            合成因子
        n_groups : int
            分组数量（默认10组，对应1-10分）

        Returns:
        --------
        pd.Series
            因子得分（1-10）

        用途：
        - 选股：选择得分>=8的股票
        - 排序：按得分降序排列
        """
        # 按因子值分组
        score = pd.qcut(
            combined_factor,
            q=n_groups,
            labels=range(1, n_groups+1),
            duplicates='drop'
        )

        # 转换为数值
        score = score.astype(int)

        print(f"\n[FactorCombination] 因子得分生成完成")
        print(f"  得分分布:")
        for s in range(1, n_groups+1):
            count = (score == s).sum()
            pct = count / len(score) * 100
            print(f"    {s}分: {count}只 ({pct:.1f}%)")

        return score


if __name__ == '__main__':
    # 测试代码
    print("="*70)
    print("因子合成测试")
    print("="*70)

    np.random.seed(42)

    # 创建合成器
    combiner = FactorCombination()

    # 模拟数据：5个因子，100只股票
    n_stocks = 100
    factor1 = pd.Series(np.random.randn(n_stocks), name='factor1')
    factor2 = pd.Series(np.random.randn(n_stocks), name='factor2')
    factor3 = pd.Series(np.random.randn(n_stocks), name='factor3')
    factor4 = pd.Series(factor1 * 0.9 + np.random.randn(n_stocks) * 0.1, name='factor4')  # 与factor1高度相关
    factor5 = pd.Series(np.random.randn(n_stocks), name='factor5')

    factor_data = {
        'factor1': factor1,
        'factor2': factor2,
        'factor3': factor3,
        'factor4': factor4,
        'factor5': factor5
    }

    # 模拟IC统计
    ic_stats = {
        'factor1': {'ic_mean': 0.06, 'ic_std': 0.02, 'icir': 3.0},
        'factor2': {'ic_mean': 0.04, 'ic_std': 0.03, 'icir': 1.3},
        'factor3': {'ic_mean': 0.01, 'ic_std': 0.05, 'icir': 0.2},  # 弱因子
        'factor4': {'ic_mean': 0.05, 'ic_std': 0.02, 'icir': 2.5},
        'factor5': {'ic_mean': 0.03, 'ic_std': 0.04, 'icir': 0.75}
    }

    # 测试1: 因子筛选
    print("\n测试1: 因子筛选")
    print("="*70)
    selected = combiner.select_factors(ic_stats, ic_threshold=0.02, icir_threshold=0.5)

    # 测试2: 因子去重
    print("\n测试2: 因子去重")
    print("="*70)
    deduped = combiner.remove_correlated_factors(factor_data, corr_threshold=0.7)

    # 测试3: 等权合成
    print("\n测试3: 等权合成")
    print("="*70)
    equal_weighted = combiner.equal_weight_combination(factor_data)

    # 测试4: IC加权合成
    print("\n测试4: IC加权合成")
    print("="*70)
    ic_dict = {name: stats['ic_mean'] for name, stats in ic_stats.items()}
    ic_weighted = combiner.ic_weight_combination(factor_data, ic_dict)

    # 测试5: ICIR加权合成
    print("\n测试5: ICIR加权合成")
    print("="*70)
    icir_dict = {name: stats['icir'] for name, stats in ic_stats.items()}
    icir_weighted = combiner.ir_weight_combination(factor_data, icir_dict)

    # 测试6: 排名合成
    print("\n测试6: 排名合成")
    print("="*70)
    rank_combined = combiner.rank_combination(factor_data)

    # 测试7: 生成因子得分
    print("\n测试7: 生成因子得分")
    print("="*70)
    scores = combiner.generate_factor_score(ic_weighted, n_groups=10)

    print("\n" + "="*70)
    print("因子合成测试完成！")
    print("="*70)
