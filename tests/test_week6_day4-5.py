"""
Week 6 Day 4-5: 参数优化与敏感性分析
"""
import sys
sys.path.insert(0, '.')

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import os

from risk_model import CovarianceEstimator, PortfolioOptimizer, RiskAnalyzer

# 设置中文字体
plt.rcParams['font.sans-serif'] = ['SimHei']
plt.rcParams['axes.unicode_minus'] = False


def run_risk_aversion_sensitivity():
    """测试1：风险厌恶系数敏感性分析"""
    print("="*70)
    print("Week 6 Day 4-5: Parameter Optimization & Sensitivity Analysis")
    print("="*70)

    print("\nTest 1: Risk aversion sensitivity")
    print("-"*70)

    # 准备数据
    np.random.seed(42)
    n_stocks = 15
    n_days = 252

    returns = pd.DataFrame(
        np.random.randn(n_days, n_stocks) * 0.02,
        columns=[f'stock_{i}' for i in range(n_stocks)]
    )

    estimator = CovarianceEstimator(method='shrinkage')
    cov_matrix = estimator.estimate(returns, window=252)

    expected_returns = pd.Series(
        np.random.randn(n_stocks) * 0.05 + 0.12,
        index=[f'stock_{i}' for i in range(n_stocks)]
    )

    # 测试不同的风险厌恶系数
    risk_aversions = [0.1, 0.5, 1.0, 2.0, 5.0, 10.0]

    optimizer = PortfolioOptimizer()
    analyzer = RiskAnalyzer()

    results = []

    print("\nTesting different risk aversion levels...")
    for ra in risk_aversions:
        weights = optimizer.optimize_mean_variance(
            expected_returns=expected_returns,
            cov_matrix=cov_matrix,
            risk_aversion=ra,
            constraints={'max_weight': 0.15}
        )

        port_vol = analyzer.calculate_portfolio_volatility(weights, cov_matrix)
        port_ret = (expected_returns * weights).sum()
        sharpe = (port_ret - 0.03) / port_vol
        n_nonzero = np.sum(weights > 1e-4)

        results.append({
            'risk_aversion': ra,
            'return': port_ret * 100,
            'volatility': port_vol * 100,
            'sharpe': sharpe,
            'n_stocks': n_nonzero
        })

        print(f"  λ={ra:5.1f}: Return={port_ret:6.2%}, Vol={port_vol:6.2%}, "
              f"Sharpe={sharpe:.4f}, Stocks={n_nonzero}")

    results_df = pd.DataFrame(results)

    # 可视化
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))

    # 子图1：收益-波动率曲线
    axes[0, 0].plot(results_df['volatility'], results_df['return'], 'o-', linewidth=2)
    for i, row in results_df.iterrows():
        axes[0, 0].annotate(f"λ={row['risk_aversion']}",
                           (row['volatility'], row['return']),
                           fontsize=8)
    axes[0, 0].set_xlabel('波动率 (%)')
    axes[0, 0].set_ylabel('预期收益率 (%)')
    axes[0, 0].set_title('风险-收益曲线')
    axes[0, 0].grid(True, alpha=0.3)

    # 子图2：夏普比率
    axes[0, 1].plot(results_df['risk_aversion'], results_df['sharpe'], 'o-', linewidth=2)
    axes[0, 1].set_xlabel('风险厌恶系数 λ')
    axes[0, 1].set_ylabel('夏普比率')
    axes[0, 1].set_title('夏普比率 vs 风险厌恶系数')
    axes[0, 1].set_xscale('log')
    axes[0, 1].grid(True, alpha=0.3)

    # 子图3：持仓数量
    axes[1, 0].plot(results_df['risk_aversion'], results_df['n_stocks'], 'o-', linewidth=2)
    axes[1, 0].set_xlabel('风险厌恶系数 λ')
    axes[1, 0].set_ylabel('持仓数量')
    axes[1, 0].set_title('持仓数量 vs 风险厌恶系数')
    axes[1, 0].set_xscale('log')
    axes[1, 0].grid(True, alpha=0.3)

    # 子图4：收益与波动率
    ax4 = axes[1, 1]
    ax4_twin = ax4.twinx()
    ax4.plot(results_df['risk_aversion'], results_df['return'], 'o-',
             label='收益率', color='blue', linewidth=2)
    ax4_twin.plot(results_df['risk_aversion'], results_df['volatility'], 's-',
                  label='波动率', color='red', linewidth=2)
    ax4.set_xlabel('风险厌恶系数 λ')
    ax4.set_ylabel('收益率 (%)', color='blue')
    ax4_twin.set_ylabel('波动率 (%)', color='red')
    ax4.set_title('收益率与波动率 vs 风险厌恶系数')
    ax4.set_xscale('log')
    ax4.grid(True, alpha=0.3)
    ax4.legend(loc='upper left')
    ax4_twin.legend(loc='upper right')

    plt.tight_layout()

    # 保存图表
    os.makedirs('results/week6', exist_ok=True)
    plt.savefig('results/week6/risk_aversion_sensitivity.png', dpi=150)
    print("\nChart saved: results/week6/risk_aversion_sensitivity.png")
    plt.close()

    # 保存数据
    results_df.to_csv('results/week6/risk_aversion_sensitivity.csv', index=False)
    print("Data saved: results/week6/risk_aversion_sensitivity.csv")

    # 找出最优λ
    best_idx = results_df['sharpe'].idxmax()
    best_ra = results_df.loc[best_idx, 'risk_aversion']
    best_sharpe = results_df.loc[best_idx, 'sharpe']

    print(f"\nOptimal risk aversion:")
    print(f"  λ = {best_ra}")
    print(f"  Sharpe ratio = {best_sharpe:.4f}")

    return results_df


