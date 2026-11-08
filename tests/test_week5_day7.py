"""
Week 5 Day 7: 风险控制策略完整回测
"""
import sys
sys.path.insert(0, '.')

import pandas as pd
import numpy as np
import os

from backtest import BacktestEngine, MultiFactorStrategy
from backtest.risk_controlled_strategy import RiskControlledStrategy
from utils.preprocessor import DataPreprocessor
from factors import MomentumFactors, TechnicalFactors
from analysis.factor_combination import FactorCombination


def load_and_prepare_data():
    """加载并准备真实数据"""
    print("="*70)
    print("Week 5 Day 7: Risk-Controlled Strategy Backtest")
    print("="*70)

    print("\nStep 1: Load real data")
    print("-"*70)

    # 检查数据
    data_path = 'data/raw/daily_test_sample.csv'
    if not os.path.exists(data_path):
        print(f"[Error] Data not found: {data_path}")
        return None, None

    # 加载数据
    df = pd.read_csv(data_path)
    df['trade_date'] = pd.to_datetime(df['trade_date'])
    df = df.sort_values(['ts_code', 'trade_date'])

    print(f"Loaded: {len(df)} records")
    print(f"Stocks: {df['ts_code'].nunique()}")
    print(f"Date range: {df['trade_date'].min()} to {df['trade_date'].max()}")

    # 按股票分组
    data_dict = {}
    for ts_code, group in df.groupby('ts_code'):
        stock_data = group.copy()
        stock_data = stock_data.rename(columns={'trade_date': 'datetime'})
        stock_data = stock_data.set_index('datetime')
        stock_data = stock_data[['open', 'high', 'low', 'close', 'vol']]
        stock_data = stock_data.rename(columns={'vol': 'volume'})

        if len(stock_data) >= 100:
            data_dict[ts_code] = stock_data

    print(f"Valid stocks: {len(data_dict)}")

    # 计算因子得分
    print("\nStep 2: Calculate factor scores")
    print("-"*70)

    stock_codes = list(data_dict.keys())
    all_dates = sorted(set([date for stock_data in data_dict.values() for date in stock_data.index]))

    # 计算动量因子
    momentum_20d = pd.DataFrame(index=all_dates, columns=stock_codes)
    volatility = pd.DataFrame(index=all_dates, columns=stock_codes)

    for ts_code, stock_data in data_dict.items():
        ret_20 = MomentumFactors.calculate_return_20d(stock_data['close'])
        momentum_20d[ts_code] = ret_20

        returns = stock_data['close'].pct_change()
        vol = TechnicalFactors.calculate_volatility(returns, window=20)
        volatility[ts_code] = vol

    # 数据预处理
    preprocessor = DataPreprocessor()
    factor_dict = {
        'momentum_20d': momentum_20d,
        'volatility': volatility
    }

    for factor_name, factor_data in factor_dict.items():
        for date in factor_data.index:
            factor_values = factor_data.loc[date]
            if factor_values.notna().sum() > 5:
                cleaned = preprocessor.remove_outliers(factor_values, method='mad')
                standardized = preprocessor.standardize(cleaned, method='zscore')
                factor_dict[factor_name].loc[date] = standardized

    # 因子合成
    print("Combining factors...")
    combiner = FactorCombination()
    combined_scores = pd.DataFrame(index=all_dates, columns=stock_codes)

    for date_idx, date in enumerate(all_dates):
        date_factors = {}
        for factor_name, factor_data in factor_dict.items():
            if date in factor_data.index:
                date_factors[factor_name] = factor_data.loc[date]

        if len(date_factors) > 0:
            factor_df = pd.DataFrame(date_factors)
            for col in factor_df.columns:
                values = factor_df[col]
                mean = values.mean()
                std = values.std()
                if std > 0:
                    factor_df[col] = (values - mean) / std
            combined = factor_df.mean(axis=1)
            combined_scores.loc[date] = combined

        if (date_idx + 1) % 200 == 0:
            print(f"  Progress: {date_idx + 1}/{len(all_dates)}")

    # 转换为得分
    score_matrix = pd.DataFrame(index=all_dates, columns=stock_codes)
    for date in all_dates:
        scores = combined_scores.loc[date]
        valid_scores = scores.dropna()
        if len(valid_scores) >= 5:
            try:
                quantiles = pd.qcut(valid_scores, q=10, labels=range(1, 11), duplicates='drop')
                score_matrix.loc[date, quantiles.index] = quantiles.astype(int)
            except:
                ranks = valid_scores.rank(pct=True)
                score_matrix.loc[date, ranks.index] = (ranks * 10).astype(int).clip(1, 10)

    print(f"Factor scores calculated: {score_matrix.shape}")

    return data_dict, score_matrix


def run_baseline_backtest(data_dict, factor_scores):
    """运行基础版回测"""
    print("\n" + "="*70)
    print("Step 3: Baseline strategy (Equal-weight)")
    print("="*70)

    engine = BacktestEngine(initial_cash=1000000, commission=0.0003)

    for ts_code, stock_data in data_dict.items():
        engine.add_data(stock_data, name=ts_code)

    engine.add_strategy(
        MultiFactorStrategy,
        n_stocks=5,
        rebalance_days=20,
        factor_scores=factor_scores,
        verbose=False
    )

    engine.add_analyzer()
    results = engine.run()
    performance = engine.get_performance(results)

    print("\nBaseline Performance:")
    print(f"  Final value: {performance['final_value']:,.0f}")
    print(f"  Total return: {performance.get('total_return', 0):.2f}%")
    print(f"  Annual return: {performance.get('annual_return', 0):.2f}%")
    print(f"  Max drawdown: {performance.get('max_drawdown', 0):.2f}%")

    sharpe = performance.get('sharpe_ratio')
    if sharpe is not None:
        print(f"  Sharpe ratio: {sharpe:.4f}")
    else:
        print(f"  Sharpe ratio: N/A")

    return performance


