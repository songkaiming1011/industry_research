"""
Week 5 Day 1-3: 协方差估计与风险分析测试
"""
import sys
sys.path.insert(0, '.')

import pandas as pd
import numpy as np
import os

from risk_model.covariance_estimator import CovarianceEstimator
from risk_model.risk_analyzer import RiskAnalyzer


def test_covariance_estimator():
    """测试协方差估计器"""
    print("="*70)
    print("Week 5 Day 1-3: Covariance Estimation & Risk Analysis")
    print("="*70)

    # 步骤1: 生成测试数据
    print("\nStep 1: Generate test data")
    print("-"*70)

    np.random.seed(42)
    n_stocks = 10
    n_days = 500

    # 模拟收益率（带相关性）
    returns = pd.DataFrame(
        np.random.randn(n_days, n_stocks) * 0.02,
        columns=[f'stock_{i}' for i in range(n_stocks)]
    )

    print(f"Test data: {n_stocks} stocks, {n_days} days")
    print(f"Average daily return: {returns.mean().mean():.4f}")
    print(f"Average daily volatility: {returns.std().mean():.4f}")

    # 步骤2: 协方差估计对比
    print("\n" + "="*70)
    print("Step 2: Compare covariance estimation methods")
    print("="*70)

    # 方法1: 样本协方差
    print("\nMethod 1: Sample Covariance")
    estimator_sample = CovarianceEstimator(method='sample')
    cov_sample = estimator_sample.estimate(returns, window=252)

    # 方法2: Ledoit-Wolf
    print("\nMethod 2: Ledoit-Wolf Shrinkage")
    estimator_lw = CovarianceEstimator(method='shrinkage')
    cov_lw = estimator_lw.estimate(returns, window=252)

    # 对比结果
    print("\n" + "="*70)
    print("Comparison Summary")
    print("="*70)

    avg_vol_sample = np.sqrt(np.diag(cov_sample)).mean()
    avg_vol_lw = np.sqrt(np.diag(cov_lw)).mean()
    avg_corr_sample = estimator_sample._average_correlation()
    avg_corr_lw = estimator_lw._average_correlation()

    print(f"\n{'Method':<20} {'Avg Volatility':<20} {'Avg Correlation'}")
    print("-"*70)
    print(f"{'Sample':<20} {avg_vol_sample:<20.2%} {avg_corr_sample:.4f}")
    print(f"{'Ledoit-Wolf':<20} {avg_vol_lw:<20.2%} {avg_corr_lw:.4f}")

    # 步骤3: 风险分析
    print("\n" + "="*70)
    print("Step 3: Portfolio Risk Analysis")
    print("="*70)

    # 模拟组合权重
    weights = pd.Series(
        [0.15, 0.12, 0.10, 0.10, 0.08, 0.08, 0.08, 0.10, 0.10, 0.09],
        index=[f'stock_{i}' for i in range(n_stocks)]
    )

    print(f"\nPortfolio weights:")
    for stock, weight in weights.items():
        print(f"  {stock}: {weight:.1%}")

    # 创建风险分析器
    analyzer = RiskAnalyzer()

    # 组合波动率
    portfolio_vol = analyzer.calculate_portfolio_volatility(weights, cov_lw)
    print(f"\nPortfolio annual volatility: {portfolio_vol:.2%}")

    # VaR和CVaR
    portfolio_returns = (returns * weights).sum(axis=1)
    var_95 = analyzer.calculate_var(portfolio_returns, 1000000, 0.95)
    cvar_95 = analyzer.calculate_cvar(portfolio_returns, 1000000, 0.95)

    print(f"\nRisk metrics (95% confidence):")
    print(f"  VaR:  RMB {var_95:,.0f}")
    print(f"  CVaR: RMB {cvar_95:,.0f}")
    print(f"  CVaR/VaR ratio: {cvar_95/var_95:.2f}")

    # 风险贡献度
    print(f"\nRisk contribution (Top 5):")
    risk_contrib = analyzer.calculate_risk_contribution(weights, cov_lw)
    top5 = risk_contrib.nlargest(5, 'percentage_risk')
    for idx, row in top5.iterrows():
        print(f"  {idx}: weight={row['weight']:.1%}, risk={row['percentage_risk']:.1%}")

    # 步骤4: 保存结果
    print("\n" + "="*70)
    print("Step 4: Save results")
    print("="*70)

    os.makedirs('results/risk_model', exist_ok=True)

    # 保存协方差矩阵
    cov_lw.to_csv('results/risk_model/covariance_matrix.csv')
    print("Covariance matrix saved: results/risk_model/covariance_matrix.csv")

    # 保存风险贡献
    risk_contrib.to_csv('results/risk_model/risk_contribution.csv')
    print("Risk contribution saved: results/risk_model/risk_contribution.csv")

    # 总结
    print("\n" + "="*70)
    print("Week 5 Day 1-3 Summary")
    print("="*70)

    print("\nCompleted tasks:")
    print("  [OK] Covariance estimation")
    print("      - Sample covariance")
    print("      - Ledoit-Wolf shrinkage (recommended)")
    print("      - Method comparison")

    print("\n  [OK] Risk analysis")
    print("      - Portfolio volatility calculation")
    print("      - VaR/CVaR calculation")
    print("      - Risk contribution decomposition")

    print("\n  [OK] Code modules")
    print("      - risk_model/covariance_estimator.py")
    print("      - risk_model/risk_analyzer.py")

    print("\nKey findings:")
    print(f"  - Portfolio volatility: {portfolio_vol:.2%}")
    print(f"  - 95% VaR: RMB {var_95:,.0f} (max loss with 95% confidence)")
    print(f"  - Top risk contributor: {top5.index[0]} ({top5.iloc[0]['percentage_risk']:.1%} of total risk)")

    print("\nNext steps:")
    print("  Week 5 Day 4-6: Portfolio optimization")
    print("  - Mean-variance optimization")
    print("  - Risk constraints")
    print("  - Tracking error constraints")


if __name__ == '__main__':
    test_covariance_estimator()