def run_constraint_sensitivity():
    """测试2：约束条件敏感性分析"""
    print("\n" + "="*70)
    print("Test 2: Constraint sensitivity")
    print("="*70)

    # 准备数据
    np.random.seed(42)
    n_stocks = 15
    n_days = 252

    returns = pd.DataFrame(
        np.random.randn(n_days, n_stocks) * 0.02,
        columns=[f'stock_{i}' for i in range(n_stocks)]
    )

    estimator = CovarianceEstimator(method='shrinkage')
    cov_matrix = estimator.estimate(returns, window=252)

    expected_returns = pd.Series(
        np.random.randn(n_stocks) * 0.05 + 0.12,
        index=[f'stock_{i}' for i in range(n_stocks)]
    )

    # 测试不同的单票上限
    max_weights = [0.05, 0.10, 0.15, 0.20, 0.30, 1.00]

    optimizer = PortfolioOptimizer()
    analyzer = RiskAnalyzer()

    results = []

    print("\nTesting different position limits...")
    for max_w in max_weights:
        weights = optimizer.optimize_mean_variance(
            expected_returns=expected_returns,
            cov_matrix=cov_matrix,
            risk_aversion=1.0,
            constraints={'max_weight': max_w}
        )

        port_vol = analyzer.calculate_portfolio_volatility(weights, cov_matrix)
        port_ret = (expected_returns * weights).sum()
        sharpe = (port_ret - 0.03) / port_vol
        actual_max_w = weights.max()
        n_nonzero = np.sum(weights > 1e-4)

        results.append({
            'max_weight_limit': max_w * 100,
            'actual_max_weight': actual_max_w * 100,
            'return': port_ret * 100,
            'volatility': port_vol * 100,
            'sharpe': sharpe,
            'n_stocks': n_nonzero
        })

        print(f"  Limit={max_w:5.0%}: Actual={actual_max_w:5.1%}, "
              f"Sharpe={sharpe:.4f}, Stocks={n_nonzero}")

    results_df = pd.DataFrame(results)

    # 可视化
    fig, axes = plt.subplots(1, 2, figsize=(14, 5))

    # 子图1：夏普比率 vs 约束
    axes[0].plot(results_df['max_weight_limit'], results_df['sharpe'], 'o-', linewidth=2)
    axes[0].set_xlabel('单票权重上限 (%)')
    axes[0].set_ylabel('夏普比率')
    axes[0].set_title('夏普比率 vs 单票权重约束')
    axes[0].grid(True, alpha=0.3)

    # 子图2：持仓数量 vs 约束
    axes[1].plot(results_df['max_weight_limit'], results_df['n_stocks'], 'o-', linewidth=2)
    axes[1].set_xlabel('单票权重上限 (%)')
    axes[1].set_ylabel('持仓数量')
    axes[1].set_title('持仓数量 vs 单票权重约束')
    axes[1].grid(True, alpha=0.3)

    plt.tight_layout()
    plt.savefig('results/week6/constraint_sensitivity.png', dpi=150)
    print("\nChart saved: results/week6/constraint_sensitivity.png")
    plt.close()

    # 保存数据
    results_df.to_csv('results/week6/constraint_sensitivity.csv', index=False)
    print("Data saved: results/week6/constraint_sensitivity.csv")

    return results_df