def run_risk_controlled_backtest(data_dict, factor_scores):
    """运行风险优化版回测"""
    print("\n" + "="*70)
    print("Step 4: Risk-controlled strategy (Optimized)")
    print("="*70)

    engine = BacktestEngine(initial_cash=1000000, commission=0.0003)

    for ts_code, stock_data in data_dict.items():
        engine.add_data(stock_data, name=ts_code)

    engine.add_strategy(
        RiskControlledStrategy,
        n_candidates=8,
        n_stocks=5,
        rebalance_days=20,
        factor_scores=factor_scores,
        risk_aversion=1.0,
        max_weight=0.25,
        use_optimization=True,
        optimization_method='mean_variance',
        verbose=False
    )

    engine.add_analyzer()
    results = engine.run()
    performance = engine.get_performance(results)

    print("\nRisk-Controlled Performance:")
    print(f"  Final value: {performance['final_value']:,.0f}")
    print(f"  Total return: {performance.get('total_return', 0):.2f}%")
    print(f"  Annual return: {performance.get('annual_return', 0):.2f}%")
    print(f"  Max drawdown: {performance.get('max_drawdown', 0):.2f}%")

    sharpe = performance.get('sharpe_ratio')
    if sharpe is not None:
        print(f"  Sharpe ratio: {sharpe:.4f}")
    else:
        print(f"  Sharpe ratio: N/A")

    return performance


def compare_results(baseline_perf, optimized_perf):
    """对比结果"""
    print("\n" + "="*70)
    print("Step 5: Performance comparison")
    print("="*70)

    comparison = pd.DataFrame({
        'Baseline (Equal-weight)': [
            baseline_perf.get('annual_return', 0),
            baseline_perf.get('max_drawdown', 0),
            baseline_perf.get('sharpe_ratio') if baseline_perf.get('sharpe_ratio') is not None else 0,
            baseline_perf.get('total_trades', 0)
        ],
        'Risk-Controlled (Optimized)': [
            optimized_perf.get('annual_return', 0),
            optimized_perf.get('max_drawdown', 0),
            optimized_perf.get('sharpe_ratio') if optimized_perf.get('sharpe_ratio') is not None else 0,
            optimized_perf.get('total_trades', 0)
        ]
    }, index=['Annual Return (%)', 'Max Drawdown (%)', 'Sharpe Ratio', 'Total Trades'])

    print("\n" + comparison.to_string())

    # 计算改善
    annual_return_improve = optimized_perf.get('annual_return', 0) - baseline_perf.get('annual_return', 0)

    baseline_sharpe = baseline_perf.get('sharpe_ratio') if baseline_perf.get('sharpe_ratio') is not None else 0
    optimized_sharpe = optimized_perf.get('sharpe_ratio') if optimized_perf.get('sharpe_ratio') is not None else 0

    if baseline_sharpe != 0:
        sharpe_improve_pct = (optimized_sharpe - baseline_sharpe) / baseline_sharpe * 100
    else:
        sharpe_improve_pct = 0

    print(f"\nImprovements:")
    print(f"  Annual return: {annual_return_improve:+.2f}%")
    if baseline_sharpe != 0:
        print(f"  Sharpe ratio: {sharpe_improve_pct:+.1f}%")

    # 保存结果
    os.makedirs('results/risk_model', exist_ok=True)
    comparison.to_csv('results/risk_model/strategy_comparison.csv')
    print("\nResults saved: results/risk_model/strategy_comparison.csv")

    return comparison


def main():
    """主函数"""
    # 加载数据
    data_dict, factor_scores = load_and_prepare_data()

    if data_dict is None:
        print("\n[Error] Cannot proceed without data")
        return

    # 基础版回测
    baseline_perf = run_baseline_backtest(data_dict, factor_scores)

    # 风险优化版回测
    optimized_perf = run_risk_controlled_backtest(data_dict, factor_scores)

    # 对比
    comparison = compare_results(baseline_perf, optimized_perf)

    # 总结
    print("\n" + "="*70)
    print("Week 5 Complete Summary")
    print("="*70)

    print("\nWeek 5 achievements:")
    print("  [OK] Day 1-3: Covariance estimation & risk analysis")
    print("  [OK] Day 4-6: Portfolio optimization")
    print("  [OK] Day 7: Integration with backtest system")

    print("\nCode modules created:")
    print("  - risk_model/covariance_estimator.py")
    print("  - risk_model/risk_analyzer.py")
    print("  - risk_model/portfolio_optimizer.py")
    print("  - backtest/risk_controlled_strategy.py")

    print("\nNext steps:")
    print("  Week 6: Further optimization and analysis")
    print("  - Fine-tune risk parameters")
    print("  - Add more constraints")
    print("  - Visualization and reporting")


if __name__ == '__main__':
    main()
