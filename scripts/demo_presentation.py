"""
答辩演示脚本 - 命令行版本
快速展示项目核心功能
"""
import sys
sys.path.insert(0, '.')

import pandas as pd
import numpy as np
import os
import time


def print_header(title):
    """打印标题"""
    print("\n" + "="*70)
    print(title.center(70))
    print("="*70 + "\n")


def demo_data_loading():
    """演示1：数据加载"""
    print_header("演示1：数据加载与预处理")

    data_path = 'data/raw/daily_test_sample.csv'
    df = pd.read_csv(data_path)
    df['trade_date'] = pd.to_datetime(df['trade_date'])

    print(f"✓ 数据规模：{len(df):,} 条记录")
    print(f"✓ 股票数量：{df['ts_code'].nunique()} 只")
    print(f"✓ 时间跨度：{df['trade_date'].min().date()} 至 {df['trade_date'].max().date()}")

    print("\n样例数据（前5行）：")
    print(df.head()[['ts_code', 'trade_date', 'open', 'high', 'low', 'close', 'vol']].to_string())

    input("\n按Enter继续...")


def demo_factor_calculation():
    """演示2：因子计算"""
    print_header("演示2：因子计算")

    from factors import MomentumFactors, TechnicalFactors

    # 加载数据
    data_path = 'data/raw/daily_test_sample.csv'
    df = pd.read_csv(data_path)
    df['trade_date'] = pd.to_datetime(df['trade_date'])

    # 选择一只股票
    stock_code = df['ts_code'].iloc[0]
    stock_data = df[df['ts_code'] == stock_code].sort_values('trade_date')
    stock_data = stock_data.set_index('trade_date')

    print(f"选择股票：{stock_code}")

    # 计算因子
    print("\n计算动量因子...")
    momentum_20d = MomentumFactors.calculate_return_20d(stock_data['close'])
    print(f"  ✓ 20日动量：最新值 = {momentum_20d.iloc[-1]:.4f}")

    print("\n计算技术因子...")
    returns = stock_data['close'].pct_change()
    volatility = TechnicalFactors.calculate_volatility(returns, window=20)
    print(f"  ✓ 波动率：最新值 = {volatility.iloc[-1]:.4f}")

    print("\n因子统计：")
    stats = pd.DataFrame({
        '20日动量': momentum_20d.describe(),
        '波动率': volatility.describe()
    })
    print(stats.to_string())

    input("\n按Enter继续...")


def demo_risk_model():
    """演示3：风险模型"""
    print_header("演示3：风险模型（核心创新）")

    from risk_model import CovarianceEstimator, PortfolioOptimizer, RiskAnalyzer

    # 生成模拟数据
    np.random.seed(42)
    n_stocks = 10
    n_days = 252

    returns = pd.DataFrame(
        np.random.randn(n_days, n_stocks) * 0.02,
        columns=[f'stock_{i}' for i in range(n_stocks)]
    )

    print(f"使用 {n_stocks} 只股票，{n_days} 天数据")

    # 协方差估计
    print("\n步骤1：协方差估计（Ledoit-Wolf方法）")
    estimator = CovarianceEstimator(method='shrinkage')
    cov_matrix = estimator.estimate(returns, window=252)
    print(f"  ✓ 协方差矩阵：{cov_matrix.shape}")

    # 组合优化
    print("\n步骤2：组合优化")
    expected_returns = pd.Series(
        np.random.randn(n_stocks) * 0.05 + 0.12,
        index=[f'stock_{i}' for i in range(n_stocks)]
    )

    optimizer = PortfolioOptimizer()
    analyzer = RiskAnalyzer()

    # 等权配置
    equal_weights = np.ones(n_stocks) / n_stocks
    equal_vol = analyzer.calculate_portfolio_volatility(equal_weights, cov_matrix)
    equal_ret = (expected_returns * equal_weights).sum()
    equal_sharpe = (equal_ret - 0.03) / equal_vol

    print(f"\n  等权配置：")
    print(f"    预期收益：{equal_ret:.2%}")
    print(f"    波动率：{equal_vol:.2%}")
    print(f"    夏普比率：{equal_sharpe:.4f}")

    # 优化配置
    opt_weights = optimizer.optimize_mean_variance(
        expected_returns=expected_returns,
        cov_matrix=cov_matrix,
        risk_aversion=1.0,
        constraints={'max_weight': 0.2}
    )
    opt_vol = analyzer.calculate_portfolio_volatility(opt_weights, cov_matrix)
    opt_ret = (expected_returns * opt_weights).sum()
    opt_sharpe = (opt_ret - 0.03) / opt_vol

    print(f"\n  优化配置（均值-方差）：")
    print(f"    预期收益：{opt_ret:.2%}")
    print(f"    波动率：{opt_vol:.2%}")
    print(f"    夏普比率：{opt_sharpe:.4f}")

    print(f"\n  改善：")
    print(f"    夏普比率提升：{(opt_sharpe - equal_sharpe) / equal_sharpe * 100:+.1f}%")

    input("\n按Enter继续...")