def generate_efficient_frontier():
    """测试3：生成有效前沿"""
    print("\n" + "="*70)
    print("Test 3: Efficient frontier")
    print("="*70)

    # 准备数据
    np.random.seed(42)
    n_stocks = 15
    n_days = 252

    returns = pd.DataFrame(
        np.random.randn(n_days, n_stocks) * 0.02,
        columns=[f'stock_{i}' for i in range(n_stocks)]
    )

    estimator = CovarianceEstimator(method='shrinkage')
    cov_matrix = estimator.estimate(returns, window=252)

    expected_returns = pd.Series(
        np.random.randn(n_stocks) * 0.05 + 0.12,
        index=[f'stock_{i}' for i in range(n_stocks)]
    )

    optimizer = PortfolioOptimizer()
    analyzer = RiskAnalyzer()

    # 生成有效前沿（改变风险厌恶系数）
    risk_aversions = np.logspace(-1, 2, 30)  # 0.1到100

    frontier_points = []

    print("\nGenerating efficient frontier...")
    for i, ra in enumerate(risk_aversions):
        weights = optimizer.optimize_mean_variance(
            expected_returns=expected_returns,
            cov_matrix=cov_matrix,
            risk_aversion=ra,
            constraints={'max_weight': 0.20}
        )

        port_vol = analyzer.calculate_portfolio_volatility(weights, cov_matrix)
        port_ret = (expected_returns * weights).sum()

        frontier_points.append({
            'volatility': port_vol * 100,
            'return': port_ret * 100
        })

        if (i + 1) % 10 == 0:
            print(f"  Progress: {i + 1}/{len(risk_aversions)}")

    frontier_df = pd.DataFrame(frontier_points)

    # 计算几个特殊点
    # 1. 最小方差点
    w_minvar = optimizer.optimize_minimum_variance(
        cov_matrix, constraints={'max_weight': 0.20}
    )
    minvar_vol = analyzer.calculate_portfolio_volatility(w_minvar, cov_matrix) * 100
    minvar_ret = (expected_returns * w_minvar).sum() * 100

    # 2. 最大夏普点
    w_maxsharpe = optimizer.optimize_max_sharpe(
        expected_returns, cov_matrix, risk_free_rate=0.03,
        constraints={'max_weight': 0.20}
    )
    maxsharpe_vol = analyzer.calculate_portfolio_volatility(w_maxsharpe, cov_matrix) * 100
    maxsharpe_ret = (expected_returns * w_maxsharpe).sum() * 100

    # 3. 等权点
    w_equal = np.ones(n_stocks) / n_stocks
    equal_vol = analyzer.calculate_portfolio_volatility(w_equal, cov_matrix) * 100
    equal_ret = (expected_returns * w_equal).sum() * 100

    # 可视化
    plt.figure(figsize=(12, 8))

    # 有效前沿
    plt.plot(frontier_df['volatility'], frontier_df['return'],
             'b-', linewidth=2, label='有效前沿')

    # 特殊点
    plt.plot(minvar_vol, minvar_ret, 'go', markersize=12, label='最小方差')
    plt.plot(maxsharpe_vol, maxsharpe_ret, 'r*', markersize=15, label='最大夏普')
    plt.plot(equal_vol, equal_ret, 'ks', markersize=10, label='等权配置')

    # 资本市场线（从无风险利率到最大夏普点）
    rf_rate = 3.0  # 3%
    cml_x = np.linspace(0, maxsharpe_vol * 1.2, 100)
    cml_slope = (maxsharpe_ret - rf_rate) / maxsharpe_vol
    cml_y = rf_rate + cml_slope * cml_x
    plt.plot(cml_x, cml_y, 'r--', alpha=0.5, label='资本市场线')

    plt.xlabel('波动率 (%)', fontsize=12)
    plt.ylabel('预期收益率 (%)', fontsize=12)
    plt.title('有效前沿与组合优化', fontsize=14)
    plt.legend(fontsize=10)
    plt.grid(True, alpha=0.3)

    # 标注
    plt.annotate(f'最小方差\n({minvar_vol:.1f}%, {minvar_ret:.1f}%)',
                xy=(minvar_vol, minvar_ret), xytext=(minvar_vol+1, minvar_ret-1),
                fontsize=9, ha='left')
    plt.annotate(f'最大夏普\n({maxsharpe_vol:.1f}%, {maxsharpe_ret:.1f}%)',
                xy=(maxsharpe_vol, maxsharpe_ret), xytext=(maxsharpe_vol+1, maxsharpe_ret+1),
                fontsize=9, ha='left')
    plt.annotate(f'等权\n({equal_vol:.1f}%, {equal_ret:.1f}%)',
                xy=(equal_vol, equal_ret), xytext=(equal_vol-2, equal_ret-1),
                fontsize=9, ha='right')

    plt.tight_layout()
    plt.savefig('results/week6/efficient_frontier.png', dpi=150)
    print("\nChart saved: results/week6/efficient_frontier.png")
    plt.close()

    # 保存数据
    frontier_df.to_csv('results/week6/efficient_frontier.csv', index=False)
    print("Data saved: results/week6/efficient_frontier.csv")

    print("\nKey points:")
    print(f"  Minimum variance: Vol={minvar_vol:.2f}%, Ret={minvar_ret:.2f}%")
    print(f"  Maximum Sharpe:   Vol={maxsharpe_vol:.2f}%, Ret={maxsharpe_ret:.2f}%")
    print(f"  Equal-weight:     Vol={equal_vol:.2f}%, Ret={equal_ret:.2f}%")

    return frontier_df


