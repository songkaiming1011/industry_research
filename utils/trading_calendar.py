"""
交易日历管理器 (Trading Calendar Manager)

功能：
1. 管理A股交易日历（考虑周末和法定节假日）
2. 提供交易日查询、计算、验证功能
3. 支持自定义节假日数据
4. 为点时数据对齐器提供交易日支持

作者：股票策略开发团队
日期：2024-10-20
版本：v2.0
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import Union, List, Optional
import json
from pathlib import Path


class TradingCalendar:
    """
    A股交易日历管理器

    功能：
    - 加载和管理交易日历
    - 判断是否为交易日
    - 获取下一个/上一个交易日
    - 计算两个日期之间的交易日数量
    - 支持自定义节假日
    """

    def __init__(self,
                 start_date: str = '2019-01-01',
                 end_date: str = '2025-12-31',
                 holidays_file: Optional[str] = None):
        """
        初始化交易日历

        Parameters:
        -----------
        start_date : str
            日历起始日期
        end_date : str
            日历结束日期
        holidays_file : str, optional
            节假日配置文件路径，如果为None则使用默认节假日
        """
        self.start_date = pd.to_datetime(start_date)
        self.end_date = pd.to_datetime(end_date)

        # 加载节假日数据
        if holidays_file and Path(holidays_file).exists():
            self.holidays = self._load_holidays_from_file(holidays_file)
        else:
            # 使用默认节假日（2019-2025年主要节假日）
            self.holidays = self._get_default_holidays()

        # 生成交易日历
        self.trading_days = self._generate_trading_calendar()

        print(f"[TradingCalendar] 交易日历初始化完成")
        print(f"  - 日期范围：{self.start_date.date()} 至 {self.end_date.date()}")
        print(f"  - 交易日总数：{len(self.trading_days)}")
        print(f"  - 节假日总数：{len(self.holidays)}")

    def _get_default_holidays(self) -> List[str]:
        """
        获取默认节假日列表（2019-2025年主要节假日）

        Returns:
        --------
        List[str] : 节假日列表
        """
        # 这里列出2019-2025年的主要法定节假日
        # 实际使用时应该使用完整的节假日数据
        holidays = [
            # 2019年
            '2019-01-01', '2019-02-04', '2019-02-05', '2019-02-06', '2019-02-07', '2019-02-08',
            '2019-04-05', '2019-05-01', '2019-06-07', '2019-09-13', '2019-10-01', '2019-10-02',
            '2019-10-03', '2019-10-04', '2019-10-07',

            # 2020年
            '2020-01-01', '2020-01-24', '2020-01-27', '2020-01-28', '2020-01-29', '2020-01-30',
            '2020-04-06', '2020-05-01', '2020-05-04', '2020-05-05', '2020-06-25', '2020-06-26',
            '2020-10-01', '2020-10-02', '2020-10-05', '2020-10-06', '2020-10-07', '2020-10-08',

            # 2021年
            '2021-01-01', '2021-02-11', '2021-02-12', '2021-02-15', '2021-02-16', '2021-02-17',
            '2021-04-05', '2021-05-03', '2021-05-04', '2021-05-05', '2021-06-14', '2021-09-20',
            '2021-09-21', '2021-10-01', '2021-10-04', '2021-10-05', '2021-10-06', '2021-10-07',

            # 2022年
            '2022-01-03', '2022-01-31', '2022-02-01', '2022-02-02', '2022-02-03', '2022-02-04',
            '2022-04-04', '2022-04-05', '2022-05-02', '2022-05-03', '2022-05-04', '2022-06-03',
            '2022-09-12', '2022-10-03', '2022-10-04', '2022-10-05', '2022-10-06', '2022-10-07',

            # 2023年
            '2023-01-02', '2023-01-23', '2023-01-24', '2023-01-25', '2023-01-26', '2023-01-27',
            '2023-04-05', '2023-05-01', '2023-05-02', '2023-05-03', '2023-06-22', '2023-06-23',
            '2023-09-29', '2023-10-02', '2023-10-03', '2023-10-04', '2023-10-05', '2023-10-06',

            # 2024年
            '2024-01-01', '2024-02-12', '2024-02-13', '2024-02-14', '2024-02-15', '2024-02-16',
            '2024-04-04', '2024-04-05', '2024-05-01', '2024-05-02', '2024-05-03', '2024-06-10',
            '2024-09-16', '2024-09-17', '2024-10-01', '2024-10-02', '2024-10-03', '2024-10-04',
            '2024-10-07',

            # 2025年
            '2025-01-01', '2025-01-29', '2025-01-30', '2025-01-31', '2025-02-03', '2025-02-04',
            '2025-04-04', '2025-05-01', '2025-05-02', '2025-05-05', '2025-05-31', '2025-10-01',
            '2025-10-02', '2025-10-03', '2025-10-06', '2025-10-07', '2025-10-08',
        ]

        return holidays

    def _load_holidays_from_file(self, file_path: str) -> List[str]:
        """
        从文件加载节假日数据

        Parameters:
        -----------
        file_path : str
            节假日配置文件路径（JSON格式）

        Returns:
        --------
        List[str] : 节假日列表
        """
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        return data.get('holidays', [])

    def _generate_trading_calendar(self) -> pd.DatetimeIndex:
        """
        生成交易日历

        逻辑：
        1. 生成所有日期
        2. 排除周末（周六、周日）
        3. 排除法定节假日

        Returns:
        --------
        pd.DatetimeIndex : 交易日列表
        """
        # 生成所有日期
        all_dates = pd.date_range(start=self.start_date, end=self.end_date, freq='D')

        # 排除周末
        weekday_mask = all_dates.weekday < 5  # 周一到周五
        trading_days = all_dates[weekday_mask]

        # 排除法定节假日
        holidays_dt = pd.to_datetime(self.holidays)
        trading_days = trading_days[~trading_days.isin(holidays_dt)]

        return trading_days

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
        return date in self.trading_days

    def get_next_trading_day(self,
                            date: Union[str, datetime, pd.Timestamp],
                            n: int = 1) -> pd.Timestamp:
        """
        获取指定日期后的第N个交易日

        Parameters:
        -----------
        date : str, datetime, or pd.Timestamp
            起始日期
        n : int
            向后偏移的交易日数量，默认1

        Returns:
        --------
        pd.Timestamp : 第N个交易日
        """
        date = pd.to_datetime(date).normalize()

        # 找到大于当前日期的所有交易日
        future_days = self.trading_days[self.trading_days > date]

        if len(future_days) < n:
            raise ValueError(
                f"无法找到{date.date()}之后的第{n}个交易日，"
                f"请扩展交易日历范围（当前最大日期：{self.end_date.date()}）"
            )

        return future_days[n - 1]

    def get_previous_trading_day(self,
                                 date: Union[str, datetime, pd.Timestamp],
                                 n: int = 1) -> pd.Timestamp:
        """
        获取指定日期前的第N个交易日

        Parameters:
        -----------
        date : str, datetime, or pd.Timestamp
            起始日期
        n : int
            向前偏移的交易日数量，默认1

        Returns:
        --------
        pd.Timestamp : 第N个交易日
        """
        date = pd.to_datetime(date).normalize()

        # 找到小于当前日期的所有交易日
        past_days = self.trading_days[self.trading_days < date]

        if len(past_days) < n:
            raise ValueError(
                f"无法找到{date.date()}之前的第{n}个交易日，"
                f"请扩展交易日历范围（当前最小日期：{self.start_date.date()}）"
            )

        return past_days[-n]

    def count_trading_days(self,
                          start_date: Union[str, datetime, pd.Timestamp],
                          end_date: Union[str, datetime, pd.Timestamp],
                          inclusive: str = 'both') -> int:
        """
        计算两个日期之间的交易日数量

        Parameters:
        -----------
        start_date : str, datetime, or pd.Timestamp
            起始日期
        end_date : str, datetime, or pd.Timestamp
            结束日期
        inclusive : str
            包含方式，'both'（两端都包含）、'left'（仅包含左端）、'right'（仅包含右端）、'neither'（两端都不包含）

        Returns:
        --------
        int : 交易日数量
        """
        start_date = pd.to_datetime(start_date).normalize()
        end_date = pd.to_datetime(end_date).normalize()

        if start_date > end_date:
            raise ValueError(f"起始日期{start_date.date()}晚于结束日期{end_date.date()}")

        # 筛选日期范围内的交易日
        if inclusive == 'both':
            mask = (self.trading_days >= start_date) & (self.trading_days <= end_date)
        elif inclusive == 'left':
            mask = (self.trading_days >= start_date) & (self.trading_days < end_date)
        elif inclusive == 'right':
            mask = (self.trading_days > start_date) & (self.trading_days <= end_date)
        elif inclusive == 'neither':
            mask = (self.trading_days > start_date) & (self.trading_days < end_date)
        else:
            raise ValueError(f"不支持的inclusive参数：{inclusive}")

        return mask.sum()

    def get_trading_days_between(self,
                                start_date: Union[str, datetime, pd.Timestamp],
                                end_date: Union[str, datetime, pd.Timestamp],
                                inclusive: str = 'both') -> pd.DatetimeIndex:
        """
        获取两个日期之间的所有交易日

        Parameters:
        -----------
        start_date : str, datetime, or pd.Timestamp
            起始日期
        end_date : str, datetime, or pd.Timestamp
            结束日期
        inclusive : str
            包含方式，'both'（两端都包含）、'left'、'right'、'neither'

        Returns:
        --------
        pd.DatetimeIndex : 交易日列表
        """
        start_date = pd.to_datetime(start_date).normalize()
        end_date = pd.to_datetime(end_date).normalize()

        if start_date > end_date:
            raise ValueError(f"起始日期{start_date.date()}晚于结束日期{end_date.date()}")

        # 筛选日期范围内的交易日
        if inclusive == 'both':
            mask = (self.trading_days >= start_date) & (self.trading_days <= end_date)
        elif inclusive == 'left':
            mask = (self.trading_days >= start_date) & (self.trading_days < end_date)
        elif inclusive == 'right':
            mask = (self.trading_days > start_date) & (self.trading_days <= end_date)
        elif inclusive == 'neither':
            mask = (self.trading_days > start_date) & (self.trading_days < end_date)
        else:
            raise ValueError(f"不支持的inclusive参数：{inclusive}")

        return self.trading_days[mask]

    def offset_trading_days(self,
                           date: Union[str, datetime, pd.Timestamp],
                           offset: int) -> pd.Timestamp:
        """
        根据交易日偏移量获取日期

        Parameters:
        -----------
        date : str, datetime, or pd.Timestamp
            基准日期
        offset : int
            偏移量，正数表示向后，负数表示向前

        Returns:
        --------
        pd.Timestamp : 偏移后的交易日
        """
        if offset > 0:
            return self.get_next_trading_day(date, n=offset)
        elif offset < 0:
            return self.get_previous_trading_day(date, n=abs(offset))
        else:
            # offset为0，返回原日期（如果是交易日）或下一个交易日
            date = pd.to_datetime(date).normalize()
            if self.is_trading_day(date):
                return date
            else:
                return self.get_next_trading_day(date, n=1)

    def get_month_end_trading_days(self,
                                  year: int,
                                  month: Optional[int] = None) -> pd.DatetimeIndex:
        """
        获取指定月份（或年度）的月末交易日

        Parameters:
        -----------
        year : int
            年份
        month : int, optional
            月份，如果为None则返回全年的月末交易日

        Returns:
        --------
        pd.DatetimeIndex : 月末交易日列表
        """
        if month is not None:
            # 单个月份
            start_date = pd.Timestamp(year=year, month=month, day=1)
            if month == 12:
                end_date = pd.Timestamp(year=year+1, month=1, day=1) - pd.Timedelta(days=1)
            else:
                end_date = pd.Timestamp(year=year, month=month+1, day=1) - pd.Timedelta(days=1)

            # 获取该月的所有交易日
            month_trading_days = self.get_trading_days_between(start_date, end_date)

            if len(month_trading_days) == 0:
                return pd.DatetimeIndex([])

            # 返回最后一个交易日
            return pd.DatetimeIndex([month_trading_days[-1]])
        else:
            # 全年的月末交易日
            month_ends = []
            for m in range(1, 13):
                month_end = self.get_month_end_trading_days(year, m)
                if len(month_end) > 0:
                    month_ends.append(month_end[0])
            return pd.DatetimeIndex(month_ends)

    def save_to_file(self, file_path: str):
        """
        保存交易日历到文件

        Parameters:
        -----------
        file_path : str
            保存路径
        """
        data = {
            'start_date': self.start_date.strftime('%Y-%m-%d'),
            'end_date': self.end_date.strftime('%Y-%m-%d'),
            'trading_days': [d.strftime('%Y-%m-%d') for d in self.trading_days],
            'holidays': self.holidays,
            'metadata': {
                'total_trading_days': len(self.trading_days),
                'total_holidays': len(self.holidays),
                'created_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            }
        }

        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

        print(f"[TradingCalendar] 交易日历已保存至：{file_path}")

    @classmethod
    def load_from_file(cls, file_path: str) -> 'TradingCalendar':
        """
        从文件加载交易日历

        Parameters:
        -----------
        file_path : str
            文件路径

        Returns:
        --------
        TradingCalendar : 交易日历对象
        """
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        # 创建临时文件保存节假日
        import tempfile
        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.json') as tmp:
            json.dump({'holidays': data['holidays']}, tmp)
            tmp_path = tmp.name

        calendar = cls(
            start_date=data['start_date'],
            end_date=data['end_date'],
            holidays_file=tmp_path
        )

        # 删除临时文件
        Path(tmp_path).unlink()

        print(f"[TradingCalendar] 交易日历已从文件加载：{file_path}")
        return calendar

    def get_info(self) -> dict:
        """
        获取交易日历信息

        Returns:
        --------
        dict : 交易日历信息
        """
        return {
            'start_date': self.start_date.strftime('%Y-%m-%d'),
            'end_date': self.end_date.strftime('%Y-%m-%d'),
            'total_trading_days': len(self.trading_days),
            'total_holidays': len(self.holidays),
            'first_trading_day': self.trading_days[0].strftime('%Y-%m-%d'),
            'last_trading_day': self.trading_days[-1].strftime('%Y-%m-%d'),
            'average_trading_days_per_year': len(self.trading_days) / ((self.end_date - self.start_date).days / 365.25)
        }


# ============================================
# 使用示例
# ============================================

def example_usage():
    """
    使用示例
    """
    print("="*60)
    print("交易日历管理器使用示例")
    print("="*60)

    # 1. 初始化交易日历
    print("\n[示例1] 初始化交易日历")
    calendar = TradingCalendar(
        start_date='2023-01-01',
        end_date='2024-12-31'
    )

    # 2. 查询交易日历信息
    print("\n[示例2] 交易日历信息")
    info = calendar.get_info()
    for key, value in info.items():
        print(f"  - {key}: {value}")

    # 3. 判断是否为交易日
    print("\n[示例3] 判断是否为交易日")
    test_dates = ['2024-03-15', '2024-03-16', '2024-03-17']  # 周五、周六、周日
    for date in test_dates:
        is_trading = calendar.is_trading_day(date)
        print(f"  - {date}: {'是' if is_trading else '否'}")

    # 4. 获取下一个交易日
    print("\n[示例4] 获取下一个交易日")
    base_date = '2024-03-15'
    next_1 = calendar.get_next_trading_day(base_date, n=1)
    next_5 = calendar.get_next_trading_day(base_date, n=5)
    print(f"  - {base_date} 的下1个交易日：{next_1.date()}")
    print(f"  - {base_date} 的下5个交易日：{next_5.date()}")

    # 5. 计算交易日数量
    print("\n[示例5] 计算交易日数量")
    start = '2024-01-01'
    end = '2024-12-31'
    count = calendar.count_trading_days(start, end, inclusive='both')
    print(f"  - {start} 至 {end} 共有 {count} 个交易日")

    # 6. 获取月末交易日
    print("\n[示例6] 获取月末交易日")
    year_month_ends = calendar.get_month_end_trading_days(2024)
    print(f"  - 2024年各月月末交易日：")
    for date in year_month_ends:
        print(f"    {date.date()}")

    # 7. 交易日偏移
    print("\n[示例7] 交易日偏移")
    base_date = '2024-03-20'
    offset_plus_3 = calendar.offset_trading_days(base_date, offset=3)
    offset_minus_5 = calendar.offset_trading_days(base_date, offset=-5)
    print(f"  - {base_date} 向后偏移3个交易日：{offset_plus_3.date()}")
    print(f"  - {base_date} 向前偏移5个交易日：{offset_minus_5.date()}")

    print("\n"+"="*60)
    print("示例运行完成！")
    print("="*60)


if __name__ == "__main__":
    # 运行示例
    example_usage()
