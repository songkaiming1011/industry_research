"""
Week 4: 基础策略完善 - 真实数据回测
"""
import sys
sys.path.insert(0, '.')

import pandas as pd
import numpy as np
from datetime import datetime
import os

from utils.data_loader import DataLoader
from utils.preprocessor import DataPreprocessor
from factors import ValueFactors, GrowthFactors, MomentumFactors, TechnicalFactors
from analysis.factor_combination import FactorCombination
from backtest import BacktestEngine, MultiFactorStrategy


def load_real_data():
    """
    加载真实数据

    Returns:
    --------
    dict
        {股票代码: DataFrame}
    """
    print("\n" + "="*70)
    print("步骤1: 加载真实数据")
    print("="*70)

    # 检查测试数据是否存在
    test_data_path = 'data/raw/daily_test_sample.csv'

    if not os.path.exists(test_data_path):
        print(f"[错误] 测试数据不存在: {test_data_path}")
        print("请先运行数据下载脚本: python scripts/download_data_simple.py")
        return None

    # 加载数据
    print(f"加载数据: {test_data_path}")
    df = pd.read_csv(test_data_path)

    print(f"原始数据: {len(df)} 条记录")
    print(f"股票数量: {df['ts_code'].nunique()} 只")
    print(f"日期范围: {df['trade_date'].min()} - {df['trade_date'].max()}")

    # 数据预处理
    df['trade_date'] = pd.to_datetime(df['trade_date'])
    df = df.sort_values(['ts_code', 'trade_date'])

    # 按股票分组
    data_dict = {}
    for ts_code, group in df.groupby('ts_code'):
        # 重命名列以匹配backtrader格式
        stock_data = group.copy()
        stock_data = stock_data.rename(columns={
            'trade_date': 'datetime'
        })

        # 设置索引
        stock_data = stock_data.set_index('datetime')

        # 只保留需要的列
        stock_data = stock_data[['open', 'high', 'low', 'close', 'vol']]
        stock_data = stock_data.rename(columns={'vol': 'volume'})

        # 过滤掉数据不足的股票
        if len(stock_data) >= 100:
            data_dict[ts_code] = stock_data

    print(f"\n过滤后股票数量: {len(data_dict)} 只")

    return data_dict


