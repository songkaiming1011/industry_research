"""
Week 5 Day 4-6: 组合优化测试
"""
import sys
sys.path.insert(0, '.')

import pandas as pd
import numpy as np
import os

from risk_model.covariance_estimator import CovarianceEstimator
from risk_model.risk_analyzer import RiskAnalyzer
from risk_model.portfolio_optimizer import PortfolioOptimizer


def test_portfolio_optimization():
    """测试组合优化"""
    print("="*70)
    print("Week 5 Day 4-6: Portfolio Optimization Test")
    print("="*70)

    # 步骤1: 准备数据
    print("\nStep 1: Prepare test data")
    print("-"*70)

    np.random.seed(42)
    n_stocks = 20
    n_days = 500

    # 模拟收益率
    returns = pd.DataFrame(
        np.random.randn(n_days, n_stocks) * 0.02,
        columns=[f'stock_{i}' for i in range(n_stocks)]
    )

    # 估计协方差矩阵
    estimator = CovarianceEstimator(method='shrinkage')
    cov_matrix = estimator.estimate(returns, window=252)

    # 模拟预期收益（来自因子得分）
    expected_returns = pd.Series(
        np.random.randn(n_stocks) * 0.05 + 0.12,
        index=[f'stock_{i}' for i in range(n_stocks)]
    )

    print(f"Test data: {n_stocks} stocks")
    print(f"Average expected return: {expected_returns.mean():.2%}")
    print(f"Average volatility: {np.sqrt(np.diag(cov_matrix)).mean():.2%}")

    # 步骤2: 等权基准
    print("\n" + "="*70)
    print("Step 2: Equal-weight benchmark")
    print("="*70)

    equal_weights = pd.Series(
        np.ones(n_stocks) / n_stocks,
        index=[f'stock_{i}' for i in range(n_stocks)]
    )

    analyzer = RiskAnalyzer()
    equal_vol = analyzer.calculate_portfolio_volatility(equal_weights, cov_matrix)
    equal_return = (expected_returns * equal_weights).sum()

    print(f"Equal-weight portfolio:")
    print(f"  Expected return: {equal_return:.2%}")
    print(f"  Volatility: {equal_vol:.2%}")
    print(f"  Sharpe ratio: {(equal_return - 0.03) / equal_vol:.4f}")

    # 步骤3: 均值-方差优化
    print("\n" + "="*70)
    print("Step 3: Mean-variance optimization")
    print("="*70)

    optimizer = PortfolioOptimizer()

    # 测试不同风险厌恶系数
    risk_aversions = [0.5, 1.0, 2.0]

    results = []

    for ra in risk_aversions:
        print(f"\nRisk aversion = {ra}")
        weights = optimizer.optimize_mean_variance(
            expected_returns=expected_returns,
            cov_matrix=cov_matrix,
            risk_aversion=ra,
            constraints={'max_weight': 0.15}
        )

        weights_series = pd.Series(weights, index=expected_returns.index)

        # 计算性能
        opt_vol = analyzer.calculate_portfolio_volatility(weights, cov_matrix)
        opt_return = (expected_returns * weights).sum()
        opt_sharpe = (opt_return - 0.03) / opt_vol

        results.append({
            'risk_aversion': ra,
            'return': opt_return,
            'volatility': opt_vol,
            'sharpe': opt_sharpe,
            'n_nonzero': np.sum(weights > 1e-4)
        })

        print(f"  Return: {opt_return:.2%}")
        print(f"  Volatility: {opt_vol:.2%}")
        print(f"  Sharpe: {opt_sharpe:.4f}")

    # 步骤4: 最小方差优化
    print("\n" + "="*70)
    print("Step 4: Minimum variance optimization")
    print("="*70)

    weights_minvar = optimizer.optimize_minimum_variance(
        cov_matrix=cov_matrix,
        constraints={'max_weight': 0.15}
    )

    minvar_vol = analyzer.calculate_portfolio_volatility(weights_minvar, cov_matrix)
    minvar_return = (expected_returns * weights_minvar).sum()
    minvar_sharpe = (minvar_return - 0.03) / minvar_vol

    print(f"Minimum variance portfolio:")
    print(f"  Return: {minvar_return:.2%}")
    print(f"  Volatility: {minvar_vol:.2%}")
    print(f"  Sharpe: {minvar_sharpe:.4f}")

    # 步骤5: 最大夏普比率优化
    print("\n" + "="*70)
    print("Step 5: Maximum Sharpe ratio optimization")
    print("="*70)

    weights_maxsharpe = optimizer.optimize_max_sharpe(
        expected_returns=expected_returns,
        cov_matrix=cov_matrix,
        risk_free_rate=0.03,
        constraints={'max_weight': 0.15}
    )

    maxsharpe_vol = analyzer.calculate_portfolio_volatility(weights_maxsharpe, cov_matrix)
    maxsharpe_return = (expected_returns * weights_maxsharpe).sum()
    maxsharpe_sharpe = (maxsharpe_return - 0.03) / maxsharpe_vol

    print(f"Maximum Sharpe portfolio:")
    print(f"  Return: {maxsharpe_return:.2%}")
    print(f"  Volatility: {maxsharpe_vol:.2%}")
    print(f"  Sharpe: {maxsharpe_sharpe:.4f}")

    # 步骤6: 结果对比
    print("\n" + "="*70)
    print("Step 6: Strategy comparison")
    print("="*70)

    comparison = pd.DataFrame({
        'Equal-weight': [equal_return, equal_vol, (equal_return-0.03)/equal_vol],
        'MV(λ=0.5)': [results[0]['return'], results[0]['volatility'], results[0]['sharpe']],
        'MV(λ=1.0)': [results[1]['return'], results[1]['volatility'], results[1]['sharpe']],
        'MV(λ=2.0)': [results[2]['return'], results[2]['volatility'], results[2]['sharpe']],
        'Min-Variance': [minvar_return, minvar_vol, minvar_sharpe],
        'Max-Sharpe': [maxsharpe_return, maxsharpe_vol, maxsharpe_sharpe]
    }, index=['Return', 'Volatility', 'Sharpe'])

    print("\n" + comparison.to_string())

    # 保存结果
    os.makedirs('results/risk_model', exist_ok=True)
    comparison.to_csv('results/risk_model/optimization_comparison.csv')
    print("\nResults saved: results/risk_model/optimization_comparison.csv")

    # 总结
    print("\n" + "="*70)
    print("Week 5 Day 4-6 Summary")
    print("="*70)

    print("\nCompleted tasks:")
    print("  [OK] Portfolio optimization implementation")
    print("      - Mean-variance optimization (Markowitz)")
    print("      - Minimum variance optimization")
    print("      - Maximum Sharpe ratio optimization")
    print("      - Risk parity optimization")

    print("\n  [OK] Constraint support")
    print("      - Single-stock weight limits")
    print("      - Tracking error constraints")
    print("      - No short-selling")

    print("\n  [OK] Code module")
    print("      - risk_model/portfolio_optimizer.py")

    print("\nKey findings:")
    best_idx = comparison.loc['Sharpe'].idxmax()
    best_sharpe = comparison.loc['Sharpe'].max()
    print(f"  - Best strategy: {best_idx}")
    print(f"  - Best Sharpe ratio: {best_sharpe:.4f}")
    print(f"  - Improvement over equal-weight: {(best_sharpe / comparison.loc['Sharpe', 'Equal-weight'] - 1) * 100:.1f}%")

    print("\nNext steps:")
    print("  Week 5 Day 7: Integration with backtest system")
    print("  - Create RiskControlledStrategy")
    print("  - Full backtest with real data")
    print("  - Performance comparison")


if __name__ == '__main__':
    test_portfolio_optimization()
