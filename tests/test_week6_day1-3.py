"""
Week 6 Day 1-3: 高级组合优化测试
"""
import sys
sys.path.insert(0, '.')

import pandas as pd
import numpy as np
import os

from risk_model import CovarianceEstimator, PortfolioOptimizer, RiskAnalyzer


def run_industry_neutral_optimization():
    """测试1：行业中性优化"""
    print("="*70)
    print("Week 6 Day 1-3: Advanced Portfolio Optimization")
    print("="*70)

    print("\nTest 1: Industry-neutral optimization")
    print("-"*70)

    # 生成模拟数据
    np.random.seed(42)
    n_stocks = 20
    n_days = 252

    # 模拟收益率
    returns = pd.DataFrame(
        np.random.randn(n_days, n_stocks) * 0.02,
        columns=[f'stock_{i}' for i in range(n_stocks)]
    )

    # 协方差矩阵
    estimator = CovarianceEstimator(method='shrinkage')
    cov_matrix = estimator.estimate(returns, window=252)

    # 预期收益
    expected_returns = pd.Series(
        np.random.randn(n_stocks) * 0.05 + 0.12,
        index=[f'stock_{i}' for i in range(n_stocks)]
    )

    # 行业映射
    industries = ['金融', '科技', '消费', '医药']
    industry_mapping = {}
    for i, stock in enumerate(expected_returns.index):
        industry_mapping[stock] = industries[i % len(industries)]

    print(f"Stock distribution:")
    for ind in industries:
        count = sum(1 for v in industry_mapping.values() if v == ind)
        print(f"  {ind}: {count} stocks")

    # 基准行业权重（等权）
    benchmark_industry_weights = {ind: 0.25 for ind in industries}

    # 优化
    optimizer = PortfolioOptimizer()
    weights = optimizer.optimize_with_industry_neutral(
        expected_returns=expected_returns,
        cov_matrix=cov_matrix,
        industry_mapping=industry_mapping,
        benchmark_industry_weights=benchmark_industry_weights,
        max_deviation=0.05,
        risk_aversion=1.0,
        constraints={'max_weight': 0.15}
    )

    # 验证行业分布
    print(f"\nActual industry weights:")
    for ind in industries:
        ind_weight = sum(weights[i] for i, stock in enumerate(expected_returns.index)
                        if industry_mapping[stock] == ind)
        benchmark = benchmark_industry_weights[ind]
        deviation = ind_weight - benchmark
        print(f"  {ind}: {ind_weight:.2%} (benchmark: {benchmark:.2%}, deviation: {deviation:+.2%})")

    # 性能
    analyzer = RiskAnalyzer()
    port_vol = analyzer.calculate_portfolio_volatility(weights, cov_matrix)
    port_ret = (expected_returns * weights).sum()
    sharpe = (port_ret - 0.03) / port_vol

    print(f"\nPortfolio performance:")
    print(f"  Expected return: {port_ret:.2%}")
    print(f"  Volatility: {port_vol:.2%}")
    print(f"  Sharpe ratio: {sharpe:.4f}")

    return weights


def run_risk_budget_optimization():
    """测试2：风险预算优化"""
    print("\n" + "="*70)
    print("Test 2: Risk budget optimization")
    print("="*70)

    np.random.seed(42)
    n_stocks = 10
    n_days = 252

    # 模拟数据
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

    # 设置风险预算：前5只各15%，后5只各10%
    risk_budgets = {}
    for i, stock in enumerate(expected_returns.index):
        if i < 5:
            risk_budgets[stock] = 0.15
        else:
            risk_budgets[stock] = 0.10

    print("Target risk budgets:")
    for stock, budget in risk_budgets.items():
        print(f"  {stock}: {budget:.1%}")

    # 优化
    optimizer = PortfolioOptimizer()
    weights = optimizer.optimize_with_risk_budget(
        expected_returns=expected_returns,
        cov_matrix=cov_matrix,
        risk_budgets=risk_budgets
    )

    # 验证实际风险贡献
    analyzer = RiskAnalyzer()
    risk_contrib = analyzer.calculate_risk_contribution(
        pd.Series(weights, index=expected_returns.index),
        cov_matrix
    )

    print(f"\nActual risk contributions:")
    for stock, row in risk_contrib.iterrows():
        target = risk_budgets[stock]
        actual = row['percentage_risk']
        error = abs(actual - target)
        print(f"  {stock}: {actual:.2%} (target: {target:.1%}, error: {error:.2%})")

    # 性能
    port_vol = analyzer.calculate_portfolio_volatility(weights, cov_matrix)
    port_ret = (expected_returns * weights).sum()

    print(f"\nPortfolio performance:")
    print(f"  Expected return: {port_ret:.2%}")
    print(f"  Volatility: {port_vol:.2%}")

    return weights