def calculate_factors(data_dict):
    """
    计算因子值

    Parameters:
    -----------
    data_dict : dict
        股票数据字典

    Returns:
    --------
    pd.DataFrame
        因子得分矩阵（日期 × 股票）
    """
    print("\n" + "="*70)
    print("步骤2: 计算因子值")
    print("="*70)

    # 获取所有股票和日期
    stock_codes = list(data_dict.keys())
    all_dates = sorted(set([date for stock_data in data_dict.values()
                           for date in stock_data.index]))

    print(f"计算范围: {len(stock_codes)}只股票 × {len(all_dates)}个交易日")

    # 创建因子矩阵
    factor_dict = {}

    # 计算动量因子（基于价格数据）
    print("\n计算动量因子...")
    momentum_20d = pd.DataFrame(index=all_dates, columns=stock_codes)
    momentum_60d = pd.DataFrame(index=all_dates, columns=stock_codes)
    volatility = pd.DataFrame(index=all_dates, columns=stock_codes)

    for ts_code, stock_data in data_dict.items():
        # 20日收益率
        ret_20 = MomentumFactors.calculate_return_20d(stock_data['close'])
        momentum_20d[ts_code] = ret_20

        # 60日收益率
        ret_60 = MomentumFactors.calculate_return_60d(stock_data['close'])
        momentum_60d[ts_code] = ret_60

        # 波动率
        returns = stock_data['close'].pct_change()
        vol = TechnicalFactors.calculate_volatility(returns, window=20)
        volatility[ts_code] = vol

    factor_dict['momentum_20d'] = momentum_20d
    factor_dict['momentum_60d'] = momentum_60d
    factor_dict['volatility'] = volatility

    print(f"  动量因子计算完成: 3个因子")

    # 数据预处理
    print("\n数据预处理...")
    preprocessor = DataPreprocessor()

    for factor_name, factor_data in factor_dict.items():
        # 去极值和标准化
        for date in factor_data.index:
            factor_values = factor_data.loc[date]
            if factor_values.notna().sum() > 5:  # 至少5个有效值
                cleaned = preprocessor.remove_outliers(factor_values, method='mad')
                standardized = preprocessor.standardize(cleaned, method='zscore')
                factor_dict[factor_name].loc[date] = standardized

    print(f"  预处理完成")

    # 因子合成
    print("\n因子合成...")
    combiner = FactorCombination()

    # 创建综合因子得分（静默模式）
    combined_scores = pd.DataFrame(index=all_dates, columns=stock_codes)

    # 静默合成因子（不打印每次的日志）
    for date_idx, date in enumerate(all_dates):
        # 获取该日期所有因子值
        date_factors = {}
        for factor_name, factor_data in factor_dict.items():
            if date in factor_data.index:
                date_factors[factor_name] = factor_data.loc[date]

        if len(date_factors) > 0:
            # 等权合成（直接计算，不调用combiner以避免日志）
            factor_df = pd.DataFrame(date_factors)
            # 标准化
            for col in factor_df.columns:
                values = factor_df[col]
                mean = values.mean()
                std = values.std()
                if std > 0:
                    factor_df[col] = (values - mean) / std
            # 平均
            combined = factor_df.mean(axis=1)
            combined_scores.loc[date] = combined

        # 进度提示
        if (date_idx + 1) % 200 == 0:
            print(f"  进度: {date_idx + 1}/{len(all_dates)} 天")

    # 转换为1-10分
    score_matrix = pd.DataFrame(index=all_dates, columns=stock_codes)

    for date in all_dates:
        scores = combined_scores.loc[date]
        valid_scores = scores.dropna()

        if len(valid_scores) >= 5:
            # 分为10组
            try:
                quantiles = pd.qcut(valid_scores, q=10, labels=range(1, 11), duplicates='drop')
                score_matrix.loc[date, quantiles.index] = quantiles.astype(int)
            except:
                # 如果分组失败，使用排名
                ranks = valid_scores.rank(pct=True)
                score_matrix.loc[date, ranks.index] = (ranks * 10).astype(int).clip(1, 10)

    print(f"  因子合成完成")
    print(f"  综合因子得分矩阵: {score_matrix.shape}")

    return score_matrix


def run_backtest(data_dict, factor_scores, n_stocks=5, rebalance_days=20):
    """
    运行回测

    Parameters:
    -----------
    data_dict : dict
        股票数据字典
    factor_scores : pd.DataFrame
        因子得分矩阵
    n_stocks : int
        持仓数量
    rebalance_days : int
        调仓周期

    Returns:
    --------
    tuple
        (performance, results)
    """
    print("\n" + "="*70)
    print(f"步骤3: 运行回测 (持仓{n_stocks}只, 调仓{rebalance_days}天)")
    print("="*70)

    # 创建回测引擎
    engine = BacktestEngine(
        initial_cash=1000000,
        commission=0.0003,
        stamp_tax=0.001
    )

    # 添加数据
    for ts_code, stock_data in data_dict.items():
        engine.add_data(stock_data, name=ts_code)

    # 添加策略
    engine.add_strategy(
        MultiFactorStrategy,
        n_stocks=n_stocks,
        rebalance_days=rebalance_days,
        factor_scores=factor_scores,
        verbose=False
    )

    # 添加分析器
    engine.add_analyzer()

    # 运行回测
    results = engine.run()

    # 获取性能
    performance = engine.get_performance(results)

    return performance, engine


