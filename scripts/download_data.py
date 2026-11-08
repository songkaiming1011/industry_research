"""
下载完整历史数据脚本
Week 1 Day 3-5: 数据获取模块开发

任务：
1. 下载股票列表
2. 下载日线行情数据（2019-2023）
3. 下载指数数据（沪深300基准）
4. 验证数据完整性
"""

import sys
sys.path.insert(0, '.')

from utils.data_loader import DataLoader
from config import TUSHARE_TOKEN, START_DATE, END_DATE, BENCHMARK
import pandas as pd
import time


def main():
    print("="*70)
    print("股票多因子选股策略 - 数据下载")
    print("Week 1 Day 3-5: 数据获取模块开发")
    print("="*70)

    # 初始化数据加载器
    loader = DataLoader(token=TUSHARE_TOKEN)

    # ====================
    # 任务1: 下载股票列表
    # ====================
    print("\n" + "="*70)
    print("任务1: 下载股票列表")
    print("="*70)

    stock_basic = loader.get_stock_basic(list_status='L')

    if stock_basic is None:
        print("错误：无法获取股票列表")
        return

    print(f"\n股票统计：")
    print(f"  总数: {len(stock_basic)}")
    print(f"  上交所: {len(stock_basic[stock_basic['ts_code'].str.endswith('.SH')])}")
    print(f"  深交所: {len(stock_basic[stock_basic['ts_code'].str.endswith('.SZ')])}")
    print(f"  北交所: {len(stock_basic[stock_basic['ts_code'].str.endswith('.BJ')])}")

    # 过滤掉北交所股票（流动性较差）
    stock_basic = stock_basic[~stock_basic['ts_code'].str.endswith('.BJ')]
    print(f"\n过滤北交所后: {len(stock_basic)} 只股票")

    # 过滤掉上市时间过短的股票（不满6个月）
    stock_basic['list_date'] = pd.to_datetime(stock_basic['list_date'])
    cutoff_date = pd.to_datetime(START_DATE) - pd.DateOffset(months=6)
    stock_basic = stock_basic[stock_basic['list_date'] <= cutoff_date]
    print(f"过滤上市不满6个月的股票后: {len(stock_basic)} 只股票")

    # 保存过滤后的股票列表
    stock_basic.to_csv('data/raw/stock_basic_filtered.csv', index=False, encoding='utf-8-sig')
    print(f"已保存过滤后的股票列表")

    # ====================
    # 任务2: 下载指数数据（基准）
    # ====================
    print("\n" + "="*70)
    print("任务2: 下载沪深300指数数据（基准）")
    print("="*70)

    index_data = loader.get_index_daily(
        ts_code=BENCHMARK,
        start_date=START_DATE,
        end_date=END_DATE
    )

    if index_data is not None:
        index_data.to_csv('data/raw/index_hs300.csv', index=False)
        print(f"交易日数: {len(index_data)}")
        print(f"日期范围: {index_data['trade_date'].min()} - {index_data['trade_date'].max()}")

    # ====================
    # 任务3: 下载日线行情数据（批量）
    # ====================
    print("\n" + "="*70)
    print("任务3: 下载日线行情数据（批量）")
    print("="*70)
    print(f"时间范围: {START_DATE} - {END_DATE}")
    print(f"股票数量: {len(stock_basic)}")
    print(f"预计时间: {len(stock_basic) * 0.3 / 60:.1f} 分钟")

    user_input = input("\n是否开始下载？(y/n): ")

    if user_input.lower() == 'y':
        stock_list = stock_basic['ts_code'].tolist()

        # 批量下载（考虑到数据量大，可以分批下载）
        batch_size = 100  # 每批100只股票

        all_daily_data = []

        for i in range(0, len(stock_list), batch_size):
            batch = stock_list[i:i+batch_size]
            batch_num = i // batch_size + 1
            total_batches = (len(stock_list) + batch_size - 1) // batch_size

            print(f"\n--- 批次 {batch_num}/{total_batches} ---")

            batch_data = loader.get_daily_data_batch(
                stock_list=batch,
                start_date=START_DATE,
                end_date=END_DATE,
                save_to_file=False,
                sleep_time=0.3
            )

            if batch_data is not None:
                all_daily_data.append(batch_data)

            # 每批次间休息
            if i + batch_size < len(stock_list):
                print("休息5秒...")
                time.sleep(5)

        # 合并所有数据
        if all_daily_data:
            print("\n合并数据...")
            final_daily_data = pd.concat(all_daily_data, ignore_index=True)

            # 保存
            print(f"总数据量: {len(final_daily_data)} 条")
            final_daily_data.to_csv(
                f'data/raw/daily_all_{START_DATE}_{END_DATE}.csv',
                index=False
            )

            # 使用pickle保存（更高效）
            loader.save_data_pickle(final_daily_data, f'daily_all_{START_DATE}_{END_DATE}')

            print("\n数据下载完成！")
        else:
            print("\n未获取到任何数据")
    else:
        print("\n已取消下载")

    # ====================
    # 任务4: 数据验证
    # ====================
    print("\n" + "="*70)
    print("任务4: 数据验证")
    print("="*70)

    # 检查已下载的文件
    import os
    files = [
        'data/raw/stock_basic.csv',
        'data/raw/stock_basic_filtered.csv',
        'data/raw/index_hs300.csv',
        f'data/raw/daily_all_{START_DATE}_{END_DATE}.csv'
    ]

    print("\n文件检查:")
    for file in files:
        if os.path.exists(file):
            size = os.path.getsize(file) / 1024 / 1024  # MB
            print(f"  ✓ {file} ({size:.2f} MB)")
        else:
            print(f"  ✗ {file} (不存在)")

    print("\n" + "="*70)
    print("Week 1 Day 3-5 任务完成！")
    print("="*70)
    print("\n下一步：")
    print("  Week 1 Day 6-7: 数据预处理模块开发")
    print("  - 实现数据清洗功能")
    print("  - 去极值、标准化处理")


if __name__ == '__main__':
    main()
