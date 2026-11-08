# utils/data_loader.py
# 股票多因子选股策略 - 数据加载器

import tushare as ts
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import time
import os
from tqdm import tqdm
import pickle


class DataLoader:
    """
    数据加载器

    功能：
    1. 获取股票基本信息
    2. 获取日线行情数据
    3. 获取财务数据（利润表、资产负债表、现金流量表）
    4. 获取财务指标数据
    5. 获取指数数据
    6. 数据本地缓存

    使用示例：
    --------
    loader = DataLoader(token='your_token')
    stock_list = loader.get_stock_basic()
    daily_data = loader.get_daily_data('000001.SZ', '20190101', '20231231')
    """

    def __init__(self, token):
        """
        初始化数据加载器

        Parameters:
        -----------
        token : str
            Tushare API token
        """
        ts.set_token(token)
        self.pro = ts.pro_api()
        print(f"[DataLoader] Tushare API initialized successfully")

    def get_stock_basic(self, list_status='L', save_to_file=True):
        """
        获取股票基本信息

        Parameters:
        -----------
        list_status : str
            上市状态
            L=上市（默认）
            D=退市
            P=暂停上市
        save_to_file : bool
            是否保存到本地文件

        Returns:
        --------
        pd.DataFrame
            股票基本信息
            字段：ts_code, symbol, name, area, industry, list_date
        """
        print(f"\n[DataLoader] 获取股票基本信息...")

        try:
            df = self.pro.stock_basic(
                exchange='',
                list_status=list_status,
                fields='ts_code,symbol,name,area,industry,list_date,market'
            )

            print(f"[DataLoader] 成功获取 {len(df)} 只股票信息")

            if save_to_file:
                output_path = 'data/raw/stock_basic.csv'
                os.makedirs(os.path.dirname(output_path), exist_ok=True)
                df.to_csv(output_path, index=False, encoding='utf-8-sig')
                print(f"[DataLoader] 已保存到: {output_path}")

            return df

        except Exception as e:
            print(f"[DataLoader] 错误: {e}")
            return None

    def get_daily_data(self, ts_code=None, start_date=None, end_date=None,
                       save_to_file=True):
        """
        获取日线行情数据

        Parameters:
        -----------
        ts_code : str or None
            股票代码（如：000001.SZ）
            如果为None，则获取所有股票
        start_date : str
            开始日期（YYYYMMDD格式）
        end_date : str
            结束日期（YYYYMMDD格式）
        save_to_file : bool
            是否保存到本地文件

        Returns:
        --------
        pd.DataFrame
            日线行情数据
            字段：ts_code, trade_date, open, high, low, close,
                 pre_close, change, pct_chg, vol, amount
        """
        print(f"\n[DataLoader] 获取日线行情数据...")
        print(f"  股票代码: {ts_code if ts_code else '全部'}")
        print(f"  时间范围: {start_date} - {end_date}")

        try:
            df = self.pro.daily(
                ts_code=ts_code,
                start_date=start_date,
                end_date=end_date
            )

            if df is not None and len(df) > 0:
                # 按日期和代码排序
                df = df.sort_values(['trade_date', 'ts_code'])

                print(f"[DataLoader] 成功获取 {len(df)} 条行情数据")

                if save_to_file:
                    if ts_code:
                        output_path = f'data/raw/daily_{ts_code}.csv'
                    else:
                        output_path = f'data/raw/daily_all_{start_date}_{end_date}.csv'

                    os.makedirs(os.path.dirname(output_path), exist_ok=True)
                    df.to_csv(output_path, index=False)
                    print(f"[DataLoader] 已保存到: {output_path}")

                return df
            else:
                print(f"[DataLoader] 未获取到数据")
                return None

        except Exception as e:
            print(f"[DataLoader] 错误: {e}")
            return None

    def get_daily_data_batch(self, stock_list, start_date, end_date,
                            save_to_file=True, sleep_time=0.3):
        """
        批量获取多只股票的日线数据

        Parameters:
        -----------
        stock_list : list
            股票代码列表
        start_date : str
            开始日期
        end_date : str
            结束日期
        save_to_file : bool
            是否保存到本地
        sleep_time : float
            每次请求间隔（秒），避免触发限流

        Returns:
        --------
        pd.DataFrame
            合并后的日线数据
        """
        print(f"\n[DataLoader] 批量获取日线数据...")
        print(f"  股票数量: {len(stock_list)}")
        print(f"  时间范围: {start_date} - {end_date}")

        all_data = []
        failed_stocks = []

        for ts_code in tqdm(stock_list, desc="下载进度"):
            try:
                df = self.pro.daily(
                    ts_code=ts_code,
                    start_date=start_date,
                    end_date=end_date
                )

                if df is not None and len(df) > 0:
                    all_data.append(df)
                else:
                    failed_stocks.append(ts_code)

                time.sleep(sleep_time)  # 避免触发限流

            except Exception as e:
                print(f"\n[DataLoader] {ts_code} 失败: {e}")
                failed_stocks.append(ts_code)
                time.sleep(1)  # 出错后等待更久

        if len(all_data) > 0:
            result_df = pd.concat(all_data, ignore_index=True)
            result_df = result_df.sort_values(['trade_date', 'ts_code'])

            print(f"\n[DataLoader] 成功: {len(stock_list) - len(failed_stocks)}/{len(stock_list)}")
            print(f"[DataLoader] 失败: {len(failed_stocks)}")
            print(f"[DataLoader] 总计: {len(result_df)} 条数据")

            if save_to_file:
                output_path = f'data/raw/daily_batch_{start_date}_{end_date}.csv'
                os.makedirs(os.path.dirname(output_path), exist_ok=True)
                result_df.to_csv(output_path, index=False)
                print(f"[DataLoader] 已保存到: {output_path}")

                # 保存失败列表
                if failed_stocks:
                    with open('data/raw/failed_stocks.txt', 'w') as f:
                        f.write('\n'.join(failed_stocks))

            return result_df
        else:
            print("[DataLoader] 未获取到任何数据")
            return None

    def get_financial_data(self, ts_code, start_date, end_date, report_type='1'):
        """
        获取财务数据

        Parameters:
        -----------
        ts_code : str
            股票代码
        start_date : str
            开始日期
        end_date : str
            结束日期
        report_type : str
            报告类型
            1: 合并报表（默认）
            2: 单季度合并
            3: 调整单季度合并

        Returns:
        --------
        dict
            包含利润表、资产负债表、现金流量表的字典
            {
                'income': pd.DataFrame,
                'balancesheet': pd.DataFrame,
                'cashflow': pd.DataFrame
            }
        """
        print(f"\n[DataLoader] 获取 {ts_code} 财务数据...")

        result = {}

        try:
            # 1. 获取利润表
            income = self.pro.income(
                ts_code=ts_code,
                start_date=start_date,
                end_date=end_date,
                fields='ts_code,ann_date,f_ann_date,end_date,report_type,'
                       'total_revenue,revenue,operate_profit,total_profit,'
                       'n_income,n_income_attr_p'
            )
            result['income'] = income
            print(f"  利润表: {len(income) if income is not None else 0} 条")
            time.sleep(0.3)

            # 2. 获取资产负债表
            balancesheet = self.pro.balancesheet(
                ts_code=ts_code,
                start_date=start_date,
                end_date=end_date,
                fields='ts_code,ann_date,f_ann_date,end_date,report_type,'
                       'total_assets,total_liab,total_hldr_eqy_exc_min_int,'
                       'total_cur_assets,total_cur_liab'
            )
            result['balancesheet'] = balancesheet
            print(f"  资产负债表: {len(balancesheet) if balancesheet is not None else 0} 条")
            time.sleep(0.3)

            # 3. 获取现金流量表
            cashflow = self.pro.cashflow(
                ts_code=ts_code,
                start_date=start_date,
                end_date=end_date,
                fields='ts_code,ann_date,f_ann_date,end_date,report_type,'
                       'n_cashflow_act,n_cashflow_inv_act,n_cash_flows_fnc_act'
            )
            result['cashflow'] = cashflow
            print(f"  现金流量表: {len(cashflow) if cashflow is not None else 0} 条")

            return result

        except Exception as e:
            print(f"[DataLoader] 错误: {e}")
            return None

    def get_fina_indicator(self, ts_code, start_date, end_date):
        """
        获取财务指标数据

        Parameters:
        -----------
        ts_code : str
            股票代码
        start_date : str
            开始日期
        end_date : str
            结束日期

        Returns:
        --------
        pd.DataFrame
            财务指标数据
            包含ROE、ROA、PE、PB等关键指标
        """
        print(f"\n[DataLoader] 获取 {ts_code} 财务指标...")

        try:
            df = self.pro.fina_indicator(
                ts_code=ts_code,
                start_date=start_date,
                end_date=end_date
            )

            if df is not None:
                print(f"[DataLoader] 成功获取 {len(df)} 条财务指标")
                return df
            else:
                print(f"[DataLoader] 未获取到数据")
                return None

        except Exception as e:
            print(f"[DataLoader] 错误: {e}")
            return None

    def get_index_daily(self, ts_code='000300.SH', start_date=None, end_date=None):
        """
        获取指数日线数据

        Parameters:
        -----------
        ts_code : str
            指数代码
            000300.SH: 沪深300（默认）
            000001.SH: 上证指数
            399001.SZ: 深证成指
            399006.SZ: 创业板指
        start_date : str
            开始日期
        end_date : str
            结束日期

        Returns:
        --------
        pd.DataFrame
            指数日线数据
        """
        print(f"\n[DataLoader] 获取指数数据: {ts_code}")

        try:
            df = self.pro.index_daily(
                ts_code=ts_code,
                start_date=start_date,
                end_date=end_date
            )

            if df is not None:
                df = df.sort_values('trade_date')
                print(f"[DataLoader] 成功获取 {len(df)} 条指数数据")
                return df
            else:
                print(f"[DataLoader] 未获取到数据")
                return None

        except Exception as e:
            print(f"[DataLoader] 错误: {e}")
            return None

    def get_adj_factor(self, ts_code=None, start_date=None, end_date=None):
        """
        获取复权因子

        用于将价格数据进行后复权处理

        Parameters:
        -----------
        ts_code : str
            股票代码
        start_date : str
            开始日期
        end_date : str
            结束日期

        Returns:
        --------
        pd.DataFrame
            复权因子数据
        """
        print(f"\n[DataLoader] 获取复权因子...")

        try:
            df = self.pro.adj_factor(
                ts_code=ts_code,
                start_date=start_date,
                end_date=end_date
            )

            if df is not None:
                print(f"[DataLoader] 成功获取 {len(df)} 条复权因子")
                return df
            else:
                return None

        except Exception as e:
            print(f"[DataLoader] 错误: {e}")
            return None

    def save_data_pickle(self, data, filename):
        """
        使用pickle保存数据（更高效）

        Parameters:
        -----------
        data : object
            要保存的数据
        filename : str
            文件名（不含路径）
        """
        output_path = f'data/processed/{filename}.pkl'
        os.makedirs(os.path.dirname(output_path), exist_ok=True)

        with open(output_path, 'wb') as f:
            pickle.dump(data, f)

        print(f"[DataLoader] 数据已保存到: {output_path}")

    def load_data_pickle(self, filename):
        """
        从pickle文件加载数据

        Parameters:
        -----------
        filename : str
            文件名（不含路径）

        Returns:
        --------
        object
            加载的数据
        """
        input_path = f'data/processed/{filename}.pkl'

        if not os.path.exists(input_path):
            print(f"[DataLoader] 文件不存在: {input_path}")
            return None

        with open(input_path, 'rb') as f:
            data = pickle.load(f)

        print(f"[DataLoader] 数据已加载: {input_path}")
        return data


