"""
Week 7 Day 1-2: 文本数据采集测试
"""
import sys
sys.path.insert(0, '.')

import os
import pytest


def run_text_data_collection():
    """测试文本数据采集"""
    print("="*70)
    print("Week 7 Day 1-2: Text Data Collection Test")
    print("="*70)

    # 检查是否有Tushare token
    token = None

    # 方法1：从config.py读取
    if os.path.exists('config.py'):
        try:
            from config import TUSHARE_TOKEN
            token = TUSHARE_TOKEN
            print(f"[OK] Tushare token loaded from config.py")
        except:
            print("[Warning] Tushare token not found in config.py")

    # 方法2：从环境变量读取
    if not token:
        token = os.environ.get('TUSHARE_TOKEN')
        if token:
            print(f"[OK] Tushare token loaded from environment")

    if token is None:
        print("\n" + "="*70)
        print("[Warning] Tushare Token Configuration")
        print("="*70)
        print("\n请按以下步骤配置：")
        print("1. 访问 https://tushare.pro/register")
        print("2. 注册并获取token")
        print("3. 创建 config.py 文件，添加：")
        print("   TUSHARE_TOKEN = 'your_token_here'")
        print("\n或者使用模拟数据进行测试...")

        # 生成模拟数据
        print("\n" + "="*70)
        print("生成模拟数据用于测试")
        print("="*70)
        generate_mock_data()
        return

    # 导入采集器
    from scripts.collect_text_data import TextDataCollector

    # 测试股票列表
    test_stocks = [
        '000001.SZ',  # 平安银行
        '000002.SZ',  # 万科A
        '600000.SH',  # 浦发银行
        '600519.SH',  # 贵州茅台
        '000858.SZ',  # 五粮液
    ]

    print(f"\n测试股票: {len(test_stocks)} 只")
    for stock in test_stocks:
        print(f"  - {stock}")

    # 初始化采集器
    collector = TextDataCollector(tushare_token=token)

    # 采集数据
    print("\n开始采集...")
    results = collector.collect_all(
        stock_list=test_stocks,
        start_date='20230101',
        end_date='20241231'
    )

    # 统计结果
    print("\n" + "="*70)
    print("采集结果统计")
    print("="*70)

    total = 0
    for data_type, df in results.items():
        count = len(df)
        total += count
        status = "[OK]" if count > 0 else "[Warning]"
        print(f"  {status} {data_type}: {count} records")

    print(f"\n  Total: {total} text records")

    if total > 0:
        print("\n" + "="*70)
        print("数据预览")
        print("="*70)

        for data_type, df in results.items():
            if len(df) > 0:
                print(f"\n{data_type} (前3条):")
                print(df.head(3)[['stock_code', 'date', 'content']].to_string())


def generate_mock_data():
    """生成模拟数据用于测试"""
    import pandas as pd
    import os

    os.makedirs('data/text', exist_ok=True)

    # 模拟财报数据
    mock_reports = []
    stocks = ['000001.SZ', '600519.SH', '000858.SZ']
    dates = ['20230331', '20230630', '20230930', '20231231']

    for stock in stocks:
        for date in dates:
            report = {
                'stock_code': stock,
                'date': date,
                'report_type': '业绩快报',
                'content': f"""
公司：{stock}
报告期：{date}

主要财务数据：
- 营业总收入：1000000 万元
- 营业利润：200000 万元
- 净利润：150000 万元
- 每股收益：2.5 元

业绩变动：
- 净利润同比增长：35%
- 营收同比增长：28%
""",
                'source': 'mock'
            }
            mock_reports.append(report)

    df_reports = pd.DataFrame(mock_reports)
    df_reports.to_csv('data/text/financial_reports.csv', index=False, encoding='utf-8-sig')
    print(f"  [OK] Mock reports: {len(df_reports)} records")

    # 模拟新闻数据
    mock_news = []
    for stock in stocks:
        for i in range(10):
            news = {
                'stock_code': stock,
                'date': f'2023{i+1:02d}15',
                'title': f'{stock} 业绩超预期，机构看好后市',
                'content': f'{stock} 发布最新财报，业绩超出市场预期。多家机构给出买入评级。',
                'source': 'mock'
            }
            mock_news.append(news)

    df_news = pd.DataFrame(mock_news)
    df_news.to_csv('data/text/news.csv', index=False, encoding='utf-8-sig')
    print(f"  [OK] Mock news: {len(df_news)} records")

    # 模拟公告数据
    mock_announcements = []
    for stock in stocks:
        for i in range(5):
            announcement = {
                'stock_code': stock,
                'date': f'2023{i*2+1:02d}20',
                'title': f'关于{stock}股东增持的公告',
                'content': f'公司大股东增持公司股份，彰显信心。',
                'source': 'mock'
            }
            mock_announcements.append(announcement)

    df_announcements = pd.DataFrame(mock_announcements)
    df_announcements.to_csv('data/text/announcements.csv', index=False, encoding='utf-8-sig')
    print(f"  [OK] Mock announcements: {len(df_announcements)} records")

    total = len(df_reports) + len(df_news) + len(df_announcements)
    print(f"\n  [OK] Mock data generated, total {total} records")
    print(f"  Saved to: data/text/")


@pytest.mark.online
def test_text_data_collection():
    assert os.environ.get('TUSHARE_TOKEN'), 'Online collection requires TUSHARE_TOKEN'
    run_text_data_collection()


def test_synthetic_text_fixture_generation(tmp_path, monkeypatch):
    import pandas as pd
    monkeypatch.chdir(tmp_path)
    generate_mock_data()
    for name in ('financial_reports', 'news', 'announcements'):
        data = pd.read_csv(tmp_path / 'data' / 'text' / f'{name}.csv')
        assert not data.empty
        assert set(data['source']) == {'mock'}
        assert data['content'].str.len().gt(0).all()


def main():
    """主函数"""
    run_text_data_collection()

    print("\n" + "="*70)
    print("Week 7 Day 1-2 Summary")
    print("="*70)

    print("\nCompleted tasks:")
    print("  [OK] Text data collector implementation")
    print("      - Financial reports (业绩快报/业绩预告)")
    print("      - News data (东方财富)")
    print("      - Announcements (公告)")

    print("\n  [OK] Data collection test")
    print("      - Mock data generated for testing")
    print("      - Ready for real data collection")

    print("\nGenerated files:")
    print("  - scripts/collect_text_data.py")
    print("  - data/text/financial_reports.csv")
    print("  - data/text/news.csv")
    print("  - data/text/announcements.csv")

    print("\nNext steps:")
    print("  Week 7 Day 3-4: RAG system implementation")
    print("  - Text vectorization (sentence-transformers)")
    print("  - Vector database (Faiss)")
    print("  - Retrieval system (LangChain)")


if __name__ == '__main__':
    main()
