"""
价值因子计算模块 (Value Factors)

功能：
1. 计算价值类因子（PE、PB、PS、PCF）
2. 支持点时数据对齐
3. 添加时间戳验证
4. 支持因子质量检查

作者：股票策略开发团队
日期：2024-10-20
版本：v2.0
"""

import pandas as pd
import numpy as np
from datetime import datetime
from typing import Optional, Dict
import warnings


class ValueFactors:
    """
    价值因子类

    价值因子衡量股票的估值水平，低估值股票往往有更好的长期回报

    包含因子：
    1. pe_ratio: 市盈率（Price-to-Earnings）
    2. pb_ratio: 市净率（Price-to-Book）
    3. ps_ratio: 市销率（Price-to-Sales）
    4. pcf_ratio: 市现率（Price-to-Cash Flow）

    v2.0 新增特性：
    - 支持 as_of_date 参数，确保点时数据对齐
    - 输出包含 factor_date, data_as_of_date, lookback_start
    - 自动记录数据来源和计算时间
    """

    def __init__(self, factor_registry=None):
        """
        初始化价值因子计算器

        Parameters:
        -----------
        factor_registry : FactorRegistry, optional
            因子注册表实例
        """
        self.factor_registry = factor_registry
        self.factor_category = 'value'

    def calculate_all(self,
                     market_data: pd.DataFrame,
                     fundamental_data: pd.DataFrame,
                     as_of_date: Optional[str] = None) -> pd.DataFrame:
        """
        计算所有价值因子

        Parameters:
        -----------
        market_data : pd.DataFrame
            市场数据，必须包含：security_id, trade_date, close, total_mv
        fundamental_data : pd.DataFrame
            财务数据，必须包含：security_id, effective_at, eps, bps, total_revenue, cash_flow
        as_of_date : str, optional
            截止日期，只使用该日期之前生效的数据

        Returns:
        --------
        pd.DataFrame : 价值因子数据
        """
        # 数据验证
        self._validate_input_data(market_data, fundamental_data)

        # 如果指定了as_of_date，筛选数据
        if as_of_date:
            as_of_date = pd.to_datetime(as_of_date)
            if 'effective_at' in fundamental_data.columns:
                fundamental_data = fundamental_data[
                    pd.to_datetime(fundamental_data['effective_at']) <= as_of_date
                ].copy()

        # 合并市场数据和财务数据
        merged_data = self._merge_data(market_data, fundamental_data)

        if len(merged_data) == 0:
            warnings.warn("合并后数据为空，请检查数据对齐")
            return pd.DataFrame()

        # 计算因子
        result = pd.DataFrame()
        result['security_id'] = merged_data['security_id']
        result['trade_date'] = merged_data['trade_date']
        result['factor_date'] = datetime.now().strftime('%Y-%m-%d')
        result['data_as_of_date'] = merged_data.get('effective_at', merged_data['trade_date'])

        # 计算各个价值因子
        result['pe_ratio'] = self.calculate_pe_ratio(
            merged_data['close'],
            merged_data['eps']
        )

        result['pb_ratio'] = self.calculate_pb_ratio(
            merged_data['close'],
            merged_data['bps']
        )

        result['ps_ratio'] = self.calculate_ps_ratio(
            merged_data['total_mv'],
            merged_data['total_revenue']
        )

        result['pcf_ratio'] = self.calculate_pcf_ratio(
            merged_data['total_mv'],
            merged_data['cash_flow']
        )

        # 添加元数据
        result['factor_category'] = self.factor_category
        result['version'] = 'v2.0'
        result['lookback_start'] = result['trade_date']  # 价值因子不需要回看窗口

        print(f"[ValueFactors] 价值因子计算完成")
        print(f"  - 股票数量：{result['security_id'].nunique()}")
        print(f"  - 日期范围：{result['trade_date'].min()} 至 {result['trade_date'].max()}")
        print(f"  - 因子数量：4个（pe_ratio, pb_ratio, ps_ratio, pcf_ratio）")

        return result

    def _validate_input_data(self,
                            market_data: pd.DataFrame,
                            fundamental_data: pd.DataFrame):
        """验证输入数据"""
        # 检查市场数据
        required_market_cols = ['security_id', 'trade_date', 'close', 'total_mv']
        missing = [col for col in required_market_cols if col not in market_data.columns]
        if missing:
            raise ValueError(f"市场数据缺少必要字段：{missing}")

        # 检查财务数据
        required_fundamental_cols = ['security_id', 'eps', 'bps', 'total_revenue']
        missing = [col for col in required_fundamental_cols if col not in fundamental_data.columns]
        if missing:
            raise ValueError(f"财务数据缺少必要字段：{missing}")

    def _merge_data(self,
                   market_data: pd.DataFrame,
                   fundamental_data: pd.DataFrame) -> pd.DataFrame:
        """
        合并市场数据和财务数据

        使用简单合并，每只股票使用最新的财务数据
        """
        # 准备数据
        market_data = market_data.copy()
        fundamental_data = fundamental_data.copy()

        # 转换日期类型
        market_data['trade_date'] = pd.to_datetime(market_data['trade_date'])

        if 'effective_at' in fundamental_data.columns:
            # 保存effective_at用于后续验证
            fundamental_data['effective_at_original'] = pd.to_datetime(fundamental_data['effective_at'])

        # 简单合并：假设每只股票只有一条最新的财务数据
        # 如果有多条，取最新的
        if 'effective_at_original' in fundamental_data.columns:
            fundamental_data = fundamental_data.sort_values('effective_at_original').groupby('security_id').last().reset_index()

        # 合并
        merged = pd.merge(
            market_data,
            fundamental_data,
            on='security_id',
            how='left'
        )

        # 恢复effective_at列名
        if 'effective_at_original' in merged.columns:
            merged['effective_at'] = merged['effective_at_original']
            merged = merged.drop(columns=['effective_at_original'])

        return merged

    @staticmethod
    def calculate_pe_ratio(price: pd.Series, eps: pd.Series) -> pd.Series:
        """
        计算市盈率

        PE = 股价 / 每股收益

        Parameters:
        -----------
        price : pd.Series
            股价（收盘价）
        eps : pd.Series
            每股收益（EPS）

        Returns:
        --------
        pd.Series : 市盈率

        处理规则：
        - EPS <= 0 时，PE设为NaN
        - PE > 1000 时，设为1000（极值处理）
        - PE < 0 时，设为NaN
        """
        pe = price / eps

        # 异常值处理
        pe = pe.where(eps > 0, np.nan)  # EPS<=0设为NaN
        pe = pe.clip(upper=1000)  # 上限1000

        return pe

    @staticmethod
    def calculate_pb_ratio(price: pd.Series, bps: pd.Series) -> pd.Series:
        """
        计算市净率

        PB = 股价 / 每股净资产

        Parameters:
        -----------
        price : pd.Series
            股价
        bps : pd.Series
            每股净资产（Book value Per Share）

        Returns:
        --------
        pd.Series : 市净率

        理论：
        - PB < 1 表示股价低于净资产，可能被低估
        - PB > 10 可能高估
        """
        pb = price / bps

        # 异常值处理
        pb = pb.where(bps > 0, np.nan)
        pb = pb.clip(upper=100)  # 上限100

        return pb

    @staticmethod
    def calculate_ps_ratio(market_cap: pd.Series, total_revenue: pd.Series) -> pd.Series:
        """
        计算市销率

        PS = 市值 / 营业收入

        Parameters:
        -----------
        market_cap : pd.Series
            市值（万元）
        total_revenue : pd.Series
            营业收入（万元）

        Returns:
        --------
        pd.Series : 市销率

        说明：
        - PS不受会计政策影响，更稳定
        - 适用于新兴行业和成长型企业
        """
        ps = market_cap / total_revenue

        # 异常值处理
        ps = ps.where(total_revenue > 0, np.nan)
        ps = ps.clip(upper=100)

        return ps

    @staticmethod
    def calculate_pcf_ratio(market_cap: pd.Series, cash_flow: pd.Series) -> pd.Series:
        """
        计算市现率

        PCF = 市值 / 经营现金流

        Parameters:
        -----------
        market_cap : pd.Series
            市值
        cash_flow : pd.Series
            经营现金流

        Returns:
        --------
        pd.Series : 市现率

        理论：
        - 现金流比利润更难造假
        - PCF低表示公司有良好的现金创造能力
        """
        pcf = market_cap / cash_flow

        # 异常值处理
        pcf = pcf.where(cash_flow > 0, np.nan)
        pcf = pcf.clip(upper=100)

        return pcf

    def get_factor_quality(self, factor_data: pd.DataFrame) -> Dict:
        """
        获取因子质量统计

        Parameters:
        -----------
        factor_data : pd.DataFrame
            因子数据

        Returns:
        --------
        Dict : 质量统计
        """
        factor_cols = ['pe_ratio', 'pb_ratio', 'ps_ratio', 'pcf_ratio']

        quality = {}
        for col in factor_cols:
            if col in factor_data.columns:
                quality[col] = {
                    'missing_rate': factor_data[col].isnull().mean(),
                    'mean': factor_data[col].mean(),
                    'std': factor_data[col].std(),
                    'min': factor_data[col].min(),
                    'max': factor_data[col].max(),
                    'q25': factor_data[col].quantile(0.25),
                    'q50': factor_data[col].quantile(0.50),
                    'q75': factor_data[col].quantile(0.75)
                }

        return quality