def compare_optimization_methods():
    """测试3：优化方法对比"""
    print("\n" + "="*70)
    print("Test 3: Optimization methods comparison")
    print("="*70)

    np.random.seed(42)
    n_stocks = 15
    n_days = 252

    # 数据准备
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

    results = {}

    # 方法1：等权
    print("\nMethod 1: Equal-weight")
    w_equal = np.ones(n_stocks) / n_stocks
    vol_equal = analyzer.calculate_portfolio_volatility(w_equal, cov_matrix)
    ret_equal = (expected_returns * w_equal).sum()
    sharpe_equal = (ret_equal - 0.03) / vol_equal
    results['Equal-weight'] = {
        'return': ret_equal,
        'volatility': vol_equal,
        'sharpe': sharpe_equal
    }
    print(f"  Return: {ret_equal:.2%}, Vol: {vol_equal:.2%}, Sharpe: {sharpe_equal:.4f}")

    # 方法2：均值-方差
    print("\nMethod 2: Mean-variance (λ=1.0)")
    w_mv = optimizer.optimize_mean_variance(
        expected_returns, cov_matrix, risk_aversion=1.0,
        constraints={'max_weight': 0.15}
    )
    vol_mv = analyzer.calculate_portfolio_volatility(w_mv, cov_matrix)
    ret_mv = (expected_returns * w_mv).sum()
    sharpe_mv = (ret_mv - 0.03) / vol_mv
    results['Mean-variance'] = {
        'return': ret_mv,
        'volatility': vol_mv,
        'sharpe': sharpe_mv
    }
    print(f"  Return: {ret_mv:.2%}, Vol: {vol_mv:.2%}, Sharpe: {sharpe_mv:.4f}")

    # 方法3：最小方差
    print("\nMethod 3: Minimum variance")
    w_minvar = optimizer.optimize_minimum_variance(
        cov_matrix, constraints={'max_weight': 0.15}
    )
    vol_minvar = analyzer.calculate_portfolio_volatility(w_minvar, cov_matrix)
    ret_minvar = (expected_returns * w_minvar).sum()
    sharpe_minvar = (ret_minvar - 0.03) / vol_minvar
    results['Min-variance'] = {
        'return': ret_minvar,
        'volatility': vol_minvar,
        'sharpe': sharpe_minvar
    }
    print(f"  Return: {ret_minvar:.2%}, Vol: {vol_minvar:.2%}, Sharpe: {sharpe_minvar:.4f}")

    # 方法4：最大夏普
    print("\nMethod 4: Maximum Sharpe")
    w_maxsharpe = optimizer.optimize_max_sharpe(
        expected_returns, cov_matrix, risk_free_rate=0.03,
        constraints={'max_weight': 0.15}
    )
    vol_maxsharpe = analyzer.calculate_portfolio_volatility(w_maxsharpe, cov_matrix)
    ret_maxsharpe = (expected_returns * w_maxsharpe).sum()
    sharpe_maxsharpe = (ret_maxsharpe - 0.03) / vol_maxsharpe
    results['Max-Sharpe'] = {
        'return': ret_maxsharpe,
        'volatility': vol_maxsharpe,
        'sharpe': sharpe_maxsharpe
    }
    print(f"  Return: {ret_maxsharpe:.2%}, Vol: {vol_maxsharpe:.2%}, Sharpe: {sharpe_maxsharpe:.4f}")

    # 方法5：风险平价
    print("\nMethod 5: Risk parity")
    w_rp = optimizer.optimize_risk_parity(cov_matrix)
    vol_rp = analyzer.calculate_portfolio_volatility(w_rp, cov_matrix)
    ret_rp = (expected_returns * w_rp).sum()
    sharpe_rp = (ret_rp - 0.03) / vol_rp
    results['Risk-parity'] = {
        'return': ret_rp,
        'volatility': vol_rp,
        'sharpe': sharpe_rp
    }
    print(f"  Return: {ret_rp:.2%}, Vol: {vol_rp:.2%}, Sharpe: {sharpe_rp:.4f}")

    # 汇总对比
    print("\n" + "="*70)
    print("Summary comparison")
    print("="*70)

    comparison_df = pd.DataFrame(results).T
    comparison_df.columns = ['Return', 'Volatility', 'Sharpe']
    comparison_df['Return'] = comparison_df['Return'] * 100
    comparison_df['Volatility'] = comparison_df['Volatility'] * 100

    print("\n" + comparison_df.to_string())

    # 保存结果
    os.makedirs('results/week6', exist_ok=True)
    comparison_df.to_csv('results/week6/optimization_methods_comparison.csv')
    print("\nResults saved: results/week6/optimization_methods_comparison.csv")

    # 找出最优策略
    best_method = comparison_df['Sharpe'].idxmax()
    best_sharpe = comparison_df['Sharpe'].max()
    baseline_sharpe = comparison_df.loc['Equal-weight', 'Sharpe']
    improvement = (best_sharpe - baseline_sharpe) / baseline_sharpe * 100

    print(f"\nKey findings:")
    print(f"  Best strategy: {best_method}")
    print(f"  Best Sharpe ratio: {best_sharpe:.4f}")
    print(f"  Improvement over equal-weight: {improvement:+.1f}%")

    return comparison_df


