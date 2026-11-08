# risk_model/risk_analyzer.py
# 风险分析器

import pandas as pd
import numpy as np


class RiskAnalyzer:
    """
    风险分析器

    功能：
    1. 组合波动率计算
    2. VaR (Value at Risk) 计算
    3. CVaR (Conditional VaR) 计算
    4. 风险归因分析
    5. 风险贡献度分析

    用途：
    - 评估组合风险
    - 风险预算分配
    - 风险监控和预警
    """

    def __init__(self):
        """初始化风险分析器"""
        print("[RiskAnalyzer] 风险分析器初始化完成")

    def calculate_portfolio_volatility(self, weights, cov_matrix):
        """
        计算组合波动率

        公式：σ_p = sqrt(w' * Σ * w)
        - w: 权重向量 (n×1)
        - Σ: 协方差矩阵 (n×n)
        - w' * Σ * w: 组合方差

        Parameters:
        -----------
        weights : np.array or pd.Series
            持仓权重
        cov_matrix : pd.DataFrame
            协方差矩阵

        Returns:
        --------
        float
            年化波动率
        """
        # 转换为numpy数组
        if isinstance(weights, pd.Series):
            weights = weights.values
        if isinstance(cov_matrix, pd.DataFrame):
            cov_matrix = cov_matrix.values

        # 计算组合方差
        portfolio_variance = weights.T @ cov_matrix @ weights

        # 计算波动率（开方）
        portfolio_volatility = np.sqrt(portfolio_variance)

        return portfolio_volatility

    def calculate_var(self, returns, portfolio_value, confidence=0.95, method='historical'):
        """
        计算VaR (Value at Risk)

        含义：在给定置信度下，未来一段时间内的最大可能损失

        例如：95% VaR = 50万
        → 意味着有95%的概率，损失不会超过50万
        → 或者说，有5%的概率，损失会超过50万

        Parameters:
        -----------
        returns : pd.Series or np.array
            历史收益率序列
        portfolio_value : float
            组合市值
        confidence : float
            置信水平（默认95%）
        method : str
            计算方法
            - 'historical': 历史模拟法（推荐）
            - 'parametric': 参数法（假设正态分布）

        Returns:
        --------
        float
            VaR值（正数，表示损失金额）
        """
        if method == 'historical':
            # 历史模拟法：直接使用历史分位数
            var_percentile = np.percentile(returns, (1 - confidence) * 100)
            var_value = abs(var_percentile * portfolio_value)

        elif method == 'parametric':
            # 参数法：假设收益率服从正态分布
            mean = returns.mean()
            std = returns.std()

            # 正态分布的分位数（如95%对应-1.645个标准差）
            from scipy import stats
            z_score = stats.norm.ppf(1 - confidence)
            var_percentile = mean + z_score * std
            var_value = abs(var_percentile * portfolio_value)

        else:
            raise ValueError("method必须是'historical'或'parametric'")

        return var_value

    def calculate_cvar(self, returns, portfolio_value, confidence=0.95):
        """
        计算CVaR (Conditional VaR)，也称为ES (Expected Shortfall)

        含义：在最坏的(1-confidence)%情况下，平均损失是多少

        例如：95% CVaR = 80万
        → 意味着在最坏的5%情况下，平均损失80万
        → CVaR总是大于等于VaR（更保守）

        为什么CVaR更好？
        - VaR只告诉你"损失不超过X"的阈值
        - CVaR告诉你"超过阈值后平均损失多少"
        - CVaR考虑了尾部风险的严重程度

        Parameters:
        -----------
        returns : pd.Series or np.array
            历史收益率序列
        portfolio_value : float
            组合市值
        confidence : float
            置信水平

        Returns:
        --------
        float
            CVaR值（正数，表示平均损失金额）
        """
        # 计算VaR阈值
        var_threshold = np.percentile(returns, (1 - confidence) * 100)

        # 筛选出低于阈值的收益率（最坏的情况）
        tail_returns = returns[returns <= var_threshold]

        # 计算尾部平均损失
        cvar_value = abs(tail_returns.mean() * portfolio_value)

        return cvar_value

    def calculate_risk_contribution(self, weights, cov_matrix):
        """
        计算风险贡献度

        分解组合风险：
        - 边际风险贡献 (Marginal Risk Contribution)
        - 成分风险贡献 (Component Risk Contribution)
        - 百分比风险贡献 (Percentage Risk Contribution)

        用途：
        - 识别哪些股票贡献了最多风险
        - 风险预算分配
        - 风险平价策略

        Parameters:
        -----------
        weights : np.array or pd.Series
            持仓权重
        cov_matrix : pd.DataFrame
            协方差矩阵

        Returns:
        --------
        dict
            包含各种风险贡献指标
        """
        # 转换为numpy数组
        if isinstance(weights, pd.Series):
            stock_names = weights.index
            weights_arr = weights.values
        else:
            stock_names = cov_matrix.index
            weights_arr = weights

        if isinstance(cov_matrix, pd.DataFrame):
            cov_arr = cov_matrix.values
        else:
            cov_arr = cov_matrix

        # 组合波动率
        portfolio_vol = self.calculate_portfolio_volatility(weights_arr, cov_arr)

        # 边际风险贡献 (MRC)
        # MRC_i = (Σ * w)_i / σ_p
        marginal_contrib = (cov_arr @ weights_arr) / portfolio_vol

        # 成分风险贡献 (CRC)
        # CRC_i = w_i * MRC_i
        component_contrib = weights_arr * marginal_contrib

        # 百分比风险贡献 (PRC)
        # PRC_i = CRC_i / σ_p
        percentage_contrib = component_contrib / portfolio_vol

        # 组装结果
        result = pd.DataFrame({
            'weight': weights_arr,
            'marginal_risk': marginal_contrib,
            'component_risk': component_contrib,
            'percentage_risk': percentage_contrib
        }, index=stock_names)

        # 验证：百分比风险贡献之和应该等于1
        assert abs(result['percentage_risk'].sum() - 1.0) < 1e-6, "风险贡献之和应该等于1"

        return result

    def calculate_tracking_error(self, portfolio_weights, benchmark_weights, cov_matrix):
        """
        计算跟踪误差 (Tracking Error)

        含义：组合收益与基准收益的偏离程度

        公式：TE = sqrt((w_p - w_b)' * Σ * (w_p - w_b))

        Parameters:
        -----------
        portfolio_weights : np.array or pd.Series
            组合权重
        benchmark_weights : np.array or pd.Series
            基准权重
        cov_matrix : pd.DataFrame
            协方差矩阵

        Returns:
        --------
        float
            年化跟踪误差
        """
        # 转换为numpy数组
        if isinstance(portfolio_weights, pd.Series):
            portfolio_weights = portfolio_weights.values
        if isinstance(benchmark_weights, pd.Series):
            benchmark_weights = benchmark_weights.values
        if isinstance(cov_matrix, pd.DataFrame):
            cov_matrix = cov_matrix.values

        # 主动权重
        active_weights = portfolio_weights - benchmark_weights

        # 跟踪误差
        tracking_error = np.sqrt(active_weights.T @ cov_matrix @ active_weights)

        return tracking_error

    def analyze_portfolio_risk(self, weights, cov_matrix, returns=None, portfolio_value=1000000):
        """
        综合风险分析报告

        Parameters:
        -----------
        weights : pd.Series
            持仓权重
        cov_matrix : pd.DataFrame
            协方差矩阵
        returns : pd.DataFrame, optional
            历史收益率数据
        portfolio_value : float
            组合市值

        Returns:
        --------
        dict
            完整的风险分析报告
        """
        print("\n" + "="*70)
        print("组合风险分析报告")
        print("="*70)

        report = {}

        # 1. 组合波动率
        portfolio_vol = self.calculate_portfolio_volatility(weights, cov_matrix)
        report['portfolio_volatility'] = portfolio_vol

        print(f"\n1. 组合波动率")
        print(f"   年化波动率: {portfolio_vol:.2%}")

        # 2. 风险贡献分解
        risk_contrib = self.calculate_risk_contribution(weights, cov_matrix)
        report['risk_contribution'] = risk_contrib

        print(f"\n2. 风险贡献度（Top 5）")
        top5_risk = risk_contrib.nlargest(5, 'percentage_risk')
        print(top5_risk[['weight', 'percentage_risk']].to_string())

        # 3. VaR和CVaR（如果提供了收益率数据）
        if returns is not None:
            # 计算组合收益率
            portfolio_returns = (returns * weights).sum(axis=1)

            var_95 = self.calculate_var(portfolio_returns, portfolio_value, 0.95)
            cvar_95 = self.calculate_cvar(portfolio_returns, portfolio_value, 0.95)

            report['var_95'] = var_95
            report['cvar_95'] = cvar_95

            print(f"\n3. 风险价值指标（95%置信度）")
            print(f"   VaR:  ¥{var_95:,.0f}")
            print(f"   CVaR: ¥{cvar_95:,.0f}")
            print(f"   CVaR/VaR比率: {cvar_95/var_95:.2f}")

        print("\n" + "="*70)

        return report


