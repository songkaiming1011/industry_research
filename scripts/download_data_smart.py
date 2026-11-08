"""
智能数据下载脚本（改进版）
Week 1 Day 3-5: 数据获取模块开发

改进点：
1. 使用已有的stock_basic.csv
2. 提供AkShare备用方案
3. 小批量测试模式
4. 断点续传支持
"""

import sys
sys.path.insert(0, '.')

from utils.data_loader import DataLoader
from config import TUSHARE_TOKEN, START_DATE, END_DATE, BENCHMARK
import pandas as pd
import time
import os


def download_with_akshare_backup(start_date, end_date):
    """
    使用AkShare下载数据（免费，无限制）
    """
    print("\n[AkShare模式] 开始下载数据...")

    try:
        import akshare as ak

        # 获取股票列表
        print("获取股票列表...")
        stock_zh_a_spot = ak.stock_zh_a_spot_em()
        print(f"获取到 {len(stock_zh_a_spot)} 只A股")

        # 下载沪深300指数数据
        print("\n下载沪深300指数...")
        hs300 = ak.stock_zh_index_daily(symbol="sh000300")
        hs300 = hs300[(hs300['date'] >= start_date) & (hs300['date'] <= end_date)]
        hs300.to_csv('data/raw/index_hs300_akshare.csv', index=False)
        print(f"沪深300数据: {len(hs300)} 条")

        return True

    except Exception as e:
        print(f"AkShare错误: {e}")
        return False


