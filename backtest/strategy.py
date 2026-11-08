# backtest/strategy.py
# 股票多因子选股策略 - 策略实现

import backtrader as bt
import pandas as pd
import numpy as np


class MultiFactorStrategy(bt.Strategy):
    """
    多因子选股策略

    策略逻辑：
    1. 每个调仓日，根据综合因子得分选股
    2. 选择得分最高的N只股票
    3. 等权配置
    4. 持有到下一个调仓日

    参数：
    - n_stocks: 持仓股票数量（默认30）
    - rebalance_days: 调仓周期（默认20个交易日）
    """

    params = (
        ('n_stocks', 30),           # 持仓股票数量
        ('rebalance_days', 20),     # 调仓周期
        ('factor_scores', None),    # 因子得分DataFrame
        ('verbose', False),         # 是否打印详细信息
    )

    def __init__(self):
        """初始化策略"""
        self.order_list = []        # 订单列表
        self.trade_count = 0        # 交易次数
        self.rebalance_count = 0    # 调仓次数
        self.day_counter = 0        # 交易日计数器

        # 记录持仓
        self.positions_list = []

        if self.p.verbose:
            print(f"[Strategy] 策略初始化完成")
            print(f"  持仓数量: {self.p.n_stocks}")
            print(f"  调仓周期: {self.p.rebalance_days}天")

    def prenext(self):
        """数据未全部加载时调用"""
        self.next()

    def next(self):
        """每个交易日调用"""
        self.day_counter += 1

        # 判断是否到调仓日
        if self.day_counter % self.p.rebalance_days != 0:
            return

        # 执行调仓
        self.rebalance()

    def rebalance(self):
        """调仓逻辑"""
        self.rebalance_count += 1

        current_date = self.datas[0].datetime.date(0)

        if self.p.verbose:
            print(f"\n{'='*60}")
            print(f"[Rebalance] 第{self.rebalance_count}次调仓: {current_date}")
            print(f"{'='*60}")

        # 获取当前可交易股票及其因子得分
        tradable_stocks = self.get_tradable_stocks()

        if len(tradable_stocks) == 0:
            if self.p.verbose:
                print("  无可交易股票")
            return

        # 选择目标持仓股票
        target_stocks = self.select_stocks(tradable_stocks)

        if self.p.verbose:
            print(f"  目标持仓: {len(target_stocks)}只股票")

        # 获取当前持仓
        current_positions = [d._name for d in self.datas if self.getposition(d).size > 0]

        # 卖出：不在目标持仓中的股票
        for d in self.datas:
            if d._name in current_positions and d._name not in target_stocks:
                self.close(d)
                if self.p.verbose:
                    print(f"  [SELL] {d._name}")

        # 买入：目标持仓中的新股票
        if len(target_stocks) > 0:
            # 等权配置
            position_size = 1.0 / len(target_stocks)

            for stock_name in target_stocks:
                # 找到对应的数据源
                data = self.get_data_by_name(stock_name)
                if data is None:
                    continue

                # 计算目标金额
                target_value = self.broker.getvalue() * position_size

                # 计算股数
                price = data.close[0]
                size = int(target_value / price)

                # 如果已经持仓，判断是否需要调整
                current_size = self.getposition(data).size

                if current_size == 0:
                    # 新买入
                    if size > 0:
                        self.order = self.buy(data=data, size=size)
                        if self.p.verbose:
                            print(f"  [BUY] {stock_name}: {size}股 @ {price:.2f}")
                else:
                    # 已持仓，调整仓位
                    diff = size - current_size
                    if abs(diff) > 0:
                        if diff > 0:
                            self.order = self.buy(data=data, size=diff)
                            if self.p.verbose:
                                print(f"  [ADD] {stock_name}: +{diff}股")
                        else:
                            self.order = self.sell(data=data, size=-diff)
                            if self.p.verbose:
                                print(f"  [REDUCE] {stock_name}: {diff}股")

    def get_tradable_stocks(self):
        """
        获取当前可交易的股票列表

        Returns:
        --------
        dict
            {股票代码: 因子得分}
        """
        current_date = self.datas[0].datetime.date(0)
        tradable = {}

        for d in self.datas:
            # 检查数据是否可用
            if len(d) == 0:
                continue

            # 检查是否停牌（成交量为0）
            if d.volume[0] == 0:
                continue

            # 检查涨跌停（简化判断）
            if abs(d.close[0] - d.close[-1]) / d.close[-1] > 0.099:
                continue

            # 获取因子得分
            if self.p.factor_scores is not None:
                stock_name = d._name
                if stock_name in self.p.factor_scores.columns:
                    score = self.p.factor_scores.loc[current_date, stock_name] if current_date in self.p.factor_scores.index else np.nan
                    if not np.isnan(score):
                        tradable[stock_name] = score

        return tradable

    def select_stocks(self, tradable_stocks):
        """
        选股：选择因子得分最高的N只股票

        Parameters:
        -----------
        tradable_stocks : dict
            {股票代码: 因子得分}

        Returns:
        --------
        list
            选中的股票代码列表
        """
        # 按得分排序
        sorted_stocks = sorted(tradable_stocks.items(), key=lambda x: x[1], reverse=True)

        # 选择前N只
        selected = [stock for stock, score in sorted_stocks[:self.p.n_stocks]]

        return selected

    def get_data_by_name(self, name):
        """根据名称获取数据源"""
        for d in self.datas:
            if d._name == name:
                return d
        return None

    def notify_order(self, order):
        """订单状态通知"""
        if order.status in [order.Submitted, order.Accepted]:
            return

        if order.status in [order.Completed]:
            if order.isbuy():
                self.trade_count += 1
            elif order.issell():
                self.trade_count += 1

        elif order.status in [order.Canceled, order.Margin, order.Rejected]:
            if self.p.verbose:
                print(f"  [WARNING] 订单失败: {order.data._name}")

    def notify_trade(self, trade):
        """交易完成通知"""
        if not trade.isclosed:
            return

    def stop(self):
        """策略结束"""
        if self.p.verbose:
            print(f"\n{'='*60}")
            print(f"[Strategy] 策略执行完成")
            print(f"  总调仓次数: {self.rebalance_count}")
            print(f"  总交易次数: {self.trade_count}")
            print(f"  最终市值: {self.broker.getvalue():.2f}")
            print(f"{'='*60}")


