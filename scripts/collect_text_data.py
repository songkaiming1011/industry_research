"""
Week 7 Day 1-2: 文本数据采集
采集财报、新闻、公告三类文本数据
"""
import pandas as pd
import numpy as np
import os
import time
from datetime import datetime, timedelta
import requests
from bs4 import BeautifulSoup


class TextDataCollector:
    """
    文本数据采集器

    数据源：
    1. 财报文本（Tushare）
    2. 新闻数据（Akshare）
    3. 公告数据（Tushare）
    """

    def __init__(self, tushare_token=None):
        """初始化采集器"""
        self.token = tushare_token

        # 初始化Tushare
        if self.token:
            import tushare as ts
            self.pro = ts.pro_api(self.token)
        else:
            self.pro = None
            print("[Warning] Tushare token未设置，部分功能不可用")

        # 创建数据目录
        os.makedirs('data/text', exist_ok=True)

        print("[TextDataCollector] 文本数据采集器初始化完成")

    def collect_financial_reports(self, stock_list, start_date='20220101', end_date='20241231'):
        """
        采集财报文本

        Parameters:
        -----------
        stock_list : list
            股票代码列表
        start_date : str
            开始日期
        end_date : str
            结束日期

        Returns:
        --------
        pd.DataFrame
            财报文本数据
        """
        print("\n[财报采集] 开始...")

        if self.pro is None:
            print("[Error] Tushare未初始化")
            return pd.DataFrame()

        all_reports = []

        for i, ts_code in enumerate(stock_list):
            print(f"  处理 {ts_code} ({i+1}/{len(stock_list)})")

            try:
                # 获取业绩快报
                express = self.pro.express(
                    ts_code=ts_code,
                    start_date=start_date,
                    end_date=end_date
                )

                if express is not None and len(express) > 0:
                    for _, row in express.iterrows():
                        report = {
                            'stock_code': ts_code,
                            'date': row['ann_date'],
                            'report_type': '业绩快报',
                            'content': self._format_express_report(row),
                            'source': 'tushare_express'
                        }
                        all_reports.append(report)

                # 获取业绩预告
                forecast = self.pro.forecast(
                    ts_code=ts_code,
                    start_date=start_date,
                    end_date=end_date
                )

                if forecast is not None and len(forecast) > 0:
                    for _, row in forecast.iterrows():
                        report = {
                            'stock_code': ts_code,
                            'date': row['ann_date'],
                            'report_type': '业绩预告',
                            'content': self._format_forecast_report(row),
                            'source': 'tushare_forecast'
                        }
                        all_reports.append(report)

                # 限流
                time.sleep(0.3)

            except Exception as e:
                print(f"    [Error] {ts_code}: {str(e)}")
                continue

        df = pd.DataFrame(all_reports)

        if len(df) > 0:
            # 保存
            output_path = 'data/text/financial_reports.csv'
            df.to_csv(output_path, index=False, encoding='utf-8-sig')
            print(f"\n[财报采集] 完成！共 {len(df)} 条记录")
            print(f"  保存至: {output_path}")
        else:
            print("\n[财报采集] 未获取到数据")

        return df

    def _format_express_report(self, row):
        """格式化业绩快报"""
        content = f"""
公司：{row['ts_code']}
报告期：{row['end_date']}
公告日期：{row['ann_date']}

主要财务数据：
- 营业总收入：{row.get('total_revenue', 'N/A')} 万元
- 营业利润：{row.get('operate_profit', 'N/A')} 万元
- 净利润：{row.get('total_profit', 'N/A')} 万元
- 每股收益：{row.get('basic_eps', 'N/A')} 元

业绩变动：
- 净利润同比增长：{row.get('yoy_net_profit', 'N/A')}%
- 营收同比增长：{row.get('yoy_sales', 'N/A')}%
"""
        return content.strip()

    def _format_forecast_report(self, row):
        """格式化业绩预告"""
        content = f"""
公司：{row['ts_code']}
报告期：{row['end_date']}
公告日期：{row['ann_date']}

业绩预告：
- 预告类型：{row.get('type', 'N/A')}
- 净利润变动幅度：{row.get('p_change_min', 'N/A')}% ~ {row.get('p_change_max', 'N/A')}%
- 业绩变动原因：{row.get('summary', '暂无说明')}
"""
        return content.strip()

    def collect_news_data(self, stock_list, start_date='20220101', end_date='20241231'):
        """
        采集新闻数据

        Parameters:
        -----------
        stock_list : list
            股票代码列表
        start_date : str
            开始日期
        end_date : str
            结束日期

        Returns:
        --------
        pd.DataFrame
            新闻数据
        """
        print("\n[新闻采集] 开始...")

        try:
            import akshare as ak
        except ImportError:
            print("[Error] akshare未安装，请运行: pip install akshare")
            return pd.DataFrame()

        all_news = []

        for i, ts_code in enumerate(stock_list):
            print(f"  处理 {ts_code} ({i+1}/{len(stock_list)})")

            # 转换为6位代码
            stock_code = ts_code.split('.')[0]

            try:
                # 获取个股新闻（东方财富）
                news_df = ak.stock_news_em(symbol=stock_code)

                if news_df is not None and len(news_df) > 0:
                    # 过滤日期
                    news_df['发布时间'] = pd.to_datetime(news_df['发布时间'])
                    start = pd.to_datetime(start_date)
                    end = pd.to_datetime(end_date)
                    news_df = news_df[(news_df['发布时间'] >= start) & (news_df['发布时间'] <= end)]

                    for _, row in news_df.iterrows():
                        news = {
                            'stock_code': ts_code,
                            'date': row['发布时间'].strftime('%Y%m%d'),
                            'title': row['新闻标题'],
                            'content': row['新闻内容'] if '新闻内容' in row else row['新闻标题'],
                            'source': '东方财富'
                        }
                        all_news.append(news)

                # 限流
                time.sleep(0.5)

            except Exception as e:
                print(f"    [Error] {ts_code}: {str(e)}")
                continue

        df = pd.DataFrame(all_news)

        if len(df) > 0:
            # 去重
            df = df.drop_duplicates(subset=['stock_code', 'date', 'title'])

            # 保存
            output_path = 'data/text/news.csv'
            df.to_csv(output_path, index=False, encoding='utf-8-sig')
            print(f"\n[新闻采集] 完成！共 {len(df)} 条记录")
            print(f"  保存至: {output_path}")
        else:
            print("\n[新闻采集] 未获取到数据")

        return df

    def collect_announcements(self, stock_list, start_date='20220101', end_date='20241231'):
        """
        采集公告数据

        Parameters:
        -----------
        stock_list : list
            股票代码列表
        start_date : str
            开始日期
        end_date : str
            结束日期

        Returns:
        --------
        pd.DataFrame
            公告数据
        """
        print("\n[公告采集] 开始...")

        if self.pro is None:
            print("[Error] Tushare未初始化")
            return pd.DataFrame()

        all_announcements = []

        for i, ts_code in enumerate(stock_list):
            print(f"  处理 {ts_code} ({i+1}/{len(stock_list)})")

            try:
                # 获取公告列表
                notices = self.pro.anns(
                    ts_code=ts_code,
                    start_date=start_date,
                    end_date=end_date
                )

                if notices is not None and len(notices) > 0:
                    for _, row in notices.iterrows():
                        announcement = {
                            'stock_code': ts_code,
                            'date': row['ann_date'],
                            'title': row['title'],
                            'content': row['title'],  # Tushare不提供公告全文
                            'source': 'tushare_anns'
                        }
                        all_announcements.append(announcement)

                # 限流
                time.sleep(0.3)

            except Exception as e:
                print(f"    [Error] {ts_code}: {str(e)}")
                continue

        df = pd.DataFrame(all_announcements)

        if len(df) > 0:
            # 去重
            df = df.drop_duplicates(subset=['stock_code', 'date', 'title'])

            # 保存
            output_path = 'data/text/announcements.csv'
            df.to_csv(output_path, index=False, encoding='utf-8-sig')
            print(f"\n[公告采集] 完成！共 {len(df)} 条记录")
            print(f"  保存至: {output_path}")
        else:
            print("\n[公告采集] 未获取到数据")

        return df

    def collect_all(self, stock_list, start_date='20220101', end_date='20241231'):
        """
        采集所有类型的文本数据

        Parameters:
        -----------
        stock_list : list
            股票代码列表
        start_date : str
            开始日期
        end_date : str
            结束日期

        Returns:
        --------
        dict
            包含所有数据的字典
        """
        print("="*70)
        print("文本数据采集 - 开始")
        print("="*70)

        results = {}

        # 1. 财报
        results['financial_reports'] = self.collect_financial_reports(
            stock_list, start_date, end_date
        )

        # 2. 新闻
        results['news'] = self.collect_news_data(
            stock_list, start_date, end_date
        )

        # 3. 公告
        results['announcements'] = self.collect_announcements(
            stock_list, start_date, end_date
        )

        # 统计
        print("\n" + "="*70)
        print("采集完成统计")
        print("="*70)
        for data_type, df in results.items():
            print(f"  {data_type}: {len(df)} 条")

        total = sum([len(df) for df in results.values()])
        print(f"\n  总计: {total} 条文本数据")

        return results


def main():
    """测试脚本"""
    print("="*70)
    print("Week 7 Day 1-2: 文本数据采集测试")
    print("="*70)

    # 测试股票列表（使用已有的10只股票）
    test_stocks = [
        '000001.SZ',  # 平安银行
        '000002.SZ',  # 万科A
        '600000.SH',  # 浦发银行
        '600519.SH',  # 贵州茅台
        '000858.SZ',  # 五粮液
    ]

    # 初始化采集器
    # 注意：需要配置Tushare token
    token = None  # 请替换为你的token
    if os.path.exists('config.py'):
        try:
            from config import TUSHARE_TOKEN
            token = TUSHARE_TOKEN
        except:
            pass

    collector = TextDataCollector(tushare_token=token)

    # 采集数据
    results = collector.collect_all(
        stock_list=test_stocks,
        start_date='20230101',
        end_date='20241231'
    )

    # 查看结果
    print("\n" + "="*70)
    print("数据预览")
    print("="*70)

    for data_type, df in results.items():
        if len(df) > 0:
            print(f"\n{data_type}:")
            print(df.head())


if __name__ == '__main__':
    main()