def parameter_optimization(data_dict, factor_scores):
    """
    参数优化

    Parameters:
    -----------
    data_dict : dict
        股票数据字典
    factor_scores : pd.DataFrame
        因子得分矩阵
    """
    print("\n" + "="*70)
    print("步骤4: 参数优化")
    print("="*70)

    # 测试不同参数组合
    param_combinations = [
        {'n_stocks': 3, 'rebalance_days': 10},
        {'n_stocks': 3, 'rebalance_days': 20},
        {'n_stocks': 5, 'rebalance_days': 10},
        {'n_stocks': 5, 'rebalance_days': 20},
        {'n_stocks': 8, 'rebalance_days': 20},
    ]

    results_list = []

    for params in param_combinations:
        print(f"\n测试参数: {params}")
        performance, _ = run_backtest(
            data_dict,
            factor_scores,
            n_stocks=params['n_stocks'],
            rebalance_days=params['rebalance_days']
        )

        result = {
            'n_stocks': params['n_stocks'],
            'rebalance_days': params['rebalance_days'],
            'annual_return': performance.get('annual_return', 0),
            'sharpe_ratio': performance.get('sharpe_ratio', 0) if performance.get('sharpe_ratio') is not None else 0,
            'max_drawdown': performance.get('max_drawdown', 0),
            'win_rate': performance.get('win_rate', 0)
        }

        results_list.append(result)

        sharpe = result['sharpe_ratio']
        print(f"  年化收益: {result['annual_return']:.2f}%")
        print(f"  夏普比率: {sharpe if sharpe != 0 else 'N/A'}")
        print(f"  最大回撤: {result['max_drawdown']:.2f}%")

    # 汇总结果
    results_df = pd.DataFrame(results_list)

    print("\n" + "="*70)
    print("参数优化结果汇总")
    print("="*70)
    print(results_df.to_string(index=False))

    # 找出最优参数
    best_idx = results_df['sharpe_ratio'].idxmax()
    best_params = results_df.loc[best_idx]

    print(f"\n最优参数（基于夏普比率）:")
    print(f"  持仓数量: {int(best_params['n_stocks'])}")
    print(f"  调仓周期: {int(best_params['rebalance_days'])}天")
    print(f"  年化收益: {best_params['annual_return']:.2f}%")
    print(f"  夏普比率: {best_params['sharpe_ratio']:.4f}")

    # 保存结果
    results_df.to_csv('results/parameter_optimization.csv', index=False, encoding='utf-8-sig')
    print(f"\n参数优化结果已保存: results/parameter_optimization.csv")

    return results_df, best_params


def main():
    """主函数"""
    print("="*70)
    print("Week 4: 基础策略完善 - 真实数据回测")
    print("="*70)

    # 步骤1: 加载真实数据
    data_dict = load_real_data()

    if data_dict is None or len(data_dict) == 0:
        print("\n[错误] 无法加载数据，请先运行数据下载脚本")
        return

    # 步骤2: 计算因子
    factor_scores = calculate_factors(data_dict)

    # 步骤3: 参数优化
    optimization_results, best_params = parameter_optimization(data_dict, factor_scores)

    # 步骤4: 使用最优参数运行最终回测
    print("\n" + "="*70)
    print("步骤5: 最终回测（最优参数）")
    print("="*70)

    final_performance, final_engine = run_backtest(
        data_dict,
        factor_scores,
        n_stocks=int(best_params['n_stocks']),
        rebalance_days=int(best_params['rebalance_days'])
    )

    final_engine.print_performance(final_performance)

    # 总结
    print("\n" + "="*70)
    print("Week 4 完成总结")
    print("="*70)

    print("\n已完成的任务:")
    print("  [OK] 真实数据加载")
    print(f"      - 股票数量: {len(data_dict)}")
    print(f"      - 数据完整性检查")

    print("\n  [OK] 因子计算")
    print("      - 动量因子（20日、60日收益率）")
    print("      - 技术因子（波动率）")
    print("      - 因子预处理（去极值、标准化）")
    print("      - 因子合成（等权）")

    print("\n  [OK] 参数优化")
    print("      - 测试5组参数组合")
    print("      - 基于夏普比率选择最优参数")

    print("\n  [OK] 最终回测")
    print(f"      - 最优持仓数量: {int(best_params['n_stocks'])}")
    print(f"      - 最优调仓周期: {int(best_params['rebalance_days'])}天")
    print(f"      - 年化收益率: {final_performance.get('annual_return', 0):.2f}%")

    sharpe = final_performance.get('sharpe_ratio', 0)
    if sharpe is not None and sharpe != 0:
        print(f"      - 夏普比率: {sharpe:.4f}")
    else:
        print(f"      - 夏普比率: N/A (收益波动不足)")

    print("\n下一步:")
    print("  Week 5: 风险模型开发")
    print("  - 协方差矩阵估计")
    print("  - 组合优化（均值-方差优化）")
    print("  - 风险预算")


if __name__ == '__main__':
    # 确保目录存在
    os.makedirs('results', exist_ok=True)

    # 运行主函数
    main()
