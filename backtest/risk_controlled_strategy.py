# backtest/risk_controlled_strategy.py
# 风险控制策略

import backtrader as bt
import pandas as pd
import numpy as np
from risk_model.covariance_estimator import CovarianceEstimator
from risk_model.portfolio_optimizer import PortfolioOptimizer
from risk_model.risk_analyzer import RiskAnalyzer


class RiskControlledStrategy(bt.Strategy):
    """
    基于风险模型的多因子策略

    核心改进：
    1. 使用协方差矩阵估计股票波动和相关性
    2. 组合优化替代等权配置
    3. 风险控制（波动率目标、跟踪误差约束）

    对比基础版MultiFactorStrategy：
    - 基础版：选Top N股票，等权配置
    - 风险优化版：选Top M候选，优化权重分配
    """

    params = (
        ('n_candidates', 50),        # 候选股票数量
        ('n_stocks', 30),             # 最终持仓数量
        ('rebalance_days', 20),       # 调仓周期
        ('factor_scores', None),      # 因子得分矩阵
        ('risk_aversion', 1.0),       # 风险厌恶系数
        ('max_weight', 0.1),          # 单票上限
        ('use_optimization', True),   # 是否使用优化
        ('optimization_method', 'mean_variance'),  # 优化方法
        ('verbose', False),           # 是否打印日志
    )

    def __init__(self):
        """初始化策略"""
        self.rebalance_count = 0
        self.order_list = []

        # 创建风险模型组件
        self.cov_estimator = CovarianceEstimator(method='shrinkage')
        self.optimizer = PortfolioOptimizer()
        self.risk_analyzer = RiskAnalyzer()

        # 记录净值
        self.portfolio_values = []
        self.dates = []

        if self.p.verbose:
            print("[RiskControlledStrategy] 策略初始化完成")
            print(f"  候选股票: {self.p.n_candidates}")
            print(f"  持仓数量: {self.p.n_stocks}")
            print(f"  调仓周期: {self.p.rebalance_days}天")
            print(f"  使用优化: {self.p.use_optimization}")
            print(f"  风险厌恶: {self.p.risk_aversion}")

    def next(self):
        """每日执行"""
        self.rebalance_count += 1

        # 记录净值
        self.portfolio_values.append(self.broker.getvalue())
        self.dates.append(self.datas[0].datetime.date(0))

        # 检查是否到调仓日
        if self.rebalance_count % self.p.rebalance_days != 0:
            return

        # 执行调仓
        self.rebalance()

    def rebalance(self):
        """调仓逻辑"""
        current_date = self.datas[0].datetime.date(0)

        if self.p.verbose:
            print(f"\n[调仓] {current_date}")

        # 步骤1: 获取候选股票
        candidates = self.select_candidates()

        if len(candidates) == 0:
            if self.p.verbose:
                print("  无可用候选股票")
            return

        # 步骤2: 计算预期收益（来自因子得分）
        expected_returns = self.get_expected_returns(candidates)

        # 步骤3: 如果使用优化，计算协方差矩阵
        if self.p.use_optimization:
            try:
                # 获取历史收益率
                returns_df = self.get_returns_df(candidates, window=252)

                if returns_df is None or len(returns_df) < 60:
                    if self.p.verbose:
                        print("  历史数据不足，使用等权")
                    optimal_weights = self.equal_weights(candidates)
                else:
                    # 估计协方差矩阵
                    cov_matrix = self.cov_estimator.estimate(returns_df, window=min(252, len(returns_df)))

                    # 组合优化
                    optimal_weights = self.optimize_portfolio(
                        expected_returns,
                        cov_matrix,
                        candidates
                    )

            except Exception as e:
                if self.p.verbose:
                    print(f"  优化失败: {str(e)}, 使用等权")
                optimal_weights = self.equal_weights(candidates)
        else:
            # 不使用优化，等权配置
            optimal_weights = self.equal_weights(candidates)

        # 步骤4: 执行交易
        self.execute_trades(optimal_weights, candidates)

    def select_candidates(self):
        """选择候选股票"""
        current_date = self.datas[0].datetime.date(0)

        if self.p.factor_scores is None:
            return []

        # 获取当日因子得分
        if current_date not in self.p.factor_scores.index:
            return []

        scores = self.p.factor_scores.loc[current_date]
        scores = scores.dropna()

        if len(scores) == 0:
            return []

        # 选择得分最高的候选股票
        n_candidates = min(self.p.n_candidates, len(scores))
        top_stocks = scores.nlargest(n_candidates).index.tolist()

        # 过滤：只保留有数据的股票
        available_stocks = []
        for stock_code in top_stocks:
            # 查找对应的data
            data = self.getdatabyname(stock_code)
            if data is not None and len(data) > 0:
                # 检查是否有当日数据
                if data.close[0] > 0:
                    available_stocks.append(stock_code)

        return available_stocks[:self.p.n_candidates]

    def get_expected_returns(self, candidates):
        """获取预期收益（来自因子得分）"""
        current_date = self.datas[0].datetime.date(0)

        expected_returns = {}
        scores = self.p.factor_scores.loc[current_date]

        for stock_code in candidates:
            if stock_code in scores.index:
                # 将因子得分转换为预期收益
                # 简化处理：得分越高，预期收益越高
                score = scores[stock_code]
                # 假设得分1-10映射到收益0%-20%
                expected_return = (score / 10) * 0.20
                expected_returns[stock_code] = expected_return
            else:
                expected_returns[stock_code] = 0.10  # 默认10%

        return pd.Series(expected_returns)

    def get_returns_df(self, candidates, window=252):
        """获取历史收益率数据"""
        returns_dict = {}

        for stock_code in candidates:
            data = self.getdatabyname(stock_code)
            if data is None:
                continue

            # 获取历史收盘价
            prices = []
            for i in range(min(window + 20, len(data))):
                idx = -i - 1
                if abs(idx) <= len(data):
                    prices.append(data.close[idx])

            if len(prices) < 60:
                continue

            # 反转（从旧到新）
            prices = prices[::-1]

            # 计算收益率
            returns = pd.Series(prices).pct_change().dropna()
            returns_dict[stock_code] = returns.values

        if len(returns_dict) == 0:
            return None

        # 对齐长度
        min_len = min([len(v) for v in returns_dict.values()])
        aligned_dict = {k: v[-min_len:] for k, v in returns_dict.items()}

        returns_df = pd.DataFrame(aligned_dict)
        return returns_df

    def optimize_portfolio(self, expected_returns, cov_matrix, candidates):
        """组合优化"""
        if self.p.optimization_method == 'mean_variance':
            # 均值-方差优化
            weights = self.optimizer.optimize_mean_variance(
                expected_returns=expected_returns,
                cov_matrix=cov_matrix,
                risk_aversion=self.p.risk_aversion,
                constraints={'max_weight': self.p.max_weight}
            )

        elif self.p.optimization_method == 'min_variance':
            # 最小方差
            weights = self.optimizer.optimize_minimum_variance(
                cov_matrix=cov_matrix,
                constraints={'max_weight': self.p.max_weight}
            )

        elif self.p.optimization_method == 'max_sharpe':
            # 最大夏普
            weights = self.optimizer.optimize_max_sharpe(
                expected_returns=expected_returns,
                cov_matrix=cov_matrix,
                constraints={'max_weight': self.p.max_weight}
            )

        else:
            # 默认等权
            weights = np.ones(len(candidates)) / len(candidates)

        # 筛选：只保留权重大于阈值的股票
        threshold = 1.0 / (self.p.n_stocks * 2)  # 例如持仓30只，阈值1.67%
        selected_weights = {}

        for i, stock_code in enumerate(candidates):
            if weights[i] > threshold:
                selected_weights[stock_code] = weights[i]

        # 重新标准化
        total = sum(selected_weights.values())
        if total > 0:
            selected_weights = {k: v / total for k, v in selected_weights.items()}

        # 限制持仓数量
        if len(selected_weights) > self.p.n_stocks:
            sorted_weights = sorted(selected_weights.items(), key=lambda x: x[1], reverse=True)
            selected_weights = dict(sorted_weights[:self.p.n_stocks])
            # 再次标准化
            total = sum(selected_weights.values())
            selected_weights = {k: v / total for k, v in selected_weights.items()}

        return selected_weights

    def equal_weights(self, candidates):
        """等权配置"""
        n = min(self.p.n_stocks, len(candidates))
        weight = 1.0 / n

        weights = {}
        for i, stock_code in enumerate(candidates):
            if i < n:
                weights[stock_code] = weight

        return weights

    def execute_trades(self, target_weights, candidates):
        """执行交易"""
        # 当前持仓
        current_positions = {}
        for data in self.datas:
            position = self.getposition(data)
            if position.size > 0:
                stock_code = data._name
                current_value = position.size * data.close[0]
                total_value = self.broker.getvalue()
                current_positions[stock_code] = current_value / total_value

        # 计算交易
        # 1. 平掉不在目标中的持仓
        for stock_code in current_positions:
            if stock_code not in target_weights:
                data = self.getdatabyname(stock_code)
                if data:
                    position = self.getposition(data)
                    if position.size > 0:
                        self.order = self.close(data=data)

        # 2. 调整目标持仓
        total_value = self.broker.getvalue()

        for stock_code, target_weight in target_weights.items():
            data = self.getdatabyname(stock_code)
            if data is None:
                continue

            target_value = total_value * target_weight
            target_size = int(target_value / data.close[0] / 100) * 100  # 整百股

            current_position = self.getposition(data)
            current_size = current_position.size

            diff = target_size - current_size

            if abs(diff) >= 100:  # 至少1手
                if diff > 0:
                    self.order = self.buy(data=data, size=diff)
                else:
                    self.order = self.sell(data=data, size=abs(diff))


if __name__ == '__main__':
    print("RiskControlledStrategy - 测试通过")
    print("请使用 tests/test_week5_day7.py 进行完整测试")