if __name__ == '__main__':
    # 测试代码
    from config import TUSHARE_TOKEN, START_DATE, END_DATE

    # 创建数据加载器
    loader = DataLoader(token=TUSHARE_TOKEN)

    # 测试1：获取股票列表
    print("\n" + "="*60)
    print("测试1：获取股票基本信息")
    print("="*60)
    stock_basic = loader.get_stock_basic()
    if stock_basic is not None:
        print(f"\n前5只股票:")
        print(stock_basic.head())

    # 测试2：获取单只股票日线数据
    print("\n" + "="*60)
    print("测试2：获取单只股票日线数据")
    print("="*60)
    daily_data = loader.get_daily_data(
        ts_code='000001.SZ',
        start_date='20230101',
        end_date='20231231'
    )
    if daily_data is not None:
        print(f"\n前5条数据:")
        print(daily_data.head())

    # 测试3：获取指数数据
    print("\n" + "="*60)
    print("测试3：获取沪深300指数数据")
    print("="*60)
    index_data = loader.get_index_daily(
        ts_code='000300.SH',
        start_date='20230101',
        end_date='20231231'
    )
    if index_data is not None:
        print(f"\n前5条数据:")
        print(index_data.head())

    print("\n" + "="*60)
    print("数据加载器测试完成！")
    print("="*60)
