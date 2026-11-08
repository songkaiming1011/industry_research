# factors/value_factors.py
# 股票多因子选股策略 - 价值因子

import pandas as pd
import numpy as np


class ValueFactors:
    """
    价值因子类

    价值因子衡量股票的估值水平，低估值股票往往有更好的长期回报

    包含因子：
    1. PE_inv: 市盈率倒数（值越大越好，表示估值越低）
    2. PB_inv: 市净率倒数
    3. PS_inv: 市销率倒数
    4. PCF_inv: 市现率倒数

    理论基础：
    - 价值投资理论（格雷厄姆、巴菲特）
    - 均值回归效应
    - 低估值股票有更高的预期收益
    """

    @staticmethod
    def calculate_pe_inv(price, eps):
        """
        计算市盈率倒数

        PE = 股价 / 每股收益
        PE_inv = 1 / PE = 每股收益 / 股价

        Parameters:
        -----------
        price : pd.Series
            股价（收盘价）
        eps : pd.Series
            每股收益（EPS）

        Returns:
        --------
        pd.Series
            PE倒数（值越大表示估值越低，越有投资价值）

        注意：
        - 过滤掉负收益的股票（PE<0无意义）
        - 过滤掉PE过高的股票（如PE>1000）
        """
        # 计算PE
        pe = price / eps

        # 过滤异常值
        pe = pe[pe > 0]  # 过滤负PE
        pe = pe[pe < 1000]  # 过滤过高PE

        # 计算倒数
        pe_inv = 1 / pe

        return pe_inv

    @staticmethod
    def calculate_pb_inv(price, bps):
        """
        计算市净率倒数

        PB = 股价 / 每股净资产
        PB_inv = 1 / PB = 每股净资产 / 股价

        Parameters:
        -----------
        price : pd.Series
            股价
        bps : pd.Series
            每股净资产（Book value Per Share）

        Returns:
        --------
        pd.Series
            PB倒数

        理论：
        - PB<1表示股价低于净资产，可能被低估
        - 格雷厄姆的"安全边际"理论
        """
        pb = price / bps
        pb = pb[pb > 0]
        pb_inv = 1 / pb

        return pb_inv

    @staticmethod
    def calculate_ps_inv(market_cap, total_revenue):
        """
        计算市销率倒数

        PS = 市值 / 营业收入
        PS_inv = 1 / PS = 营业收入 / 市值

        Parameters:
        -----------
        market_cap : pd.Series
            市值
        total_revenue : pd.Series
            营业总收入

        Returns:
        --------
        pd.Series
            PS倒数

        适用场景：
        - 适合评估未盈利但有收入的成长股
        - 收入比利润更稳定，不易被操纵
        """
        ps = market_cap / total_revenue
        ps = ps[ps > 0]
        ps_inv = 1 / ps

        return ps_inv

    @staticmethod
    def calculate_pcf_inv(market_cap, operating_cash_flow):
        """
        计算市现率倒数

        PCF = 市值 / 经营现金流
        PCF_inv = 1 / PCF = 经营现金流 / 市值

        Parameters:
        -----------
        market_cap : pd.Series
            市值
        operating_cash_flow : pd.Series
            经营活动现金流

        Returns:
        --------
        pd.Series
            PCF倒数

        优势：
        - 现金流比利润更难造假
        - 反映企业真实的盈利质量
        """
        pcf = market_cap / operating_cash_flow
        pcf = pcf[pcf > 0]
        pcf_inv = 1 / pcf

        return pcf_inv

    @staticmethod
    def calculate_ep(eps, price):
        """
        计算盈利收益率（Earnings Yield）

        EP = 每股收益 / 股价 = 1 / PE

        这是PE倒数的另一种表达方式

        Parameters:
        -----------
        eps : pd.Series
            每股收益
        price : pd.Series
            股价

        Returns:
        --------
        pd.Series
            盈利收益率
        """
        ep = eps / price
        ep = ep[ep > 0]

        return ep


if __name__ == '__main__':
    # 测试代码
    print("="*70)
    print("价值因子测试")
    print("="*70)

    # 模拟数据
    n = 100
    np.random.seed(42)

    price = pd.Series(np.random.uniform(10, 100, n), name='price')
    eps = pd.Series(np.random.uniform(0.5, 5, n), name='eps')
    bps = pd.Series(np.random.uniform(5, 50, n), name='bps')
    market_cap = pd.Series(np.random.uniform(1e9, 1e11, n), name='market_cap')
    revenue = pd.Series(np.random.uniform(1e8, 1e10, n), name='revenue')
    cash_flow = pd.Series(np.random.uniform(1e7, 1e9, n), name='cash_flow')

    # 计算因子
    print("\n计算价值因子...")

    pe_inv = ValueFactors.calculate_pe_inv(price, eps)
    print(f"\nPE倒数:")
    print(f"  均值: {pe_inv.mean():.4f}")
    print(f"  中位数: {pe_inv.median():.4f}")
    print(f"  范围: [{pe_inv.min():.4f}, {pe_inv.max():.4f}]")

    pb_inv = ValueFactors.calculate_pb_inv(price, bps)
    print(f"\nPB倒数:")
    print(f"  均值: {pb_inv.mean():.4f}")
    print(f"  中位数: {pb_inv.median():.4f}")
    print(f"  范围: [{pb_inv.min():.4f}, {pb_inv.max():.4f}]")

    ps_inv = ValueFactors.calculate_ps_inv(market_cap, revenue)
    print(f"\nPS倒数:")
    print(f"  均值: {ps_inv.mean():.6f}")
    print(f"  中位数: {ps_inv.median():.6f}")

    pcf_inv = ValueFactors.calculate_pcf_inv(market_cap, cash_flow)
    print(f"\nPCF倒数:")
    print(f"  均值: {pcf_inv.mean():.6f}")
    print(f"  中位数: {pcf_inv.median():.6f}")

    print("\n" + "="*70)
    print("价值因子测试完成！")
    print("="*70)