def test_industry_neutral_optimization():
    weights = run_industry_neutral_optimization()
    assert np.isfinite(weights).all()
    assert np.isclose(np.sum(weights), 1.0)
    assert np.min(weights) >= -1e-6
    assert np.max(weights) <= 0.15 + 1e-6
    # The fixture assigns industries by index modulo four.
    for offset in range(4):
        assert abs(np.sum(weights[offset::4]) - 0.25) <= 0.05 + 1e-6


def test_risk_budget_optimization():
    weights = run_risk_budget_optimization()
    assert np.isfinite(weights).all()
    assert np.isclose(np.sum(weights), 1.0)
    assert np.min(weights) >= -1e-6


def main():
    """主函数"""
    print("\n" + "="*70)
    print("Week 6 Day 1-3: Advanced Portfolio Optimization")
    print("="*70)

    # 测试1：行业中性
    test_industry_neutral_optimization()

    # 测试2：风险预算
    test_risk_budget_optimization()

    # 测试3：方法对比
    comparison = compare_optimization_methods()

    # 总结
    print("\n" + "="*70)
    print("Week 6 Day 1-3 Summary")
    print("="*70)

    print("\nCompleted features:")
    print("  [OK] Industry-neutral optimization")
    print("      - Control industry exposure deviation")
    print("      - Maintain benchmark-like sector allocation")

    print("\n  [OK] Risk budget optimization")
    print("      - Allocate risk according to predefined budgets")
    print("      - Useful for custom risk management")

    print("\n  [OK] Multiple optimization methods")
    print("      - Equal-weight (baseline)")
    print("      - Mean-variance optimization")
    print("      - Minimum variance")
    print("      - Maximum Sharpe ratio")
    print("      - Risk parity")

    print("\nCode modules:")
    print("  - risk_model/portfolio_optimizer.py (updated)")
    print("    + optimize_with_industry_neutral()")
    print("    + optimize_with_risk_budget()")

    print("\nNext steps:")
    print("  Week 6 Day 4-5: Parameter tuning and sensitivity analysis")
    print("  - Risk aversion optimization")
    print("  - Constraint testing")
    print("  - Efficient frontier visualization")


if __name__ == '__main__':
    main()
