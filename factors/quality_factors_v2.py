"""
质量因子计算模块 (Quality Factors)

功能：
1. 计算质量类因子（ROE、ROA、毛利率、资产负债率）
2. 支持点时数据对齐
3. 添加时间戳验证

作者：股票策略开发团队
日期：2024-10-20
版本：v2.0
"""

import pandas as pd
import numpy as np
from datetime import datetime
from typing import Optional, Dict
import warnings


class QualityFactors:
    """
    质量因子类

    包含因子：
    1. roe: 净资产收益率
    2. roa: 总资产收益率
    3. gross_margin: 销售毛利率
    4. debt_to_assets: 资产负债率

    v2.0 新增特性：
    - 支持 as_of_date 参数
    - 输出包含时间戳字段
    """

    def __init__(self, factor_registry=None):
        self.factor_registry = factor_registry
        self.factor_category = 'quality'

    def calculate_all(self,
                     fundamental_data: pd.DataFrame,
                     as_of_date: Optional[str] = None) -> pd.DataFrame:
        """
        计算所有质量因子

        Parameters:
        -----------
        fundamental_data : pd.DataFrame
            财务数据，必须包含：security_id, effective_at, roe, roa, gross_margin, debt_to_assets
        as_of_date : str, optional
            截止日期

        Returns:
        --------
        pd.DataFrame : 质量因子数据
        """
        # 数据验证
        required_cols = ['security_id']
        missing = [col for col in required_cols if col not in fundamental_data.columns]
        if missing:
            raise ValueError(f"财务数据缺少必要字段：{missing}")

        # 筛选数据
        if as_of_date and 'effective_at' in fundamental_data.columns:
            as_of_date = pd.to_datetime(as_of_date)
            fundamental_data = fundamental_data[
                pd.to_datetime(fundamental_data['effective_at']) <= as_of_date
            ].copy()

        result = fundamental_data.copy()

        # 添加元数据
        result['factor_date'] = datetime.now().strftime('%Y-%m-%d')
        result['factor_category'] = self.factor_category
        result['version'] = 'v2.0'

        # 如果没有这些字段，尝试计算
        if 'roe' not in result.columns and 'net_profit' in result.columns and 'net_assets' in result.columns:
            result['roe'] = result['net_profit'] / result['net_assets']

        if 'roa' not in result.columns and 'net_profit' in result.columns and 'total_assets' in result.columns:
            result['roa'] = result['net_profit'] / result['total_assets']

        if 'gross_margin' not in result.columns and 'gross_profit' in result.columns and 'total_revenue' in result.columns:
            result['gross_margin'] = result['gross_profit'] / result['total_revenue']

        if 'debt_to_assets' not in result.columns and 'total_liabilities' in result.columns and 'total_assets' in result.columns:
            result['debt_to_assets'] = result['total_liabilities'] / result['total_assets']

        print(f"[QualityFactors] 质量因子计算完成")
        print(f"  - 股票数量：{result['security_id'].nunique()}")
        print(f"  - 因子数量：4个")

        return result


def example_usage():
    """使用示例"""
    print("="*60)
    print("质量因子计算示例")
    print("="*60)

    # 创建测试数据
    fundamental_data = pd.DataFrame({
        'security_id': ['600519.SH', '000858.SZ'],
        'effective_at': ['2024-03-18', '2024-03-18'],
        'roe': [25.5, 18.3],
        'roa': [15.2, 10.5],
        'gross_margin': [60.5, 35.2],
        'debt_to_assets': [30.5, 45.8]
    })

    quality_factors = QualityFactors()
    factor_data = quality_factors.calculate_all(fundamental_data)

    print("\n计算结果：")
    print(factor_data[['security_id', 'roe', 'roa', 'gross_margin', 'debt_to_assets']])

    print("\n示例运行完成！")


if __name__ == "__main__":
    example_usage()
