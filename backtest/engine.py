# backtest/engine.py
# 股票多因子选股策略 - 回测引擎

import backtrader as bt
import pandas as pd
import numpy as np
from datetime import datetime
import os
import sys
from pathlib import Path

# 添加项目根目录
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

# 导入回测系统修复器
from scripts.fix_backtest_system import BacktestSystemFixer


class BacktestEngine:
    """
    回测引擎

    功能：
    1. 数据加载
    2. 策略运行
    3. 性能分析
    4. 结果输出
    """

    def __init__(self, initial_cash=1000000, commission=0.0003,
                 stamp_tax=0.001, slippage=0.0001,
                 enable_time_validation=True, enable_cost_analysis=True):
        """
        初始化回测引擎

        Parameters:
        -----------
        initial_cash : float
            初始资金（默认100万）
        commission : float
            手续费率（默认万3）
        stamp_tax : float
            印花税率（默认千1，仅卖出）
        slippage : float
            滑点（默认万1）
        enable_time_validation : bool
            是否启用时间对齐验证
        enable_cost_analysis : bool
            是否启用交易成本分析
        """
        self.cerebro = bt.Cerebro()
        self.initial_cash = initial_cash
        self.commission = commission
        self.stamp_tax = stamp_tax
        self.slippage = slippage
        self.enable_time_validation = enable_time_validation
        self.enable_cost_analysis = enable_cost_analysis

        # 初始化回测系统修复器
        self.fixer = BacktestSystemFixer()

        # 设置初始资金
        self.cerebro.broker.setcash(initial_cash)

        # 设置手续费
        self.cerebro.broker.setcommission(
            commission=commission,
            # stocklike=True,
            # percabs=False
        )

        print(f"[BacktestEngine] 回测引擎初始化完成")
        print(f"  初始资金: {initial_cash:,.0f}")
        print(f"  手续费率: {commission*10000:.1f}bp")
        print(f"  印花税率: {stamp_tax*10000:.1f}bp (仅卖出)")
        print(f"  滑点: {slippage*10000:.1f}bp")
        print(f"  时间对齐验证: {'启用' if enable_time_validation else '禁用'}")
        print(f"  交易成本分析: {'启用' if enable_cost_analysis else '禁用'}")

    def add_data(self, data, name):
        """
        添加数据源

        Parameters:
        -----------
        data : pd.DataFrame
            OHLCV数据，索引必须是datetime，列包含：open, high, low, close, volume
        name : str
            股票代码
        """
        # 确保数据格式正确
        df = data.copy()

        # 如果索引不是datetime，尝试转换
        if not isinstance(df.index, pd.DatetimeIndex):
            if 'datetime' in df.columns:
                df = df.set_index('datetime')
            else:
                raise ValueError("数据必须有datetime索引或datetime列")

        # 转换为Backtrader数据格式
        bt_data = bt.feeds.PandasData(
            dataname=df,
            datetime=None,  # 使用索引作为datetime
            open='open',
            high='high',
            low='low',
            close='close',
            volume='volume',
            openinterest=-1
        )

        # 添加到cerebro
        self.cerebro.adddata(bt_data, name=name)

    def add_strategy(self, strategy_class, **kwargs):
        """
        添加策略

        Parameters:
        -----------
        strategy_class : class
            策略类
        **kwargs : dict
            策略参数
        """
        self.cerebro.addstrategy(strategy_class, **kwargs)
        print(f"[BacktestEngine] 已添加策略: {strategy_class.__name__}")

    def add_analyzer(self):
        """添加分析器"""
        # 收益分析
        self.cerebro.addanalyzer(bt.analyzers.Returns, _name='returns')

        # 夏普比率
        self.cerebro.addanalyzer(bt.analyzers.SharpeRatio, _name='sharpe',
                                riskfreerate=0.03, annualize=True)

        # 回撤分析
        self.cerebro.addanalyzer(bt.analyzers.DrawDown, _name='drawdown')

        # 交易分析
        self.cerebro.addanalyzer(bt.analyzers.TradeAnalyzer, _name='trades')

        print(f"[BacktestEngine] 已添加性能分析器")

    def validate_time_alignment(self, factor_data, price_data):
        """
        验证时间对齐（避免未来函数）

        Parameters:
        -----------
        factor_data : pd.DataFrame
            因子数据
        price_data : pd.DataFrame
            价格数据

        Returns:
        --------
        dict
            验证报告
        """
        if not self.enable_time_validation:
            print("[BacktestEngine] 时间对齐验证已禁用")
            return {'passed': True, 'issues': [], 'warnings': []}

        print("\n[BacktestEngine] 执行时间对齐验证...")
        report = self.fixer.validate_time_alignment(factor_data, price_data)

        if not report['passed']:
            print("[Warning] 时间对齐验证未通过！请检查因子数据。")

        return report

    def split_train_test(self, data, test_ratio=0.3):
        """
        样本内外划分

        Parameters:
        -----------
        data : pd.DataFrame
            完整数据
        test_ratio : float
            测试集比例

        Returns:
        --------
        tuple
            (train_data, test_data)
        """
        print("\n[BacktestEngine] 执行样本内外划分...")
        return self.fixer.split_train_test(data, test_ratio)

    def analyze_transaction_costs(self, trades_df):
        """
        分析交易成本

        Parameters:
        -----------
        trades_df : pd.DataFrame
            交易记录

        Returns:
        --------
        pd.DataFrame
            包含成本分析的交易记录
        """
        if not self.enable_cost_analysis:
            print("[BacktestEngine] 交易成本分析已禁用")
            return trades_df

        print("\n[BacktestEngine] 执行交易成本分析...")
        return self.fixer.add_transaction_costs(
            trades_df,
            commission_rate=self.commission,
            slippage_rate=self.slippage
        )

    def run(self):
        """运行回测"""
        print(f"\n{'='*70}")
        print(f"开始回测...")
        print(f"{'='*70}\n")

        # 运行回测
        results = self.cerebro.run()

        print(f"\n{'='*70}")
        print(f"回测完成")
        print(f"{'='*70}\n")

        return results

    def get_performance(self, results):
        """
        提取性能指标

        Parameters:
        -----------
        results : list
            回测结果

        Returns:
        --------
        dict
            性能指标字典
        """
        strat = results[0]

        # 基本信息
        final_value = self.cerebro.broker.getvalue()
        pnl = final_value - self.initial_cash
        pnl_pct = (final_value / self.initial_cash - 1) * 100

        performance = {
            'initial_cash': self.initial_cash,
            'final_value': final_value,
            'pnl': pnl,
            'pnl_pct': pnl_pct
        }

        # 收益分析
        if hasattr(strat.analyzers, 'returns'):
            returns_analyzer = strat.analyzers.returns.get_analysis()
            performance['total_return'] = returns_analyzer.get('rtot', 0) * 100
            performance['annual_return'] = returns_analyzer.get('rnorm', 0) * 100
            performance['annual_return_avg'] = returns_analyzer.get('ravg', 0) * 100

        # 夏普比率
        if hasattr(strat.analyzers, 'sharpe'):
            sharpe_analyzer = strat.analyzers.sharpe.get_analysis()
            performance['sharpe_ratio'] = sharpe_analyzer.get('sharperatio', 0)

        # 回撤分析
        if hasattr(strat.analyzers, 'drawdown'):
            dd_analyzer = strat.analyzers.drawdown.get_analysis()
            performance['max_drawdown'] = dd_analyzer.get('max', {}).get('drawdown', 0)
            performance['max_drawdown_period'] = dd_analyzer.get('max', {}).get('len', 0)

        # 交易分析
        if hasattr(strat.analyzers, 'trades'):
            trades_analyzer = strat.analyzers.trades.get_analysis()
            total_trades = trades_analyzer.get('total', {})
            performance['total_trades'] = total_trades.get('total', 0)

            won = trades_analyzer.get('won', {})
            performance['won_trades'] = won.get('total', 0)

            lost = trades_analyzer.get('lost', {})
            performance['lost_trades'] = lost.get('total', 0)

            if performance['total_trades'] > 0:
                performance['win_rate'] = performance['won_trades'] / performance['total_trades'] * 100
            else:
                performance['win_rate'] = 0

        return performance

    def print_performance(self, performance):
        """打印性能报告"""
        print(f"\n{'='*70}")
        print(f"性能报告")
        print(f"{'='*70}\n")

        print(f"资金情况:")
        print(f"  初始资金: {performance['initial_cash']:,.2f}")
        print(f"  最终市值: {performance['final_value']:,.2f}")
        print(f"  总盈亏: {performance['pnl']:,.2f} ({performance['pnl_pct']:.2f}%)")

        print(f"\n收益指标:")
        if 'total_return' in performance:
            print(f"  总收益率: {performance['total_return']:.2f}%")
        if 'annual_return' in performance:
            print(f"  年化收益率: {performance['annual_return']:.2f}%")

        print(f"\n风险指标:")
        if 'sharpe_ratio' in performance:
            sharpe = performance['sharpe_ratio']
            if sharpe is not None:
                print(f"  夏普比率: {sharpe:.4f}")
            else:
                print(f"  夏普比率: N/A")
        if 'max_drawdown' in performance:
            print(f"  最大回撤: {performance['max_drawdown']:.2f}%")

        print(f"\n交易统计:")
        if 'total_trades' in performance:
            print(f"  总交易次数: {performance['total_trades']}")
            print(f"  盈利次数: {performance['won_trades']}")
            print(f"  亏损次数: {performance['lost_trades']}")
            print(f"  胜率: {performance['win_rate']:.2f}%")

        print(f"\n{'='*70}\n")

    def save_results(self, performance, filepath='results/backtest_result.csv'):
        """
        保存回测结果

        Parameters:
        -----------
        performance : dict
            性能指标
        filepath : str
            保存路径
        """
        # 确保目录存在
        os.makedirs(os.path.dirname(filepath), exist_ok=True)

        # 转换为DataFrame
        df = pd.DataFrame([performance])

        # 保存
        df.to_csv(filepath, index=False, encoding='utf-8-sig')
        print(f"[BacktestEngine] 回测结果已保存: {filepath}")


if __name__ == '__main__':
    print("="*70)
    print("回测引擎测试")
    print("="*70)

    # 创建回测引擎
    engine = BacktestEngine(
        initial_cash=1000000,
        commission=0.0003,
        stamp_tax=0.001,
        slippage=0.001
    )

    print("\n回测引擎功能:")
    print("  1. add_data() - 添加股票数据")
    print("  2. add_strategy() - 添加策略")
    print("  3. add_analyzer() - 添加分析器")
    print("  4. run() - 运行回测")
    print("  5. get_performance() - 获取性能指标")
    print("  6. print_performance() - 打印性能报告")
    print("  7. save_results() - 保存结果")

    print("\n使用流程:")
    print("""
    # 1. 创建引擎
    engine = BacktestEngine()

    # 2. 添加数据
    for stock in stocks:
        engine.add_data(data, name=stock)

    # 3. 添加策略
    engine.add_strategy(MultiFactorStrategy, n_stocks=30)

    # 4. 添加分析器
    engine.add_analyzer()

    # 5. 运行回测
    results = engine.run()

    # 6. 分析结果
    performance = engine.get_performance(results)
    engine.print_performance(performance)
    """)

    print("\n="*70)
