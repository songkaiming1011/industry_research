# risk_model/portfolio_optimizer.py
# 组合优化器

import numpy as np
import pandas as pd
import cvxpy as cp


class PortfolioOptimizer:
    """
    组合优化器

    功能：
    1. 均值-方差优化（Markowitz模型）
    2. 最小方差优化
    3. 最大夏普比率优化
    4. 风险平价优化
    5. 约束条件支持（单票上限、跟踪误差、行业中性等）

    理论基础：
    - Harry Markowitz (1952) "Portfolio Selection"
    - 均值-方差模型是现代投资组合理论的基础
    """

    def __init__(self):
        """初始化优化器"""
        print("[PortfolioOptimizer] 组合优化器初始化完成")

    def optimize_mean_variance(
        self,
        expected_returns,
        cov_matrix,
        risk_aversion=1.0,
        constraints=None
    ):
        """
        均值-方差优化（Markowitz模型）

        目标函数：
        max: μ'w - λ/2 * w'Σw

        其中：
        - μ: 预期收益向量
        - Σ: 协方差矩阵
        - λ: 风险厌恶系数
        - w: 权重向量

        λ的含义：
        - λ = 0: 只看收益，不管风险
        - λ = 1: 收益和风险同等重要
        - λ = 2: 风险是收益的2倍重要（保守）

        Parameters:
        -----------
        expected_returns : np.array or pd.Series
            预期收益（来自因子得分）
        cov_matrix : np.array or pd.DataFrame
            协方差矩阵
        risk_aversion : float
            风险厌恶系数λ
        constraints : dict, optional
            约束条件字典：
            - 'max_weight': 单票最大权重（如0.1=10%）
            - 'min_weight': 单票最小权重（如0.01=1%）
            - 'max_tracking_error': 最大跟踪误差
            - 'benchmark_weights': 基准权重
            - 'industry_neutral': 行业中性约束

        Returns:
        --------
        np.array
            最优权重向量
        """
        print("\n[PortfolioOptimizer] 均值-方差优化...")
        print(f"  风险厌恶系数: {risk_aversion}")

        # 转换为numpy数组
        if isinstance(expected_returns, pd.Series):
            expected_returns = expected_returns.values
        if isinstance(cov_matrix, pd.DataFrame):
            cov_matrix = cov_matrix.values

        n_assets = len(expected_returns)

        # 定义优化变量
        w = cp.Variable(n_assets)

        # 目标函数：最大化收益 - 风险惩罚
        portfolio_return = expected_returns @ w
        portfolio_variance = cp.quad_form(w, cov_matrix)
        objective = cp.Maximize(portfolio_return - risk_aversion / 2 * portfolio_variance)

        # 基本约束
        constraints_list = [
            cp.sum(w) == 1,  # 资金约束：权重之和=1
            w >= 0,          # 不做空
        ]

        # 可选约束
        if constraints:
            # 单票上限
            if 'max_weight' in constraints:
                constraints_list.append(w <= constraints['max_weight'])
                print(f"  单票上限: {constraints['max_weight']:.1%}")

            # 单票下限
            if 'min_weight' in constraints:
                constraints_list.append(w >= constraints['min_weight'])
                print(f"  单票下限: {constraints['min_weight']:.1%}")

            # 跟踪误差约束
            if 'max_tracking_error' in constraints:
                benchmark_weights = constraints.get('benchmark_weights', np.ones(n_assets) / n_assets)
                if isinstance(benchmark_weights, pd.Series):
                    benchmark_weights = benchmark_weights.values

                # 跟踪误差 = sqrt((w - w_b)' * Σ * (w - w_b))
                tracking_error_sq = cp.quad_form(w - benchmark_weights, cov_matrix)
                max_te_sq = constraints['max_tracking_error'] ** 2

                constraints_list.append(tracking_error_sq <= max_te_sq)
                print(f"  最大跟踪误差: {constraints['max_tracking_error']:.1%}")

        # 求解
        problem = cp.Problem(objective, constraints_list)

        try:
            problem.solve(solver=cp.OSQP, verbose=False)

            if problem.status in ['optimal', 'optimal_inaccurate']:
                optimal_weights = w.value

                # 处理数值误差
                optimal_weights = np.maximum(optimal_weights, 0)
                optimal_weights = optimal_weights / optimal_weights.sum()

                print(f"  优化成功: {problem.status}")
                print(f"  非零权重数量: {np.sum(optimal_weights > 1e-4)}")
                print(f"  最大权重: {optimal_weights.max():.2%}")

                return optimal_weights

            else:
                print(f"  优化失败: {problem.status}")
                # 返回等权作为fallback
                return np.ones(n_assets) / n_assets

        except Exception as e:
            print(f"  优化出错: {str(e)}")
            return np.ones(n_assets) / n_assets

    def optimize_minimum_variance(self, cov_matrix, constraints=None):
        """
        最小方差优化

        目标：找到波动率最小的组合
        适用场景：只关心降低风险，不考虑收益

        Parameters:
        -----------
        cov_matrix : np.array or pd.DataFrame
            协方差矩阵
        constraints : dict, optional
            约束条件

        Returns:
        --------
        np.array
            最优权重向量
        """
        print("\n[PortfolioOptimizer] 最小方差优化...")

        if isinstance(cov_matrix, pd.DataFrame):
            cov_matrix = cov_matrix.values

        n_assets = cov_matrix.shape[0]

        # 定义变量
        w = cp.Variable(n_assets)

        # 目标：最小化方差
        portfolio_variance = cp.quad_form(w, cov_matrix)
        objective = cp.Minimize(portfolio_variance)

        # 约束
        constraints_list = [
            cp.sum(w) == 1,
            w >= 0,
        ]

        if constraints and 'max_weight' in constraints:
            constraints_list.append(w <= constraints['max_weight'])

        # 求解
        problem = cp.Problem(objective, constraints_list)

        try:
            problem.solve(solver=cp.OSQP, verbose=False)

            if problem.status in ['optimal', 'optimal_inaccurate']:
                optimal_weights = w.value
                optimal_weights = np.maximum(optimal_weights, 0)
                optimal_weights = optimal_weights / optimal_weights.sum()

                min_vol = np.sqrt(optimal_weights @ cov_matrix @ optimal_weights)
                print(f"  优化成功")
                print(f"  最小波动率: {min_vol:.2%}")

                return optimal_weights
            else:
                print(f"  优化失败: {problem.status}")
                return np.ones(n_assets) / n_assets

        except Exception as e:
            print(f"  优化出错: {str(e)}")
            return np.ones(n_assets) / n_assets

    def optimize_max_sharpe(self, expected_returns, cov_matrix, risk_free_rate=0.03, constraints=None):
        """
        最大夏普比率优化

        夏普比率 = (收益 - 无风险利率) / 波动率

        这是一个非凸优化问题，需要转换为凸问题求解

        Parameters:
        -----------
        expected_returns : np.array
            预期收益
        cov_matrix : np.array
            协方差矩阵
        risk_free_rate : float
            无风险利率（年化）
        constraints : dict
            约束条件

        Returns:
        --------
        np.array
            最优权重
        """
        print("\n[PortfolioOptimizer] 最大夏普比率优化...")

        if isinstance(expected_returns, pd.Series):
            expected_returns = expected_returns.values
        if isinstance(cov_matrix, pd.DataFrame):
            cov_matrix = cov_matrix.values

        # 超额收益
        excess_returns = expected_returns - risk_free_rate

        n_assets = len(expected_returns)

        # 使用辅助变量y = w / (μ'w)
        y = cp.Variable(n_assets)
        kappa = cp.Variable()

        # 目标：最小化方差
        objective = cp.Minimize(cp.quad_form(y, cov_matrix))

        # 约束
        constraints_list = [
            excess_returns @ y == 1,  # 标准化约束
            cp.sum(y) == kappa,
            y >= 0,
        ]

        if constraints and 'max_weight' in constraints:
            constraints_list.append(y <= constraints['max_weight'] * kappa)

        # 求解
        problem = cp.Problem(objective, constraints_list)

        try:
            problem.solve(solver=cp.OSQP, verbose=False)

            if problem.status in ['optimal', 'optimal_inaccurate']:
                # 恢复原始权重
                optimal_weights = y.value / kappa.value
                optimal_weights = np.maximum(optimal_weights, 0)
                optimal_weights = optimal_weights / optimal_weights.sum()

                # 计算夏普比率
                portfolio_return = expected_returns @ optimal_weights
                portfolio_vol = np.sqrt(optimal_weights @ cov_matrix @ optimal_weights)
                sharpe_ratio = (portfolio_return - risk_free_rate) / portfolio_vol

                print(f"  优化成功")
                print(f"  夏普比率: {sharpe_ratio:.4f}")

                return optimal_weights
            else:
                print(f"  优化失败: {problem.status}")
                return np.ones(n_assets) / n_assets

        except Exception as e:
            print(f"  优化出错: {str(e)}")
            return np.ones(n_assets) / n_assets

    def optimize_risk_parity(self, cov_matrix, constraints=None):
        """
        风险平价优化

        目标：让每只股票对组合风险的贡献相等

        风险贡献 = w_i * (Σw)_i

        这是一个非凸问题，使用迭代算法求解

        Parameters:
        -----------
        cov_matrix : np.array or pd.DataFrame
            协方差矩阵
        constraints : dict
            约束条件

        Returns:
        --------
        np.array
            最优权重
        """
        print("\n[PortfolioOptimizer] 风险平价优化...")

        if isinstance(cov_matrix, pd.DataFrame):
            cov_matrix = cov_matrix.values

        n_assets = cov_matrix.shape[0]

        # 初始权重：等权
        w = np.ones(n_assets) / n_assets

        # 迭代优化
        max_iter = 100
        tolerance = 1e-6

        for iteration in range(max_iter):
            # 计算边际风险贡献
            portfolio_vol = np.sqrt(w @ cov_matrix @ w)
            marginal_contrib = (cov_matrix @ w) / portfolio_vol

            # 计算风险贡献
            risk_contrib = w * marginal_contrib

            # 目标风险贡献（等风险）
            target_contrib = portfolio_vol / n_assets

            # 更新权重
            w_new = w * (target_contrib / risk_contrib)

            # 标准化
            w_new = w_new / w_new.sum()

            # 检查收敛
            if np.linalg.norm(w_new - w) < tolerance:
                print(f"  优化收敛于第{iteration + 1}次迭代")
                break

            w = w_new

        # 验证风险贡献
        portfolio_vol = np.sqrt(w @ cov_matrix @ w)
        marginal_contrib = (cov_matrix @ w) / portfolio_vol
        risk_contrib = w * marginal_contrib

        print(f"  风险贡献标准差: {risk_contrib.std():.6f}")
        print(f"  风险贡献均值: {risk_contrib.mean():.6f}")

        return w

    def optimize_with_industry_neutral(
        self,
        expected_returns,
        cov_matrix,
        industry_mapping,
        benchmark_industry_weights=None,
        max_deviation=0.05,
        risk_aversion=1.0,
        constraints=None
    ):
        """
        行业中性优化

        目标：在保持行业中性的前提下优化收益-风险

        行业中性约束：
        每个行业的组合权重与基准权重偏离不超过max_deviation

        Parameters:
        -----------
        expected_returns : pd.Series
            预期收益
        cov_matrix : pd.DataFrame
            协方差矩阵
        industry_mapping : dict
            股票到行业的映射 {stock_code: industry}
        benchmark_industry_weights : dict, optional
            基准行业权重 {industry: weight}
        max_deviation : float
            最大行业偏离度（如0.05=5%）
        risk_aversion : float
            风险厌恶系数
        constraints : dict
            其他约束

        Returns:
        --------
        np.array
            最优权重
        """
        print("\n[PortfolioOptimizer] 行业中性优化...")
        print(f"  最大行业偏离: {max_deviation:.1%}")

        # 转换为numpy数组
        if isinstance(expected_returns, pd.Series):
            stock_list = expected_returns.index.tolist()
            expected_returns_arr = expected_returns.values
        else:
            stock_list = list(range(len(expected_returns)))
            expected_returns_arr = expected_returns

        if isinstance(cov_matrix, pd.DataFrame):
            cov_matrix_arr = cov_matrix.values
        else:
            cov_matrix_arr = cov_matrix

        n_assets = len(expected_returns_arr)

        # 构建行业矩阵
        industries = list(set(industry_mapping.values()))
        n_industries = len(industries)
        industry_matrix = np.zeros((n_industries, n_assets))

        for i, industry in enumerate(industries):
            for j, stock in enumerate(stock_list):
                if industry_mapping.get(stock) == industry:
                    industry_matrix[i, j] = 1

        # 基准行业权重
        if benchmark_industry_weights is None:
            # 默认：等权
            benchmark_industry_weights = {ind: 1.0 / n_industries for ind in industries}

        benchmark_weights_arr = np.array([benchmark_industry_weights.get(ind, 0) for ind in industries])

        # 定义变量
        w = cp.Variable(n_assets)

        # 目标函数
        portfolio_return = expected_returns_arr @ w
        portfolio_variance = cp.quad_form(w, cov_matrix_arr)
        objective = cp.Maximize(portfolio_return - risk_aversion / 2 * portfolio_variance)

        # 约束
        constraints_list = [
            cp.sum(w) == 1,
            w >= 0,
        ]

        # 单票上限
        if constraints and 'max_weight' in constraints:
            constraints_list.append(w <= constraints['max_weight'])

        # 行业中性约束
        portfolio_industry_weights = industry_matrix @ w
        constraints_list.append(
            portfolio_industry_weights >= benchmark_weights_arr - max_deviation
        )
        constraints_list.append(
            portfolio_industry_weights <= benchmark_weights_arr + max_deviation
        )

        # 求解
        problem = cp.Problem(objective, constraints_list)

        try:
            problem.solve(solver=cp.OSQP, verbose=False)

            if problem.status in ['optimal', 'optimal_inaccurate']:
                optimal_weights = w.value
                optimal_weights = np.maximum(optimal_weights, 0)
                optimal_weights = optimal_weights / optimal_weights.sum()

                # 验证行业偏离
                actual_industry_weights = industry_matrix @ optimal_weights
                deviations = np.abs(actual_industry_weights - benchmark_weights_arr)
                max_actual_deviation = deviations.max()

                print(f"  优化成功")
                print(f"  实际最大行业偏离: {max_actual_deviation:.2%}")
                print(f"  非零权重数量: {np.sum(optimal_weights > 1e-4)}")

                return optimal_weights
            else:
                print(f"  优化失败: {problem.status}")
                return np.ones(n_assets) / n_assets

        except Exception as e:
            print(f"  优化出错: {str(e)}")
            return np.ones(n_assets) / n_assets

    def optimize_with_risk_budget(
        self,
        expected_returns,
        cov_matrix,
        risk_budgets,
        constraints=None
    ):
        """
        风险预算优化

        目标：按照指定的风险预算分配权重

        风险预算：每只股票允许贡献的风险比例
        例如：{stock1: 0.2, stock2: 0.3, ...}

        Parameters:
        -----------
        expected_returns : pd.Series
            预期收益
        cov_matrix : pd.DataFrame
            协方差矩阵
        risk_budgets : dict or pd.Series
            风险预算 {stock: budget}
        constraints : dict
            其他约束

        Returns:
        --------
        np.array
            最优权重
        """
        print("\n[PortfolioOptimizer] 风险预算优化...")

        # 转换为numpy数组
        if isinstance(expected_returns, pd.Series):
            stock_list = expected_returns.index.tolist()
            expected_returns_arr = expected_returns.values
        else:
            stock_list = list(range(len(expected_returns)))
            expected_returns_arr = expected_returns

        if isinstance(cov_matrix, pd.DataFrame):
            cov_matrix_arr = cov_matrix.values
        else:
            cov_matrix_arr = cov_matrix

        if isinstance(risk_budgets, dict):
            risk_budgets_arr = np.array([risk_budgets.get(s, 1.0 / len(stock_list)) for s in stock_list])
        elif isinstance(risk_budgets, pd.Series):
            risk_budgets_arr = risk_budgets.values
        else:
            risk_budgets_arr = risk_budgets

        # 标准化风险预算
        risk_budgets_arr = risk_budgets_arr / risk_budgets_arr.sum()

        n_assets = len(expected_returns_arr)

        # 使用迭代算法
        w = np.ones(n_assets) / n_assets
        max_iter = 100
        tolerance = 1e-6

        for iteration in range(max_iter):
            # 计算边际风险贡献
            portfolio_vol = np.sqrt(w @ cov_matrix_arr @ w)
            marginal_contrib = (cov_matrix_arr @ w) / portfolio_vol

            # 当前风险贡献
            current_risk_contrib = w * marginal_contrib
            current_risk_contrib = current_risk_contrib / current_risk_contrib.sum()

            # 更新权重
            w_new = w * (risk_budgets_arr / current_risk_contrib)
            w_new = w_new / w_new.sum()

            # 检查收敛
            if np.linalg.norm(w_new - w) < tolerance:
                print(f"  优化收敛于第{iteration + 1}次迭代")
                break

            w = w_new

        # 验证
        portfolio_vol = np.sqrt(w @ cov_matrix_arr @ w)
        marginal_contrib = (cov_matrix_arr @ w) / portfolio_vol
        actual_risk_contrib = w * marginal_contrib
        actual_risk_contrib = actual_risk_contrib / actual_risk_contrib.sum()

        mse = np.mean((actual_risk_contrib - risk_budgets_arr) ** 2)
        print(f"  风险预算MSE: {mse:.6f}")

        return w