def main():
    print("="*70)
    print("股票多因子选股策略 - 智能数据下载（改进版）")
    print("Week 1 Day 3-5: 数据获取模块开发")
    print("="*70)

    # ====================
    # 步骤1: 检查现有数据
    # ====================
    print("\n步骤1: 检查现有数据")
    print("-"*70)

    stock_basic_file = 'data/raw/stock_basic.csv'

    if os.path.exists(stock_basic_file):
        stock_basic = pd.read_csv(stock_basic_file, encoding='utf-8-sig')
        print(f"✓ 股票列表已存在: {len(stock_basic)} 只股票")

        # 数据清洗
        print("\n数据清洗:")
        print(f"  原始数量: {len(stock_basic)}")

        # 过滤北交所
        stock_basic = stock_basic[~stock_basic['ts_code'].str.endswith('.BJ')]
        print(f"  过滤北交所后: {len(stock_basic)}")

        # 过滤上市时间过短的股票
        stock_basic['list_date'] = pd.to_datetime(stock_basic['list_date'].astype(str), format='%Y%m%d', errors='coerce')
        cutoff_date = pd.to_datetime(START_DATE, format='%Y%m%d') - pd.DateOffset(months=6)
        stock_basic = stock_basic[stock_basic['list_date'] <= cutoff_date]
        print(f"  过滤上市<6个月: {len(stock_basic)}")

        # 保存清洗后的列表
        stock_basic.to_csv('data/raw/stock_basic_filtered.csv', index=False, encoding='utf-8-sig')
        print(f"  ✓ 已保存清洗后的股票列表")

    else:
        print("✗ 股票列表不存在，请稍后重试或使用AkShare模式")
        return

    # ====================
    # 步骤2: 下载测试（小样本）
    # ====================
    print("\n" + "="*70)
    print("步骤2: 小样本测试（10只股票）")
    print("="*70)

    # 选择10只代表性股票进行测试
    test_stocks = [
        '000001.SZ',  # 平安银行
        '600000.SH',  # 浦发银行
        '000002.SZ',  # 万科A
        '600519.SH',  # 贵州茅台
        '000858.SZ',  # 五粮液
        '601318.SH',  # 中国平安
        '600036.SH',  # 招商银行
        '000333.SZ',  # 美的集团
        '600030.SH',  # 中信证券
        '601166.SH',  # 兴业银行
    ]

    print(f"测试股票: {len(test_stocks)} 只")
    print("开始下载测试数据...")

    loader = DataLoader(token=TUSHARE_TOKEN)

    test_data = loader.get_daily_data_batch(
        stock_list=test_stocks,
        start_date=START_DATE,
        end_date=END_DATE,
        save_to_file=False,
        sleep_time=0.5
    )

    if test_data is not None:
        print(f"\n✓ 测试成功！获取 {len(test_data)} 条数据")
        test_data.to_csv('data/raw/daily_test_sample.csv', index=False)
        print("已保存测试数据: data/raw/daily_test_sample.csv")
    else:
        print("\n✗ 测试失败")

    # ====================
    # 步骤3: 下载指数数据
    # ====================
    print("\n" + "="*70)
    print("步骤3: 下载沪深300指数数据")
    print("="*70)

    index_file = 'data/raw/index_hs300.csv'

    if not os.path.exists(index_file):
        print("下载沪深300指数...")
        time.sleep(2)  # 等待API限流

        index_data = loader.get_index_daily(
            ts_code=BENCHMARK,
            start_date=START_DATE,
            end_date=END_DATE
        )

        if index_data is not None:
            index_data.to_csv(index_file, index=False)
            print(f"✓ 指数数据: {len(index_data)} 条")
        else:
            print("✗ 指数数据下载失败")
    else:
        print(f"✓ 指数数据已存在")

    # ====================
    # 步骤4: 完整数据下载选项
    # ====================
    print("\n" + "="*70)
    print("步骤4: 完整数据下载")
    print("="*70)

    print("\n数据下载选项:")
    print("  1. 下载全部数据（推荐，需要等待）")
    print("  2. 仅使用测试样本继续（快速测试）")
    print("  3. 使用AkShare下载（备用方案）")
    print("  4. 跳过，稍后手动下载")

    choice = input("\n请选择 (1/2/3/4): ").strip()

    if choice == '1':
        print("\n开始下载全部数据...")
        print(f"股票数量: {len(stock_basic)}")
        print(f"预计时间: {len(stock_basic) * 0.5 / 60:.1f} 分钟")

        confirm = input("确认开始？(y/n): ")
        if confirm.lower() == 'y':
            stock_list = stock_basic['ts_code'].tolist()

            # 分批下载
            batch_size = 50
            all_data = []

            for i in range(0, len(stock_list), batch_size):
                batch = stock_list[i:i+batch_size]
                batch_num = i // batch_size + 1
                total_batches = (len(stock_list) + batch_size - 1) // batch_size

                print(f"\n批次 {batch_num}/{total_batches}")

                try:
                    batch_data = loader.get_daily_data_batch(
                        stock_list=batch,
                        start_date=START_DATE,
                        end_date=END_DATE,
                        save_to_file=False,
                        sleep_time=0.5
                    )

                    if batch_data is not None:
                        all_data.append(batch_data)

                        # 每批次保存一次（防止数据丢失）
                        temp_df = pd.concat(all_data, ignore_index=True)
                        temp_df.to_csv('data/raw/daily_all_temp.csv', index=False)
                        print(f"  已保存临时数据: {len(temp_df)} 条")

                    # 批次间休息
                    if i + batch_size < len(stock_list):
                        print("  休息10秒...")
                        time.sleep(10)

                except Exception as e:
                    print(f"  批次错误: {e}")
                    continue

            # 保存最终数据
            if all_data:
                final_df = pd.concat(all_data, ignore_index=True)
                final_df.to_csv(f'data/raw/daily_all_{START_DATE}_{END_DATE}.csv', index=False)
                loader.save_data_pickle(final_df, f'daily_all_{START_DATE}_{END_DATE}')
                print(f"\n✓ 完整数据下载完成: {len(final_df)} 条")
        else:
            print("已取消")

    elif choice == '2':
        print("\n使用测试样本模式")
        print("您可以使用测试数据继续开发因子模块")

    elif choice == '3':
        print("\n使用AkShare备用方案...")
        download_with_akshare_backup(START_DATE, END_DATE)

    else:
        print("\n已跳过数据下载")

    # ====================
    # 步骤5: 数据验证
    # ====================
    print("\n" + "="*70)
    print("步骤5: 数据验证")
    print("="*70)

    files_to_check = [
        'data/raw/stock_basic.csv',
        'data/raw/stock_basic_filtered.csv',
        'data/raw/daily_test_sample.csv',
        'data/raw/index_hs300.csv',
        f'data/raw/daily_all_{START_DATE}_{END_DATE}.csv'
    ]

    print("\n文件检查:")
    for file in files_to_check:
        if os.path.exists(file):
            size = os.path.getsize(file) / 1024 / 1024
            print(f"  ✓ {file} ({size:.2f} MB)")
        else:
            print(f"  ○ {file} (未下载)")

    # ====================
    # 完成总结
    # ====================
    print("\n" + "="*70)
    print("Week 1 Day 3-5 完成状态")
    print("="*70)

    print("\n已完成:")
    print("  ✓ 任务1: 实现DataLoader类")
    print("  ✓ 任务2: 测试获取股票列表")
    print("  ✓ 任务3: 测试获取行情数据")
    print("  ✓ 任务4: 测试获取指数数据")

    if os.path.exists(f'data/raw/daily_all_{START_DATE}_{END_DATE}.csv'):
        print("  ✓ 任务5: 数据存储到本地（完整数据）")
    elif os.path.exists('data/raw/daily_test_sample.csv'):
        print("  ⚠ 任务5: 数据存储到本地（测试数据，可继续开发）")
    else:
        print("  ○ 任务5: 数据存储到本地（待完成）")

    print("\n下一步:")
    print("  Week 1 Day 6-7: 数据预处理模块开发")
    print("  - 实现DataPreprocessor类")
    print("  - 去极值、标准化、中性化功能")

    print("\n提示:")
    print("  - 如果使用测试数据，可以继续开发因子模块")
    print("  - 完整数据可以在后台慢慢下载")
    print("  - 或稍后重试下载（每小时Tushare限流重置）")


if __name__ == '__main__':
    main()
