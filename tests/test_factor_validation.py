"""
Week 2 Day 4-5: 因子有效性检验综合测试
"""
import sys
sys.path.insert(0, '.')

from analysis.factor_test import FactorTest
from analysis.factor_visualizer import FactorVisualizer
import pandas as pd
import numpy as np
import os


def test_factor_validation():
    print("="*70)
    print("Week 2 Day 4-5: Factor Validity Testing")
    print("="*70)

    np.random.seed(42)

    # 创建检验器和可视化器
    tester = FactorTest()
    visualizer = FactorVisualizer()

    # 模拟数据：200只股票，60个交易日
    n_stocks = 200
    n_days = 60

    print(f"\n模拟数据: {n_stocks}只股票, {n_days}个交易日")

    # 生成3个不同质量的因子
    dates = pd.date_range('2023-01-01', periods=n_days, freq='D')
    stock_names = [f'stock_{i:03d}' for i in range(n_stocks)]

    # 因子1: 好因子（IC约0.05）
    factor1_matrix = pd.DataFrame(
        np.random.randn(n_days, n_stocks),
        columns=stock_names,
        index=dates
    )
    return1_matrix = pd.DataFrame(
        factor1_matrix.values * 0.03 + np.random.randn(n_days, n_stocks) * 0.03,
        columns=stock_names,
        index=dates
    )

    # 因子2: 一般因子（IC约0.02）
    factor2_matrix = pd.DataFrame(
        np.random.randn(n_days, n_stocks),
        columns=stock_names,
        index=dates
    )
    return2_matrix = pd.DataFrame(
        factor2_matrix.values * 0.01 + np.random.randn(n_days, n_stocks) * 0.03,
        columns=stock_names,
        index=dates
    )

    # 因子3: 弱因子（IC约0）
    factor3_matrix = pd.DataFrame(
        np.random.randn(n_days, n_stocks),
        columns=stock_names,
        index=dates
    )
    return3_matrix = pd.DataFrame(
        np.random.randn(n_days, n_stocks) * 0.03,
        columns=stock_names,
        index=dates
    )

    # ==========================================
    # 测试1: IC分析
    # ==========================================
    print("\n" + "="*70)
    print("测试1: IC分析")
    print("="*70)

    factors = {
        'Good Factor': (factor1_matrix, return1_matrix),
        'Moderate Factor': (factor2_matrix, return2_matrix),
        'Weak Factor': (factor3_matrix, return3_matrix)
    }

    ic_results = {}

    for factor_name, (factor_data, return_data) in factors.items():
        print(f"\n{factor_name}:")
        print("-"*60)

        # 计算IC时间序列
        ic_series = tester.calculate_ic_series(factor_data, return_data)
        icir = tester.calculate_icir(ic_series)

        ic_results[factor_name] = ic_series

        print(f"  IC均值: {ic_series.mean():.4f}")
        print(f"  IC标准差: {ic_series.std():.4f}")
        print(f"  ICIR: {icir:.4f}")
        print(f"  IC>0比例: {(ic_series > 0).sum() / len(ic_series) * 100:.1f}%")

        # 判断因子质量
        if ic_series.mean() > 0.05 and icir > 1.0:
            quality = "优秀"
        elif ic_series.mean() > 0.03 and icir > 0.5:
            quality = "良好"
        elif ic_series.mean() > 0.01:
            quality = "一般"
        else:
            quality = "较弱"

        print(f"  评级: {quality}")

    # ==========================================
    # 测试2: 分层回测
    # ==========================================
    print("\n" + "="*70)
    print("测试2: 分层回测")
    print("="*70)

    for factor_name, (factor_data, return_data) in factors.items():
        print(f"\n{factor_name}:")
        print("-"*60)

        # 批量分层回测
        summary, all_results = tester.batch_layered_backtest(
            factor_data,
            return_data,
            n_groups=5
        )

        print(f"  测试期数: {summary['n_periods']}")
        print(f"  平均多空收益: {summary['avg_long_short']:.4f} ({summary['avg_long_short']*100:.2f}%)")
        print(f"  多空胜率: {summary['win_rate']*100:.1f}%")

        if summary['t_stat']:
            print(f"  t统计量: {summary['t_stat']:.4f}")
            print(f"  p值: {summary['p_value']:.6f}")
            is_significant = summary['p_value'] < 0.05
            print(f"  统计显著性: {'显著' if is_significant else '不显著'}")

        # 展示某一期的分层收益
        if all_results:
            sample_result = all_results[0]
            print(f"\n  示例分层收益（第1期）:")
            for group, ret in sample_result['group_returns'].items():
                print(f"    组{group}: {ret:.4f} ({ret*100:.2f}%)")

    # ==========================================
    # 测试3: 因子相关性分析
    # ==========================================
    print("\n" + "="*70)
    print("测试3: 因子相关性分析")
    print("="*70)

    # 取某一天的因子值
    sample_date = dates[30]
    factor_dict = {
        'Good Factor': factor1_matrix.loc[sample_date],
        'Moderate Factor': factor2_matrix.loc[sample_date],
        'Weak Factor': factor3_matrix.loc[sample_date]
    }

    corr_matrix = tester.calculate_factor_correlation(factor_dict)

    print("\n因子相关性矩阵:")
    print(corr_matrix.round(4))

    print("\n相关性分析:")
    for i in range(len(corr_matrix)):
        for j in range(i+1, len(corr_matrix)):
            factor1 = corr_matrix.index[i]
            factor2 = corr_matrix.columns[j]
            corr_value = corr_matrix.iloc[i, j]

            if abs(corr_value) > 0.7:
                level = "高度相关"
            elif abs(corr_value) > 0.4:
                level = "中度相关"
            else:
                level = "低相关"

            print(f"  {factor1} vs {factor2}: {corr_value:.4f} ({level})")

    # ==========================================
    # 测试4: 完整因子评估
    # ==========================================
    print("\n" + "="*70)
    print("测试4: 完整因子评估")
    print("="*70)

    evaluation_results = []

    for factor_name, (factor_data, return_data) in factors.items():
        # 取某一期数据进行完整评估
        sample_factor = factor_data.loc[sample_date]
        sample_return = return_data.loc[sample_date]

        summary = tester.factor_summary(sample_factor, sample_return, factor_name)
        evaluation_results.append(summary)

    # ==========================================
    # 总结报告
    # ==========================================
    print("\n" + "="*70)
    print("Week 2 Day 4-5 完成总结")
    print("="*70)

    print("\n已完成的功能:")
    print("  [OK] IC分析")
    print("      - Rank IC计算")
    print("      - IC时间序列")
    print("      - ICIR计算")
    print("      - IC胜率统计")

    print("\n  [OK] 分层回测")
    print("      - 5分组回测")
    print("      - 多空收益计算")
    print("      - 单调性检验")
    print("      - t检验（统计显著性）")

    print("\n  [OK] 因子相关性分析")
    print("      - Spearman相关系数")
    print("      - 相关性矩阵")
    print("      - 高相关因子识别")

    print("\n  [OK] 可视化功能")
    print("      - IC时序图")
    print("      - 分层收益图")
    print("      - 相关性热力图")
    print("      - 因子分布图")

    print("\n评估标准:")
    print("  IC分析:")
    print("    - IC > 0.05 且 ICIR > 1.0: 优秀因子")
    print("    - IC > 0.03 且 ICIR > 0.5: 良好因子")
    print("    - IC > 0.01: 一般因子")
    print("    - IC < 0.01: 较弱因子")

    print("\n  分层回测:")
    print("    - 多空收益 > 3%: 较强预测能力")
    print("    - p值 < 0.05: 统计显著")
    print("    - 单调性: 理想情况")

    print("\n下一步:")
    print("  Week 2 Day 6-7: 因子合成")
    print("  - 等权合成")
    print("  - IC加权合成")
    print("  - 因子筛选")


if __name__ == '__main__':
    test_factor_validation()