if __name__ == '__main__':
    print("="*70)
    print("组合优化器测试")
    print("="*70)

    # 生成模拟数据
    np.random.seed(42)
    n_stocks = 10

    # 模拟预期收益
    expected_returns = np.random.randn(n_stocks) * 0.1 + 0.15

    # 模拟协方差矩阵
    random_matrix = np.random.randn(n_stocks, n_stocks)
    cov_matrix = random_matrix @ random_matrix.T * 0.01

    print(f"\n测试数据: {n_stocks}只股票")
    print(f"平均预期收益: {expected_returns.mean():.2%}")
    print(f"平均波动率: {np.sqrt(np.diag(cov_matrix)).mean():.2%}")

    # 创建优化器
    optimizer = PortfolioOptimizer()

    # 测试1: 均值-方差优化
    print("\n" + "="*70)
    print("测试1: 均值-方差优化")
    print("="*70)

    weights_mv = optimizer.optimize_mean_variance(
        expected_returns=expected_returns,
        cov_matrix=cov_matrix,
        risk_aversion=1.0,
        constraints={'max_weight': 0.2}
    )

    print(f"\n最优权重（Top 5）:")
    top5_idx = np.argsort(weights_mv)[-5:][::-1]
    for idx in top5_idx:
        print(f"  stock_{idx}: {weights_mv[idx]:.2%}")

    # 测试2: 最小方差优化
    print("\n" + "="*70)
    print("测试2: 最小方差优化")
    print("="*70)

    weights_minvar = optimizer.optimize_minimum_variance(
        cov_matrix=cov_matrix,
        constraints={'max_weight': 0.2}
    )

    # 测试3: 最大夏普比率
    print("\n" + "="*70)
    print("测试3: 最大夏普比率优化")
    print("="*70)

    weights_maxsharpe = optimizer.optimize_max_sharpe(
        expected_returns=expected_returns,
        cov_matrix=cov_matrix,
        risk_free_rate=0.03,
        constraints={'max_weight': 0.2}
    )

    print("\n测试完成！")
