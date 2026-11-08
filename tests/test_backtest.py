"""
Week 3: 回测系统综合测试
"""
import sys
sys.path.insert(0, '.')

from backtest import BacktestEngine, MultiFactorStrategy, BuyAndHoldStrategy
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import os


def create_sample_data(n_stocks=10, n_days=252):
    """
    创建模拟数据用于测试

    Parameters:
    -----------
    n_stocks : int
        股票数量
    n_days : int
        交易日数量

    Returns:
    --------
    dict
        {股票代码: DataFrame}
    """
    print(f"\n生成模拟数据: {n_stocks}只股票, {n_days}个交易日")

    data_dict = {}
    base_date = datetime(2023, 1, 1)

    for i in range(n_stocks):
        stock_code = f'stock_{i:03d}'

        # 生成价格数据（带趋势和随机波动）
        trend = np.linspace(100, 120, n_days)
        noise = np.random.randn(n_days) * 2
        close = trend + noise

        # 生成OHLCV数据
        dates = [base_date + timedelta(days=j) for j in range(n_days)]
        high = close + np.random.uniform(0, 1, n_days)
        low = close - np.random.uniform(0, 1, n_days)
        open_price = close + np.random.randn(n_days) * 0.5
        volume = np.random.uniform(1e6, 1e7, n_days)

        df = pd.DataFrame({
            'datetime': dates,
            'open': open_price,
            'high': high,
            'low': low,
            'close': close,
            'volume': volume
        })

        df['datetime'] = pd.to_datetime(df['datetime'])
        df = df.set_index('datetime')

        data_dict[stock_code] = df

    return data_dict


def create_sample_factor_scores(data_dict):
    """
    创建模拟因子得分

    Parameters:
    -----------
    data_dict : dict
        股票数据字典

    Returns:
    --------
    pd.DataFrame
        因子得分矩阵（日期 × 股票）
    """
    print(f"生成模拟因子得分...")

    # 获取日期和股票列表
    stock_codes = list(data_dict.keys())
    dates = data_dict[stock_codes[0]].index

    # 生成随机因子得分（1-10分）
    scores = np.random.randint(1, 11, size=(len(dates), len(stock_codes)))

    df = pd.DataFrame(scores, index=dates, columns=stock_codes)

    return df


def test_backtest_engine():
    """测试回测引擎"""
    print("="*70)
    print("Week 3: Backtest System Test")
    print("="*70)

    # 步骤1: 创建模拟数据
    print("\n步骤1: 创建模拟数据")
    print("-"*70)

    data_dict = create_sample_data(n_stocks=10, n_days=252)
    factor_scores = create_sample_factor_scores(data_dict)

    print(f"数据准备完成")
    print(f"  股票数量: {len(data_dict)}")
    print(f"  交易日数: {len(factor_scores)}")

    # 步骤2: 测试多因子策略
    print("\n步骤2: 测试多因子选股策略")
    print("-"*70)

    engine1 = BacktestEngine(
        initial_cash=1000000,
        commission=0.0003,
        stamp_tax=0.001
    )

    # 添加数据
    for stock_code, data in data_dict.items():
        engine1.add_data(data, name=stock_code)

    # 添加策略
    engine1.add_strategy(
        MultiFactorStrategy,
        n_stocks=5,
        rebalance_days=20,
        factor_scores=factor_scores,
        verbose=False
    )

    # 添加分析器
    engine1.add_analyzer()

    # 运行回测
    results1 = engine1.run()

    # 获取性能
    performance1 = engine1.get_performance(results1)
    engine1.print_performance(performance1)

    # 步骤3: 测试买入持有策略（基准）
    print("\n步骤3: 测试买入持有策略（基准）")
    print("-"*70)

    engine2 = BacktestEngine(
        initial_cash=1000000,
        commission=0.0003
    )

    # 添加数据
    for stock_code, data in data_dict.items():
        engine2.add_data(data, name=stock_code)

    # 添加策略
    engine2.add_strategy(BuyAndHoldStrategy, verbose=False)

    # 添加分析器
    engine2.add_analyzer()

    # 运行回测
    results2 = engine2.run()

    # 获取性能
    performance2 = engine2.get_performance(results2)
    engine2.print_performance(performance2)

    # 步骤4: 策略对比
    print("\n步骤4: 策略对比")
    print("="*70)

    comparison = pd.DataFrame({
        '多因子策略': performance1,
        '买入持有': performance2
    }).T

    print("\n关键指标对比:")
    print(comparison[['pnl_pct', 'annual_return', 'sharpe_ratio', 'max_drawdown', 'win_rate']])

    # 计算超额收益
    excess_return = performance1['annual_return'] - performance2['annual_return']
    print(f"\n超额收益: {excess_return:.2f}%")

    # 步骤5: 保存结果
    print("\n步骤5: 保存结果")
    print("-"*70)

    # 保存详细结果
    comparison.to_csv('results/strategy_comparison.csv', encoding='utf-8-sig')
    print("策略对比结果已保存: results/strategy_comparison.csv")

    # 总结
    print("\n" + "="*70)
    print("Week 3 完成总结")
    print("="*70)

    print("\n已完成的功能:")
    print("  [OK] 回测引擎 (BacktestEngine)")
    print("      - 数据加载")
    print("      - 策略运行")
    print("      - 性能分析")
    print("      - 结果输出")

    print("\n  [OK] 策略实现")
    print("      - 多因子选股策略 (MultiFactorStrategy)")
    print("      - 买入持有策略 (BuyAndHoldStrategy)")

    print("\n  [OK] 性能指标")
    print("      - 收益率（总收益、年化收益）")
    print("      - 风险指标（夏普比率、最大回撤）")
    print("      - 交易统计（交易次数、胜率）")

    print("\n测试结果:")
    print(f"  多因子策略年化收益: {performance1.get('annual_return', 0):.2f}%")
    print(f"  基准策略年化收益: {performance2.get('annual_return', 0):.2f}%")
    print(f"  超额收益: {excess_return:.2f}%")

    print("\n下一步:")
    print("  - 使用真实数据进行回测")
    print("  - 参数优化")
    print("  - 结果可视化")
    print("  - Week 4: 基础策略完善")


if __name__ == '__main__':
    # 创建结果目录
    os.makedirs('results', exist_ok=True)

    # 运行测试
    test_backtest_engine()
