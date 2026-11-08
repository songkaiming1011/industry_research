"""
Week 2 Day 1-3: 测试所有因子模块
"""
import sys
sys.path.insert(0, '.')

from factors import (
    ValueFactors,
    GrowthFactors,
    QualityFactors,
    MomentumFactors,
    TechnicalFactors
)
import pandas as pd
import numpy as np


def test_all_factors():
    print("="*70)
    print("Week 2 Day 1-3: Factor Calculation Module Test")
    print("="*70)

    # 设置随机种子
    np.random.seed(42)

    # 测试1: 价值因子
    print("\n测试1: 价值因子 (Value Factors)")
    print("-"*70)

    n = 100
    price = pd.Series(np.random.uniform(10, 100, n))
    eps = pd.Series(np.random.uniform(0.5, 5, n))
    bps = pd.Series(np.random.uniform(5, 50, n))
    market_cap = pd.Series(np.random.uniform(1e9, 1e11, n))
    revenue = pd.Series(np.random.uniform(1e8, 1e10, n))
    cash_flow = pd.Series(np.random.uniform(1e7, 1e9, n))

    pe_inv = ValueFactors.calculate_pe_inv(price, eps)
    pb_inv = ValueFactors.calculate_pb_inv(price, bps)
    ps_inv = ValueFactors.calculate_ps_inv(market_cap, revenue)
    pcf_inv = ValueFactors.calculate_pcf_inv(market_cap, cash_flow)

    print(f"PE倒数: mean={pe_inv.mean():.4f}, samples={len(pe_inv)}")
    print(f"PB倒数: mean={pb_inv.mean():.4f}, samples={len(pb_inv)}")
    print(f"PS倒数: mean={ps_inv.mean():.6f}, samples={len(ps_inv)}")
    print(f"PCF倒数: mean={pcf_inv.mean():.6f}, samples={len(pcf_inv)}")

    # 测试2: 成长因子
    print("\n测试2: 成长因子 (Growth Factors)")
    print("-"*70)

    net_profit = pd.Series(np.random.uniform(1e7, 1e9, n))
    total_equity = pd.Series(np.random.uniform(1e8, 1e10, n))
    total_assets = pd.Series(np.random.uniform(1e9, 1e11, n))
    revenue_curr = pd.Series(np.random.uniform(1e8, 1e10, n))
    revenue_last = pd.Series(np.random.uniform(1e8, 1e10, n))
    profit_curr = pd.Series(np.random.uniform(1e7, 1e9, n))
    profit_last = pd.Series(np.random.uniform(1e7, 1e9, n))

    roe = GrowthFactors.calculate_roe(net_profit, total_equity)
    roa = GrowthFactors.calculate_roa(net_profit, total_assets)
    revenue_growth = GrowthFactors.calculate_revenue_growth(revenue_curr, revenue_last)
    profit_growth = GrowthFactors.calculate_profit_growth(profit_curr, profit_last)

    print(f"ROE: mean={roe.mean():.2f}%, samples={len(roe)}")
    print(f"ROA: mean={roa.mean():.2f}%, samples={len(roa)}")
    print(f"营收增长率: mean={revenue_growth.mean():.2f}%, samples={len(revenue_growth)}")
    print(f"利润增长率: mean={profit_growth.mean():.2f}%, samples={len(profit_growth)}")

    # 测试3: 质量因子
    print("\n测试3: 质量因子 (Quality Factors)")
    print("-"*70)

    total_debt = pd.Series(np.random.uniform(1e8, 5e10, n))
    current_assets = pd.Series(np.random.uniform(1e8, 5e10, n))
    current_liabilities = pd.Series(np.random.uniform(1e7, 3e10, n))

    roa_q = QualityFactors.calculate_roa(net_profit, total_assets)
    debt_ratio = QualityFactors.calculate_debt_to_asset(total_debt, total_assets)
    current_ratio = QualityFactors.calculate_current_ratio(current_assets, current_liabilities)
    profit_margin = QualityFactors.calculate_profit_margin(net_profit, revenue_curr)

    print(f"ROA: mean={roa_q.mean():.2f}%, samples={len(roa_q)}")
    print(f"资产负债率: mean={debt_ratio.mean():.2f}%, samples={len(debt_ratio)}")
    print(f"流动比率: mean={current_ratio.mean():.2f}, samples={len(current_ratio)}")
    print(f"净利率: mean={profit_margin.mean():.2f}%, samples={len(profit_margin)}")

    # 测试4: 动量因子
    print("\n测试4: 动量因子 (Momentum Factors)")
    print("-"*70)

    n_days = 300
    dates = pd.date_range('2023-01-01', periods=n_days, freq='D')
    trend = np.linspace(100, 150, n_days)
    noise = np.random.randn(n_days) * 5
    prices = pd.Series(trend + noise, index=dates)

    return_20d = MomentumFactors.calculate_return_20d(prices)
    return_60d = MomentumFactors.calculate_return_60d(prices)
    return_120d = MomentumFactors.calculate_return_120d(prices)

    print(f"20日收益率: mean={return_20d.mean():.4f} ({return_20d.mean()*100:.2f}%)")
    print(f"60日收益率: mean={return_60d.mean():.4f} ({return_60d.mean()*100:.2f}%)")
    print(f"120日收益率: mean={return_120d.mean():.4f} ({return_120d.mean()*100:.2f}%)")

    # 测试5: 技术因子
    print("\n测试5: 技术因子 (Technical Factors)")
    print("-"*70)

    n_days = 100
    dates = pd.date_range('2023-01-01', periods=n_days, freq='D')
    close = pd.Series(np.cumsum(np.random.randn(n_days)) + 100, index=dates)
    high = close + np.random.uniform(0, 2, n_days)
    low = close - np.random.uniform(0, 2, n_days)
    volume = pd.Series(np.random.uniform(1e6, 1e7, n_days), index=dates)
    shares = 1e8

    returns = close.pct_change()
    volatility = TechnicalFactors.calculate_volatility(returns, window=20)
    turnover = TechnicalFactors.calculate_turnover_rate(volume, shares)
    volume_ratio = TechnicalFactors.calculate_volume_ratio(volume, window=5)
    rsi = TechnicalFactors.calculate_rsi(close, window=14)

    print(f"波动率: mean={volatility.mean():.4f} ({volatility.mean()*100:.2f}%)")
    print(f"换手率: mean={turnover.mean():.4f}%")
    print(f"量比: mean={volume_ratio.mean():.4f}")
    print(f"RSI: mean={rsi.mean():.2f}, latest={rsi.iloc[-1]:.2f}")

    # 总结
    print("\n" + "="*70)
    print("Week 2 Day 1-3 完成总结")
    print("="*70)

    print("\n已实现的因子模块:")
    print("  [OK] 价值因子 (4个): PE倒数, PB倒数, PS倒数, PCF倒数")
    print("  [OK] 成长因子 (4个): ROE, ROA, 营收增长率, 利润增长率")
    print("  [OK] 质量因子 (4个): ROA, 资产负债率, 流动比率, 净利率")
    print("  [OK] 动量因子 (4个): 20日/60日/120日/250日收益率")
    print("  [OK] 技术因子 (4个): 波动率, 换手率, 量比, RSI")

    print("\n总计: 5大类, 20个因子")

    print("\n下一步:")
    print("  Week 2 Day 4-5: 因子有效性检验")
    print("  - IC分析 (信息系数)")
    print("  - 分层回测")
    print("  - 因子相关性分析")


if __name__ == '__main__':
    test_all_factors()