def test_risk_aversion_sensitivity():
    result = run_risk_aversion_sensitivity()
    assert result['risk_aversion'].is_unique
    assert np.isfinite(result[['return', 'volatility', 'sharpe']]).all().all()
    assert (result['volatility'] > 0).all()


def test_constraint_sensitivity():
    result = run_constraint_sensitivity()
    assert result['max_weight_limit'].is_unique
    assert np.isfinite(result[['return', 'volatility', 'sharpe']]).all().all()
    # A fully invested long-only portfolio cannot meet a 5% cap with 15 stocks.
    feasible = result[result['max_weight_limit'] >= 100 / 15]
    assert (feasible['actual_max_weight'] <= feasible['max_weight_limit'] + 1e-4).all()


def main():
    """主函数"""
    # 测试1：风险厌恶系数敏感性
    ra_results = run_risk_aversion_sensitivity()

    # 测试2：约束条件敏感性
    constraint_results = run_constraint_sensitivity()

    # 测试3：有效前沿
    frontier = generate_efficient_frontier()

    # 总结
    print("\n" + "="*70)
    print("Week 6 Day 4-5 Summary")
    print("="*70)

    print("\nCompleted analyses:")
    print("  [OK] Risk aversion sensitivity")
    print("      - Tested λ from 0.1 to 10.0")
    print("      - Found optimal risk aversion level")
    print("      - Visualized risk-return tradeoff")

    print("\n  [OK] Constraint sensitivity")
    print("      - Tested position limits from 5% to 100%")
    print("      - Analyzed impact on diversification")
    print("      - Optimized constraint parameters")

    print("\n  [OK] Efficient frontier")
    print("      - Generated 30-point frontier")
    print("      - Identified minimum variance portfolio")
    print("      - Identified maximum Sharpe portfolio")
    print("      - Plotted capital market line")

    print("\nGenerated outputs:")
    print("  - results/week6/risk_aversion_sensitivity.png")
    print("  - results/week6/risk_aversion_sensitivity.csv")
    print("  - results/week6/constraint_sensitivity.png")
    print("  - results/week6/constraint_sensitivity.csv")
    print("  - results/week6/efficient_frontier.png")
    print("  - results/week6/efficient_frontier.csv")

    print("\nNext steps:")
    print("  Week 6 Day 6-7: Visualization and reporting")
    print("  - Interactive HTML report")
    print("  - Portfolio analytics dashboard")
    print("  - Week 6 final summary")


if __name__ == '__main__':
    main()