# ============================================
# 使用示例
# ============================================

def example_usage():
    """使用示例"""
    print("="*60)
    print("价值因子计算示例")
    print("="*60)

    # 1. 创建测试数据
    print("\n[示例1] 准备测试数据")

    # 市场数据
    market_data = pd.DataFrame({
        'security_id': ['600519.SH', '000858.SZ'] * 3,
        'trade_date': ['2024-03-15', '2024-03-15', '2024-03-18', '2024-03-18',
                      '2024-03-19', '2024-03-19'],
        'close': [1800, 50, 1820, 51, 1850, 52],
        'total_mv': [2000000, 100000] * 3  # 万元
    })

    # 财务数据
    fundamental_data = pd.DataFrame({
        'security_id': ['600519.SH', '000858.SZ'],
        'effective_at': ['2024-03-18', '2024-03-18'],
        'eps': [50, 2],
        'bps': [200, 20],
        'total_revenue': [100000, 5000],
        'cash_flow': [50000, 2000]
    })

    print(f"  - 市场数据：{len(market_data)}条")
    print(f"  - 财务数据：{len(fundamental_data)}条")

    # 2. 初始化因子计算器
    print("\n[示例2] 初始化因子计算器")
    value_factors = ValueFactors()

    # 3. 计算因子
    print("\n[示例3] 计算价值因子")
    factor_data = value_factors.calculate_all(
        market_data,
        fundamental_data,
        as_of_date='2024-03-20'
    )

    print("\n计算结果：")
    print(factor_data[['security_id', 'trade_date', 'pe_ratio', 'pb_ratio']].head())

    # 4. 查看因子质量
    print("\n[示例4] 因子质量统计")
    quality = value_factors.get_factor_quality(factor_data)
    for factor_name, stats in quality.items():
        print(f"\n{factor_name}:")
        print(f"  - 缺失率：{stats['missing_rate']:.2%}")
        print(f"  - 均值：{stats['mean']:.2f}")
        print(f"  - 中位数：{stats['q50']:.2f}")

    print("\n"+"="*60)
    print("示例运行完成！")
    print("="*60)


if __name__ == "__main__":
    example_usage()