class BuyAndHoldStrategy(bt.Strategy):
    """
    买入持有策略（基准策略）

    策略逻辑：
    1. 第一天买入所有股票
    2. 等权配置
    3. 持有到最后
    """

    params = (
        ('verbose', False),
    )

    def __init__(self):
        self.order_list = []
        self.executed = False

    def next(self):
        """每个交易日调用"""
        if self.executed:
            return

        # 第一天买入所有股票
        n_stocks = len(self.datas)
        position_size = 1.0 / n_stocks

        for d in self.datas:
            target_value = self.broker.getvalue() * position_size
            price = d.close[0]
            size = int(target_value / price)

            if size > 0:
                self.order = self.buy(data=d, size=size)
                if self.p.verbose:
                    print(f"[BUY] {d._name}: {size}股 @ {price:.2f}")

        self.executed = True

    def stop(self):
        if self.p.verbose:
            print(f"\n[BuyAndHold] 最终市值: {self.broker.getvalue():.2f}")


if __name__ == '__main__':
    print("="*70)
    print("策略模块测试")
    print("="*70)

    print("\n策略类已定义:")
    print("  - MultiFactorStrategy: 多因子选股策略")
    print("  - BuyAndHoldStrategy: 买入持有策略（基准）")

    print("\n使用示例:")
    print("""
    import backtrader as bt
    from backtest.strategy import MultiFactorStrategy

    cerebro = bt.Cerebro()
    cerebro.addstrategy(MultiFactorStrategy, n_stocks=30, rebalance_days=20)
    cerebro.run()
    """)

    print("\n策略参数:")
    print("  n_stocks: 持仓股票数量（默认30）")
    print("  rebalance_days: 调仓周期（默认20天）")
    print("  factor_scores: 因子得分DataFrame")
    print("  verbose: 是否打印详细信息")

    print("\n="*70)
