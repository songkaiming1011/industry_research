"""
技术因子计算模块 (Technical Factors)

功能：
1. 计算技术类因子（波动率、换手率、成交额）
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


class TechnicalFactors:
    """
    技术因子类

    技术因子基于交易量和价格波动，反映市场行为和流动性

    包含因子：
    1. volatility_20d: 20日波动率
    2. volatility_60d: 60日波动率
    3. turnover_rate_20d: 20日平均换手率
    4. amount_20d: 20日平均成交额

    v2.0 新增特性：
    - 支持 as_of_date 参数，确保点时数据对齐
    - 输出包含 factor_date, data_as_of_date, lookback_start
    - 自动记录数据来源和计算时间
    """

    def __init__(self, factor_registry=None):
        """
        初始化技术因子计算器

        Parameters:
        -----------
        factor_registry : FactorRegistry, optional
            因子注册表实例
        """
        self.factor_registry = factor_registry
        self.factor_category = 'technical'

    def calculate_all(self,
                     market_data: pd.DataFrame,
                     as_of_date: Optional[str] = None) -> pd.DataFrame:
        """
        计算所有技术因子

        Parameters:
        -----------
        market_data : pd.DataFrame
            市场数据，必须包含：security_id, trade_date, close, turnover_rate, amount
        as_of_date : str, optional
            截止日期，只使用该日期之前的数据

        Returns:
        --------
        pd.DataFrame : 技术因子数据
        """
        # 数据验证
        self._validate_input_data(market_data)

        # 如果指定了as_of_date，筛选数据
        if as_of_date:
            as_of_date = pd.to_datetime(as_of_date)
            market_data = market_data[
                pd.to_datetime(market_data['trade_date']) <= as_of_date
            ].copy()

        if len(market_data) == 0:
            warnings.warn("筛选后数据为空，请检查as_of_date")
            return pd.DataFrame()

        # 按股票和日期排序
        market_data = market_data.sort_values(['security_id', 'trade_date']).reset_index(drop=True)

        # 计算因子
        result_list = []

        for security_id, group in market_data.groupby('security_id'):
            group = group.sort_values('trade_date').reset_index(drop=True)

            # 计算波动率
            group['volatility_20d'] = self.calculate_volatility(group['close'], window=20)
            group['volatility_60d'] = self.calculate_volatility(group['close'], window=60)

            # 计算平均换手率
            if 'turnover_rate' in group.columns:
                group['turnover_rate_20d'] = self.calculate_moving_average(
                    group['turnover_rate'], window=20
                )
            else:
                group['turnover_rate_20d'] = np.nan

            # 计算平均成交额
            if 'amount' in group.columns:
                group['amount_20d'] = self.calculate_moving_average(
                    group['amount'], window=20
                )
            else:
                group['amount_20d'] = np.nan

            # 添加元数据
            group['factor_date'] = datetime.now().strftime('%Y-%m-%d')
            group['data_as_of_date'] = group['trade_date']
            group['factor_category'] = self.factor_category
            group['version'] = 'v2.0'

            # 计算回看窗口起始日期
            group['lookback_start_20d'] = group['trade_date'] - pd.Timedelta(days=30)
            group['lookback_start_60d'] = group['trade_date'] - pd.Timedelta(days=90)

            result_list.append(group)

        if not result_list:
            return pd.DataFrame()

        result = pd.concat(result_list, ignore_index=True)

        # 选择输出列
        output_cols = [
            'security_id', 'trade_date', 'factor_date', 'data_as_of_date',
            'volatility_20d', 'volatility_60d', 'turnover_rate_20d', 'amount_20d',
            'lookback_start_20d', 'lookback_start_60d',
            'factor_category', 'version'
        ]
        result = result[output_cols]

        print(f"[TechnicalFactors] 技术因子计算完成")
        print(f"  - 股票数量：{result['security_id'].nunique()}")
        print(f"  - 日期范围：{result['trade_date'].min()} 至 {result['trade_date'].max()}")
        print(f"  - 因子数量：4个（volatility_20d, volatility_60d, turnover_rate_20d, amount_20d）")
        print(f"  - 有效记录：{result['volatility_20d'].notna().sum()} / {len(result)}")

        return result

    def _validate_input_data(self, market_data: pd.DataFrame):
        """验证输入数据"""
        required_cols = ['security_id', 'trade_date', 'close']
        missing = [col for col in required_cols if col not in market_data.columns]
        if missing:
            raise ValueError(f"市场数据缺少必要字段：{missing}")

    @staticmethod
    def calculate_volatility(prices: pd.Series, window: int = 20) -> pd.Series:
        """
        计算滚动波动率

        Volatility = std(returns) * sqrt(252)  # 年化波动率

        Parameters:
        -----------
        prices : pd.Series
            价格序列（收盘价），必须已排序
        window : int
            滚动窗口大小

        Returns:
        --------
        pd.Series : 波动率

        说明：
        - 波动率越高，风险越大
        - 年化系数sqrt(252)假设252个交易日
        """
        # 计算日收益率
        returns = prices.pct_change()

        # 计算滚动标准差
        volatility = returns.rolling(window=window, min_periods=max(1, window//2)).std()

        # 年化（假设252个交易日）
        volatility = volatility * np.sqrt(252)

        return volatility

    @staticmethod
    def calculate_moving_average(series: pd.Series, window: int = 20) -> pd.Series:
        """
        计算移动平均

        Parameters:
        -----------
        series : pd.Series
            数据序列
        window : int
            窗口大小

        Returns:
        --------
        pd.Series : 移动平均
        """
        ma = series.rolling(window=window, min_periods=max(1, window//2)).mean()
        return ma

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
        factor_cols = ['volatility_20d', 'volatility_60d', 'turnover_rate_20d', 'amount_20d']

        quality = {}
        for col in factor_cols:
            if col in factor_data.columns:
                valid_data = factor_data[col].dropna()
                quality[col] = {
                    'missing_rate': factor_data[col].isnull().mean(),
                    'count': len(valid_data),
                    'mean': valid_data.mean() if len(valid_data) > 0 else np.nan,
                    'std': valid_data.std() if len(valid_data) > 0 else np.nan,
                    'min': valid_data.min() if len(valid_data) > 0 else np.nan,
                    'max': valid_data.max() if len(valid_data) > 0 else np.nan,
                    'q25': valid_data.quantile(0.25) if len(valid_data) > 0 else np.nan,
                    'q50': valid_data.quantile(0.50) if len(valid_data) > 0 else np.nan,
                    'q75': valid_data.quantile(0.75) if len(valid_data) > 0 else np.nan
                }

        return quality


# ============================================
# 使用示例
# ============================================

def example_usage():
    """使用示例"""
    print("="*60)
    print("技术因子计算示例")
    print("="*60)

    # 1. 创建测试数据
    print("\n[示例1] 准备测试数据")

    dates = pd.date_range('2024-01-01', periods=80, freq='D')
    dates = dates[dates.weekday < 5]  # 过滤周末

    market_data = []
    for security_id in ['600519.SH', '000858.SZ']:
        base_price = 1800 if security_id == '600519.SH' else 50
        np.random.seed(42 if security_id == '600519.SH' else 43)
        prices = base_price * (1 + np.cumsum(np.random.randn(len(dates)) * 0.02))

        for i, date in enumerate(dates):
            market_data.append({
                'security_id': security_id,
                'trade_date': date,
                'close': prices[i],
                'turnover_rate': np.random.uniform(1, 10),
                'amount': np.random.uniform(100000, 500000)
            })

    market_data = pd.DataFrame(market_data)
    print(f"  - 市场数据：{len(market_data)}条")
    print(f"  - 股票数量：{market_data['security_id'].nunique()}个")

    # 2. 初始化因子计算器
    print("\n[示例2] 初始化因子计算器")
    technical_factors = TechnicalFactors()

    # 3. 计算因子
    print("\n[示例3] 计算技术因子")
    factor_data = technical_factors.calculate_all(
        market_data,
        as_of_date='2024-03-31'
    )

    print("\n计算结果（最后5条）：")
    print(factor_data[['security_id', 'trade_date', 'volatility_20d', 'turnover_rate_20d']].tail())

    # 4. 查看因子质量
    print("\n[示例4] 因子质量统计")
    quality = technical_factors.get_factor_quality(factor_data)
    for factor_name, stats in quality.items():
        print(f"\n{factor_name}:")
        print(f"  - 缺失率：{stats['missing_rate']:.2%}")
        print(f"  - 有效记录：{stats['count']}")
        if not np.isnan(stats['mean']):
            print(f"  - 均值：{stats['mean']:.2f}")
            print(f"  - 中位数：{stats['q50']:.2f}")

    print("\n"+"="*60)
    print("示例运行完成！")
    print("="*60)


if __name__ == "__main__":
    example_usage()