if __name__ == '__main__':
    print("="*70)
    print("风险分析器测试")
    print("="*70)

    # 生成模拟数据
    np.random.seed(42)
    n_stocks = 10
    n_days = 500

    # 模拟收益率
    returns = pd.DataFrame(
        np.random.randn(n_days, n_stocks) * 0.02,
        columns=[f'stock_{i}' for i in range(n_stocks)]
    )

    # 模拟协方差矩阵
    from risk_model.covariance_estimator import CovarianceEstimator
    estimator = CovarianceEstimator(method='shrinkage')
    cov_matrix = estimator.estimate(returns, window=252)

    # 模拟组合权重（不均匀）
    weights = pd.Series(
        [0.15, 0.12, 0.10, 0.10, 0.08, 0.08, 0.08, 0.10, 0.10, 0.09],
        index=[f'stock_{i}' for i in range(n_stocks)]
    )

    print(f"\n组合权重:")
    print(weights)

    # 创建风险分析器
    analyzer = RiskAnalyzer()

    # 测试1: 组合波动率
    print("\n测试1: 组合波动率")
    print("-"*70)
    portfolio_vol = analyzer.calculate_portfolio_volatility(weights, cov_matrix)
    print(f"组合年化波动率: {portfolio_vol:.2%}")

    # 测试2: VaR和CVaR
    print("\n测试2: VaR和CVaR")
    print("-"*70)
    portfolio_returns = (returns * weights).sum(axis=1)
    var = analyzer.calculate_var(portfolio_returns, 1000000, 0.95)
    cvar = analyzer.calculate_cvar(portfolio_returns, 1000000, 0.95)
    print(f"95% VaR:  ¥{var:,.0f}")
    print(f"95% CVaR: ¥{cvar:,.0f}")

    # 测试3: 风险贡献
    print("\n测试3: 风险贡献度")
    print("-"*70)
    risk_contrib = analyzer.calculate_risk_contribution(weights, cov_matrix)
    print(risk_contrib.round(4))

    # 测试4: 综合分析报告
    report = analyzer.analyze_portfolio_risk(
        weights=weights,
        cov_matrix=cov_matrix,
        returns=returns,
        portfolio_value=1000000
    )

    print("\n测试完成！")
