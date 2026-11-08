# risk_model/covariance_estimator.py
# 协方差矩阵估计器

import pandas as pd
import numpy as np
from sklearn.covariance import LedoitWolf


class CovarianceEstimator:
    """
    协方差矩阵估计器

    功能：
    1. 样本协方差估计（基准方法）
    2. Ledoit-Wolf收缩估计（推荐方法）
    3. 指数加权协方差估计

    协方差矩阵的作用：
    - 衡量股票之间的相关性和波动性
    - 用于组合优化和风险管理
    - 是均值-方差优化的核心输入
    """

    def __init__(self, method='shrinkage'):
        """
        初始化估计器

        Parameters:
        -----------
        method : str
            估计方法
            - 'sample': 样本协方差（简单但高维不稳定）
            - 'shrinkage': Ledoit-Wolf收缩（推荐，更稳健）
            - 'ewma': 指数加权移动平均（对近期数据更敏感）
        """
        self.method = method
        self.cov_matrix = None

        print(f"[CovarianceEstimator] 协方差估计器初始化")
        print(f"  估计方法: {method}")

    def estimate_sample_covariance(self, returns_df, window=252):
        """
        方法1: 样本协方差估计

        公式：Σ = (1/T) * Σ(r_t - μ)(r_t - μ)'

        优点：
        - 简单直接，易于理解
        - 无偏估计

        缺点：
        - 高维情况下不稳定（股票数多时）
        - 对极端值敏感
        - 可能不是正定的

        Parameters:
        -----------
        returns_df : pd.DataFrame
            收益率数据，行为日期，列为股票
        window : int
            估计窗口（交易日）

        Returns:
        --------
        pd.DataFrame
            协方差矩阵（年化）
        """
        # 使用最近window天的数据
        recent_returns = returns_df.iloc[-window:]

        # 计算协方差矩阵
        cov_matrix = recent_returns.cov()

        # 年化（假设252个交易日）
        cov_matrix = cov_matrix * 252

        return cov_matrix

    def estimate_ledoit_wolf(self, returns_df, window=252):
        """
        方法2: Ledoit-Wolf收缩估计（推荐！）

        核心思想：
        在样本协方差和结构化协方差之间找最优加权

        Σ_shrunk = δ * F + (1-δ) * S
        - F: 结构化目标矩阵（假设股票间相关性相同）
        - S: 样本协方差矩阵
        - δ: 收缩系数（自动优化）

        为什么更好？
        1. 样本协方差：完全基于历史，但噪声大
        2. 结构化矩阵：假设太强，但稳定
        3. L-W方法：自动在两者间平衡，取长补短

        理论保证：
        - 在均方误差（MSE）意义下最优
        - Ledoit & Wolf (2004) 论文证明

        Parameters:
        -----------
        returns_df : pd.DataFrame
            收益率数据
        window : int
            估计窗口

        Returns:
        --------
        pd.DataFrame
            收缩后的协方差矩阵（年化）
        """
        recent_returns = returns_df.iloc[-window:]

        # 处理缺失值
        recent_returns = recent_returns.fillna(0)

        # 使用sklearn的Ledoit-Wolf实现
        lw = LedoitWolf()
        cov_shrunk = lw.fit(recent_returns).covariance_

        # 年化
        cov_shrunk = cov_shrunk * 252

        # 转换为DataFrame（保持股票名称）
        cov_matrix = pd.DataFrame(
            cov_shrunk,
            index=returns_df.columns,
            columns=returns_df.columns
        )

        # 获取收缩系数
        shrinkage = lw.shrinkage_
        print(f"  Ledoit-Wolf收缩系数: {shrinkage:.4f}")
        print(f"    (0=完全样本协方差, 1=完全结构化协方差)")

        return cov_matrix

    def estimate_ewma_covariance(self, returns_df, halflife=60):
        """
        方法3: 指数加权移动平均协方差

        特点：
        - 对近期数据赋予更高权重
        - 适合市场环境快速变化的情况
        - 反应更灵敏

        Parameters:
        -----------
        returns_df : pd.DataFrame
            收益率数据
        halflife : int
            半衰期（天），权重衰减到一半的天数

        Returns:
        --------
        pd.DataFrame
            EWMA协方差矩阵（年化）
        """
        # 计算指数加权协方差
        ewm_cov = returns_df.ewm(halflife=halflife).cov()

        # 取最后一个时间点的协方差矩阵
        latest_date = returns_df.index[-1]
        cov_matrix = ewm_cov.loc[latest_date]

        # 年化
        cov_matrix = cov_matrix * 252

        return cov_matrix

    def estimate(self, returns_df, window=252, **kwargs):
        """
        根据设定的方法估计协方差矩阵

        Parameters:
        -----------
        returns_df : pd.DataFrame
            收益率数据（行=日期，列=股票）
        window : int
            估计窗口（默认252天=1年）
        **kwargs : dict
            其他参数（如halflife）

        Returns:
        --------
        pd.DataFrame
            协方差矩阵
        """
        print(f"\n[CovarianceEstimator] 开始估计协方差矩阵...")
        print(f"  数据维度: {returns_df.shape}")
        print(f"  估计窗口: {window}天")

        if self.method == 'sample':
            self.cov_matrix = self.estimate_sample_covariance(returns_df, window)
        elif self.method == 'shrinkage':
            self.cov_matrix = self.estimate_ledoit_wolf(returns_df, window)
        elif self.method == 'ewma':
            halflife = kwargs.get('halflife', 60)
            self.cov_matrix = self.estimate_ewma_covariance(returns_df, halflife)
        else:
            raise ValueError(f"未知的估计方法: {self.method}")

        # 检查结果
        print(f"  协方差矩阵维度: {self.cov_matrix.shape}")
        print(f"  平均波动率: {np.sqrt(np.diag(self.cov_matrix)).mean():.2%}")
        print(f"  平均相关系数: {self._average_correlation():.4f}")

        return self.cov_matrix

    def _average_correlation(self):
        """计算平均相关系数"""
        if self.cov_matrix is None:
            return 0

        # 转换为相关系数矩阵
        std_dev = np.sqrt(np.diag(self.cov_matrix))
        corr_matrix = self.cov_matrix / np.outer(std_dev, std_dev)

        # 计算非对角线元素的平均值
        n = len(corr_matrix)
        corr_sum = corr_matrix.values.sum() - n  # 减去对角线
        avg_corr = corr_sum / (n * (n - 1))

        return avg_corr

    def get_correlation_matrix(self):
        """
        获取相关系数矩阵

        Returns:
        --------
        pd.DataFrame
            相关系数矩阵（-1到1之间）
        """
        if self.cov_matrix is None:
            raise ValueError("请先调用estimate()方法")

        # 转换为相关系数矩阵
        std_dev = np.sqrt(np.diag(self.cov_matrix))
        corr_matrix = self.cov_matrix / np.outer(std_dev, std_dev)

        return pd.DataFrame(
            corr_matrix,
            index=self.cov_matrix.index,
            columns=self.cov_matrix.columns
        )

    def compare_methods(self, returns_df, window=252):
        """
        对比不同估计方法

        Parameters:
        -----------
        returns_df : pd.DataFrame
            收益率数据
        window : int
            估计窗口

        Returns:
        --------
        dict
            对比结果
        """
        print("\n" + "="*70)
        print("协方差估计方法对比")
        print("="*70)

        results = {}

        # 样本协方差
        print("\n方法1: 样本协方差")
        estimator_sample = CovarianceEstimator(method='sample')
        cov_sample = estimator_sample.estimate(returns_df, window)
        results['sample'] = {
            'cov_matrix': cov_sample,
            'avg_volatility': np.sqrt(np.diag(cov_sample)).mean(),
            'avg_correlation': estimator_sample._average_correlation()
        }

        # Ledoit-Wolf
        print("\n方法2: Ledoit-Wolf收缩")
        estimator_lw = CovarianceEstimator(method='shrinkage')
        cov_lw = estimator_lw.estimate(returns_df, window)
        results['shrinkage'] = {
            'cov_matrix': cov_lw,
            'avg_volatility': np.sqrt(np.diag(cov_lw)).mean(),
            'avg_correlation': estimator_lw._average_correlation()
        }

        # 对比总结
        print("\n" + "="*70)
        print("对比总结")
        print("="*70)
        print(f"\n{'方法':<20} {'平均波动率':<15} {'平均相关系数'}")
        print("-"*70)
        for method_name, result in results.items():
            print(f"{method_name:<20} {result['avg_volatility']:<15.2%} {result['avg_correlation']:.4f}")

        return results


if __name__ == '__main__':
    print("="*70)
    print("协方差估计器测试")
    print("="*70)

    # 生成模拟数据
    np.random.seed(42)
    n_stocks = 10
    n_days = 500

    # 模拟收益率（带相关性）
    returns = pd.DataFrame(
        np.random.randn(n_days, n_stocks) * 0.02,
        columns=[f'stock_{i}' for i in range(n_stocks)]
    )

    print(f"\n模拟数据: {n_stocks}只股票, {n_days}天")

    # 测试Ledoit-Wolf估计
    estimator = CovarianceEstimator(method='shrinkage')
    cov_matrix = estimator.estimate(returns, window=252)

    print("\n协方差矩阵（前5×5）:")
    print(cov_matrix.iloc[:5, :5])

    # 相关系数矩阵
    corr_matrix = estimator.get_correlation_matrix()
    print("\n相关系数矩阵（前5×5）:")
    print(corr_matrix.iloc[:5, :5].round(3))

    print("\n测试完成！")
