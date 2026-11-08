"""
点时数据对齐器 (Point-in-Time Data Aligner)

功能：
1. 确保所有数据严格按照发布时间对齐，防止未来数据泄漏
2. 处理财务数据的公告日期对齐（使用f_ann_date而非end_date）
3. 实现as-of查询（查询某个历史时点的可用数据）
4. 管理effective_at字段（数据生效时间）

作者：股票策略开发团队
日期：2024-10-20
版本：v2.0
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import Optional, Union, List
import warnings


class PointInTimeAligner:
    """
    点时数据对齐器

    核心功能：
    - 财务数据按公告日期对齐（f_ann_date）
    - 文本数据按发布时间对齐（published_at）
    - 添加T+1缓冲（数据在公告后下一个交易日生效）
    - 支持as-of查询（历史某时点的数据快照）
    """

    def __init__(self, trading_calendar: Optional[pd.DatetimeIndex] = None):
        """
        初始化对齐器

        Parameters:
        -----------
        trading_calendar : pd.DatetimeIndex, optional
            交易日历，如果为None则从trading_calendar模块加载
        """
        if trading_calendar is None:
            # 如果未提供，则创建简单的交易日历（周一至周五）
            # 实际使用时应该使用真实的交易日历（考虑节假日）
            self.trading_calendar = self._create_simple_trading_calendar()
        else:
            self.trading_calendar = trading_calendar

        print("[PointInTimeAligner] 点时数据对齐器初始化完成")

    def _create_simple_trading_calendar(self,
                                       start_date: str = '2019-01-01',
                                       end_date: str = '2025-12-31') -> pd.DatetimeIndex:
        """
        创建简单的交易日历（仅考虑周末，不考虑节假日）

        实际使用时应该使用真实的交易日历数据
        """
        all_dates = pd.date_range(start=start_date, end=end_date, freq='D')
        # 只保留周一到周五
        trading_days = all_dates[all_dates.weekday < 5]
        return trading_days

    def get_next_trading_day(self, date: Union[str, datetime, pd.Timestamp]) -> pd.Timestamp:
        """
        获取指定日期的下一个交易日

        Parameters:
        -----------
        date : str, datetime, or pd.Timestamp
            指定日期

        Returns:
        --------
        pd.Timestamp : 下一个交易日
        """
        date = pd.to_datetime(date)

        # 找到大于当前日期的第一个交易日
        future_days = self.trading_calendar[self.trading_calendar > date]

        if len(future_days) == 0:
            raise ValueError(f"无法找到{date}之后的交易日，请扩展交易日历范围")

        return future_days[0]

    def is_trading_day(self, date: Union[str, datetime, pd.Timestamp]) -> bool:
        """
        判断是否为交易日

        Parameters:
        -----------
        date : str, datetime, or pd.Timestamp
            待判断日期

        Returns:
        --------
        bool : 是否为交易日
        """
        date = pd.to_datetime(date).normalize()
        return date in self.trading_calendar

    def align_fundamental_data(self,
                              df: pd.DataFrame,
                              announcement_date_col: str = 'f_ann_date',
                              buffer_days: int = 1) -> pd.DataFrame:
        """
        对齐财务基本面数据

        核心逻辑：
        1. 使用f_ann_date（实际公告日期）而非end_date（报告期结束日期）
        2. 添加T+1缓冲：数据在公告日期后的下一个交易日才能使用
        3. 生成effective_at字段

        Parameters:
        -----------
        df : pd.DataFrame
            财务数据DataFrame，必须包含announcement_date_col列
        announcement_date_col : str
            公告日期列名，默认'f_ann_date'
        buffer_days : int
            缓冲天数，默认1（T+1）

        Returns:
        --------
        pd.DataFrame : 对齐后的数据，新增published_at和effective_at列
        """
        df = df.copy()

        # 检查必要字段
        if announcement_date_col not in df.columns:
            raise ValueError(f"数据中缺少公告日期列：{announcement_date_col}")

        # 转换日期格式
        df[announcement_date_col] = pd.to_datetime(df[announcement_date_col])

        # 设置published_at为公告日期16:00（收盘后）
        df['published_at'] = df[announcement_date_col] + pd.Timedelta(hours=16)

        # 计算effective_at：公告日期后的第N个交易日
        df['effective_at'] = df[announcement_date_col].apply(
            lambda date: self._add_trading_days(date, buffer_days)
        )

        # 添加数据源标识
        df['source'] = 'tushare'
        df['data_version'] = 'v2.0'

        print(f"[PointInTimeAligner] 财务数据对齐完成，共{len(df)}条记录")
        print(f"  - 时间范围：{df[announcement_date_col].min()} 至 {df[announcement_date_col].max()}")
        print(f"  - 缓冲天数：T+{buffer_days}")

        return df

    def align_text_data(self,
                       df: pd.DataFrame,
                       published_at_col: str = 'published_at',
                       buffer_days: int = 1) -> pd.DataFrame:
        """
        对齐文本数据（新闻、公告等）

        核心逻辑：
        1. 使用published_at（发布时间）
        2. 添加T+1缓冲：文本在发布后的下一个交易日才能使用
        3. 生成effective_at字段

        Parameters:
        -----------
        df : pd.DataFrame
            文本数据DataFrame，必须包含published_at_col列
        published_at_col : str
            发布时间列名，默认'published_at'
        buffer_days : int
            缓冲天数，默认1（T+1）

        Returns:
        --------
        pd.DataFrame : 对齐后的数据，新增或更新effective_at列
        """
        df = df.copy()

        # 检查必要字段
        if published_at_col not in df.columns:
            raise ValueError(f"数据中缺少发布时间列：{published_at_col}")

        # 转换日期格式
        df[published_at_col] = pd.to_datetime(df[published_at_col])

        # 计算effective_at：发布日期后的第N个交易日
        df['effective_at'] = df[published_at_col].apply(
            lambda ts: self._add_trading_days(ts, buffer_days)
        )

        # 确保effective_at晚于published_at
        assert (df['effective_at'] >= df[published_at_col]).all(), \
            "检测到effective_at早于published_at，数据对齐失败！"

        print(f"[PointInTimeAligner] 文本数据对齐完成，共{len(df)}条记录")
        print(f"  - 时间范围：{df[published_at_col].min()} 至 {df[published_at_col].max()}")
        print(f"  - 缓冲天数：T+{buffer_days}")

        return df

    def _add_trading_days(self, date: pd.Timestamp, n_days: int) -> pd.Timestamp:
        """
        在指定日期上增加N个交易日

        Parameters:
        -----------
        date : pd.Timestamp
            起始日期
        n_days : int
            增加的交易日数量

        Returns:
        --------
        pd.Timestamp : 增加N个交易日后的日期，时间为09:30（开盘时）
        """
        # 获取date之后的所有交易日
        future_days = self.trading_calendar[self.trading_calendar > date.normalize()]

        if len(future_days) < n_days:
            raise ValueError(f"无法在{date}后找到{n_days}个交易日，请扩展交易日历范围")

        # 返回第n个交易日的开盘时间（09:30）
        target_date = future_days[n_days - 1]
        return pd.Timestamp(target_date.date()) + pd.Timedelta(hours=9, minutes=30)

    def merge_asof(self,
                   left_df: pd.DataFrame,
                   right_df: pd.DataFrame,
                   on: str = 'trade_date',
                   by: Optional[Union[str, List[str]]] = None,
                   tolerance: Optional[pd.Timedelta] = None,
                   direction: str = 'backward') -> pd.DataFrame:
        """
        时序合并（as-of merge）

        核心逻辑：
        - 对于left_df中的每一行，找到right_df中最近的、不晚于该时间的记录
        - 确保不会使用未来数据

        Parameters:
        -----------
        left_df : pd.DataFrame
            左表（通常是日线数据）
        right_df : pd.DataFrame
            右表（通常是低频数据，如财务数据）
        on : str
            用于合并的时间列，默认'trade_date'
        by : str or list of str, optional
            分组列，如'security_id'
        tolerance : pd.Timedelta, optional
            最大时间容差
        direction : str
            合并方向，'backward'表示向前找最近的数据

        Returns:
        --------
        pd.DataFrame : 合并后的数据
        """
        # 确保时间列为datetime类型
        left_df = left_df.copy()
        right_df = right_df.copy()

        left_df[on] = pd.to_datetime(left_df[on])
        right_df[on] = pd.to_datetime(right_df[on])

        # 使用pandas的merge_asof
        if by is None:
            merged_df = pd.merge_asof(
                left_df.sort_values(on),
                right_df.sort_values(on),
                on=on,
                direction=direction,
                tolerance=tolerance
            )
        else:
            merged_df = pd.merge_asof(
                left_df.sort_values([by, on] if isinstance(by, str) else by + [on]),
                right_df.sort_values([by, on] if isinstance(by, str) else by + [on]),
                on=on,
                by=by,
                direction=direction,
                tolerance=tolerance
            )

        print(f"[PointInTimeAligner] 时序合并完成")
        print(f"  - 左表记录数：{len(left_df)}")
        print(f"  - 右表记录数：{len(right_df)}")
        print(f"  - 合并后记录数：{len(merged_df)}")
        print(f"  - 合并方向：{direction}")

        return merged_df

    def get_asof_data(self,
                     df: pd.DataFrame,
                     as_of_date: Union[str, datetime, pd.Timestamp],
                     effective_at_col: str = 'effective_at') -> pd.DataFrame:
        """
        获取截至某个时点的可用数据（as-of查询）

        核心逻辑：
        - 只返回effective_at <= as_of_date的数据
        - 用于模拟历史某时点的信息集

        Parameters:
        -----------
        df : pd.DataFrame
            数据DataFrame，必须包含effective_at_col列
        as_of_date : str, datetime, or pd.Timestamp
            查询时点
        effective_at_col : str
            生效时间列名，默认'effective_at'

        Returns:
        --------
        pd.DataFrame : 截至as_of_date可用的数据
        """
        as_of_date = pd.to_datetime(as_of_date)

        if effective_at_col not in df.columns:
            raise ValueError(f"数据中缺少生效时间列：{effective_at_col}")

        # 筛选生效时间不晚于as_of_date的数据
        result_df = df[df[effective_at_col] <= as_of_date].copy()

        print(f"[PointInTimeAligner] As-of查询完成")
        print(f"  - 查询时点：{as_of_date}")
        print(f"  - 总记录数：{len(df)}")
        print(f"  - 可用记录数：{len(result_df)}")
        print(f"  - 数据覆盖率：{len(result_df)/len(df)*100:.2f}%")

        return result_df

    def validate_no_future_leakage(self,
                                  df: pd.DataFrame,
                                  calculation_date_col: str,
                                  data_date_col: str) -> bool:
        """
        验证是否存在未来数据泄漏

        核心逻辑：
        - 检查calculation_date（因子计算日期）是否晚于data_date（数据生效日期）
        - 如果存在calculation_date < data_date，则说明使用了未来数据

        Parameters:
        -----------
        df : pd.DataFrame
            待验证的数据
        calculation_date_col : str
            计算日期列名
        data_date_col : str
            数据日期列名（如effective_at）

        Returns:
        --------
        bool : True表示无泄漏，False表示检测到泄漏
        """
        df = df.copy()
        df[calculation_date_col] = pd.to_datetime(df[calculation_date_col])
        df[data_date_col] = pd.to_datetime(df[data_date_col])

        # 检查是否存在计算日期早于数据生效日期的情况
        leakage_mask = df[calculation_date_col] < df[data_date_col]
        n_leakage = leakage_mask.sum()

        if n_leakage > 0:
            print(f"[WARNING] 检测到{n_leakage}条未来数据泄漏！")
            print(f"  - 泄漏比例：{n_leakage/len(df)*100:.2f}%")
            print("\n示例泄漏记录：")
            print(df[leakage_mask][[calculation_date_col, data_date_col]].head())
            return False
        else:
            print(f"[PointInTimeAligner] 未检测到未来数据泄漏，验证通过！")
            print(f"  - 验证记录数：{len(df)}")
            return True

    def add_buffer_to_existing_data(self,
                                   df: pd.DataFrame,
                                   date_col: str,
                                   buffer_days: int = 1) -> pd.DataFrame:
        """
        为已有数据添加缓冲期

        适用场景：
        - 已有数据没有effective_at字段
        - 需要统一添加T+N缓冲

        Parameters:
        -----------
        df : pd.DataFrame
            数据DataFrame
        date_col : str
            日期列名
        buffer_days : int
            缓冲天数

        Returns:
        --------
        pd.DataFrame : 添加effective_at后的数据
        """
        df = df.copy()
        df[date_col] = pd.to_datetime(df[date_col])

        # 添加effective_at
        df['effective_at'] = df[date_col].apply(
            lambda date: self._add_trading_days(date, buffer_days)
        )

        print(f"[PointInTimeAligner] 缓冲期添加完成")
        print(f"  - 缓冲天数：T+{buffer_days}")
        print(f"  - 处理记录数：{len(df)}")

        return df


# ============================================
# 使用示例
# ============================================

def example_usage():
    """
    使用示例
    """
    print("="*60)
    print("点时数据对齐器使用示例")
    print("="*60)

    # 1. 初始化对齐器
    aligner = PointInTimeAligner()

    # 2. 模拟财务数据
    print("\n[示例1] 对齐财务数据")
    fundamental_data = pd.DataFrame({
        'security_id': ['600519.SH', '000858.SZ', '600519.SH'],
        'end_date': ['2023-12-31', '2023-12-31', '2024-03-31'],
        'f_ann_date': ['2024-03-15', '2024-03-20', '2024-04-10'],
        'net_profit': [100.5, 50.2, 110.3],
        'roe': [25.5, 18.3, 26.1]
    })

    aligned_fundamental = aligner.align_fundamental_data(
        fundamental_data,
        announcement_date_col='f_ann_date',
        buffer_days=1
    )
    print("\n对齐后的财务数据：")
    print(aligned_fundamental[['security_id', 'f_ann_date', 'published_at', 'effective_at']])

    # 3. 模拟文本数据
    print("\n[示例2] 对齐文本数据")
    text_data = pd.DataFrame({
        'document_id': ['doc001', 'doc002', 'doc003'],
        'security_id': ['600519.SH', '000858.SZ', '600519.SH'],
        'content': ['利好消息1', '利好消息2', '利好消息3'],
        'published_at': [
            '2024-03-15 18:30:00',
            '2024-03-20 09:00:00',
            '2024-04-10 15:45:00'
        ]
    })

    aligned_text = aligner.align_text_data(
        text_data,
        published_at_col='published_at',
        buffer_days=1
    )
    print("\n对齐后的文本数据：")
    print(aligned_text[['document_id', 'published_at', 'effective_at']])

    # 4. As-of查询
    print("\n[示例3] As-of查询")
    as_of_result = aligner.get_asof_data(
        aligned_fundamental,
        as_of_date='2024-03-18',
        effective_at_col='effective_at'
    )
    print(f"\n截至2024-03-18可用的财务数据：")
    print(as_of_result[['security_id', 'f_ann_date', 'effective_at']])

    # 5. 验证未来数据泄漏
    print("\n[示例4] 验证未来数据泄漏")
    test_data = aligned_fundamental.copy()
    test_data['factor_date'] = pd.to_datetime('2024-03-17')

    is_valid = aligner.validate_no_future_leakage(
        test_data,
        calculation_date_col='factor_date',
        data_date_col='effective_at'
    )

    print("\n"+"="*60)
    print("示例运行完成！")
    print("="*60)


if __name__ == "__main__":
    # 运行示例
    example_usage()