def demo_backtest_results():
    """演示4：回测结果"""
    print_header("演示4：回测结果对比")

    results_path = 'results/risk_model/strategy_comparison.csv'

    if os.path.exists(results_path):
        results = pd.read_csv(results_path, index_col=0)
        print("策略对比结果：\n")
        print(results.to_string())

        print("\n关键发现：")
        best_col = results.loc['Sharpe Ratio'].idxmax()
        best_sharpe = results.loc['Sharpe Ratio'].max()
        print(f"  ✓ 最优策略：{best_col}")
        print(f"  ✓ 最高夏普比率：{best_sharpe:.4f}")
    else:
        print("回测结果文件不存在")
        print("请先运行：python tests/test_week5_day7.py")

    input("\n按Enter继续...")


def demo_project_summary():
    """演示5：项目总结"""
    print_header("演示5：项目总结")

    print("✓ 项目规模：")
    print("  - Python文件：39个")
    print("  - 代码行数：8,965行")
    print("  - 完成周次：Week 1-5 (62.5%)")

    print("\n✓ 核心功能：")
    print("  - 数据获取与预处理")
    print("  - 5大类20个因子计算")
    print("  - 因子有效性检验（IC分析、分层回测）")
    print("  - 回测系统（Backtrader引擎）")
    print("  - 风险模型（协方差估计+组合优化）")

    print("\n✓ 技术亮点：")
    print("  - Ledoit-Wolf协方差收缩估计")
    print("  - 凸优化（cvxpy）求解")
    print("  - 模块化设计、可扩展")

    print("\n✓ 创新点：")
    print("  - 从等权配置升级到优化配置")
    print("  - 风险调整收益最大化")
    print("  - 完整的风险管理体系")

    print("\n✓ 适用场景：")
    print("  - 人工智能课程设计 ⭐⭐⭐⭐⭐")
    print("  - 求职面试项目 ⭐⭐⭐⭐⭐")
    print("  - 量化金融学习 ⭐⭐⭐⭐⭐")


def main():
    """主函数"""
    print("\n" + "="*70)
    print("股票多因子选股策略 - 答辩演示脚本".center(70))
    print("="*70)

    print("\n演示内容：")
    print("  1. 数据加载与预处理")
    print("  2. 因子计算")
    print("  3. 风险模型（核心创新）")
    print("  4. 回测结果对比")
    print("  5. 项目总结")

    input("\n按Enter开始演示...")

    try:
        demo_data_loading()
        demo_factor_calculation()
        demo_risk_model()
        demo_backtest_results()
        demo_project_summary()

        print("\n" + "="*70)
        print("演示完成！".center(70))
        print("="*70 + "\n")

    except KeyboardInterrupt:
        print("\n\n演示中断")
    except Exception as e:
        print(f"\n错误：{str(e)}")


if __name__ == '__main__':
    main()
