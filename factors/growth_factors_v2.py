"""
成长因子计算模块 (Growth Factors)

功能：
1. 计算成长类因子（营收增长、利润增长、EPS增长）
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


class GrowthFactors:
    """
    成长因子类

    包含因子：
    1. revenue_growth_yoy: 营收同比增长率
    2. profit_growth_yoy: 利润同比增长率
    3. eps_growth_yoy: EPS同比增长率

    v2.0 新增特性：
    - 支持 as_of_date 参数
    - 输出包含时间戳字段
    """

    def __init__(self, factor_registry=None):
        self.factor_registry = factor_registry
        self.factor_category = 'growth'

    def calculate_all(self,
                     fundamental_data: pd.DataFrame,
                     as_of_date: Optional[str] = None) -> pd.DataFrame:
        """
        计算所有成长因子

        Parameters:
        -----------
        fundamental_data : pd.DataFrame
            财务数据，必须包含：security_id, effective_at, total_revenue, net_profit, eps
        as_of_date : str, optional
            截止日期

        Returns:
        --------
        pd.DataFrame : 成长因子数据
        """
        # 数据验证
        required_cols = ['security_id', 'total_revenue', 'net_profit', 'eps']
        missing = [col for col in required_cols if col not in fundamental_data.columns]
        if missing:
            raise ValueError(f"财务数据缺少必要字段：{missing}")

        # 筛选数据
        if as_of_date and 'effective_at' in fundamental_data.columns:
            as_of_date = pd.to_datetime(as_of_date)
            fundamental_data = fundamental_data[
                pd.to_datetime(fundamental_data['effective_at']) <= as_of_date
            ].copy()

        # 按股票分组计算
        result_list = []
        for security_id, group in fundamental_data.groupby('security_id'):
            group = group.sort_values('effective_at' if 'effective_at' in group.columns else 'end_date')

            # 计算同比增长率（简化：与前4个季度比较）
            group['revenue_growth_yoy'] = group['total_revenue'].pct_change(periods=4)
            group['profit_growth_yoy'] = group['net_profit'].pct_change(periods=4)
            group['eps_growth_yoy'] = group['eps'].pct_change(periods=4)

            # 添加元数据
            group['factor_date'] = datetime.now().strftime('%Y-%m-%d')
            group['factor_category'] = self.factor_category
            group['version'] = 'v2.0'

            result_list.append(group)

        if not result_list:
            return pd.DataFrame()

        result = pd.concat(result_list, ignore_index=True)

        print(f"[GrowthFactors] 成长因子计算完成")
        print(f"  - 股票数量：{result['security_id'].nunique()}")
        print(f"  - 因子数量：3个")

        return result


def example_usage():
    """使用示例"""
    print("="*60)
    print("成长因子计算示例")
    print("="*60)

    # 创建测试数据
    fundamental_data = pd.DataFrame({
        'security_id': ['600519.SH'] * 8,
        'effective_at': pd.date_range('2022-03-31', periods=8, freq='QE'),
        'end_date': pd.date_range('2021-12-31', periods=8, freq='QE'),
        'total_revenue': [100, 110, 120, 130, 140, 150, 160, 170],
        'net_profit': [30, 33, 36, 39, 42, 45, 48, 51],
        'eps': [1.5, 1.65, 1.8, 1.95, 2.1, 2.25, 2.4, 2.55]
    })

    growth_factors = GrowthFactors()
    factor_data = growth_factors.calculate_all(fundamental_data)

    print("\n计算结果：")
    print(factor_data[['security_id', 'revenue_growth_yoy', 'profit_growth_yoy', 'eps_growth_yoy']].tail())

    print("\n示例运行完成！")


if __name__ == "__main__":
    example_usage()
