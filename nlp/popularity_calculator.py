"""
舆情因子计算器（统计方法，不使用LLM）
基于：新闻数量、来源多样性、时间衰减
"""
import pandas as pd
import numpy as np
from datetime import datetime, timedelta


class PopularityFactorCalculator:
    """
    舆情因子计算器

    使用纯统计方法，不调用LLM
    """

    def __init__(self, time_decay_halflife=3):
        """
        初始化

        Parameters:
        -----------
        time_decay_halflife : int
            时间衰减半衰期（天）
        """
        self.time_decay_halflife = time_decay_halflife
        print(f"[PopularityCalculator] 初始化完成，半衰期={time_decay_halflife}天")

    def _time_decay(self, days_ago):
        """
        时间衰减函数（指数衰减）

        Parameters:
        -----------
        days_ago : int or array
            距离当前的天数

        Returns:
        --------
        float or array
            衰减权重 [0, 1]
        """
        return np.exp(-days_ago / self.time_decay_halflife)

    def calculate_popularity(self, stock_code, target_date, text_data, window_days=7):
        """
        计算单只股票的舆情热度

        Parameters:
        -----------
        stock_code : str
            股票代码
        target_date : str or datetime
            目标日期
        text_data : pd.DataFrame
            文本数据，包含 stock_code, date, source
        window_days : int
            时间窗口（天）

        Returns:
        --------
        float
            舆情热度 [0, 1]
        """
        # 转换日期（统一为datetime）
        if isinstance(target_date, str):
            target_date = pd.to_datetime(target_date)
        elif hasattr(target_date, 'date'):  # 如果是date对象
            target_date = pd.to_datetime(target_date)

        # 过滤该股票的相关文本
        stock_texts = text_data[text_data['stock_code'] == stock_code].copy()

        if len(stock_texts) == 0:
            return 0.0

        # 转换日期（统一为datetime）
        if 'published_at' in stock_texts.columns:
            stock_texts['date'] = pd.to_datetime(stock_texts['published_at'])
        else:
            stock_texts['date'] = pd.to_datetime(stock_texts['date'])

        # 过滤时间窗口
        window_start = target_date - timedelta(days=window_days)
        recent_texts = stock_texts[
            (stock_texts['date'] >= window_start) &
            (stock_texts['date'] <= target_date)
        ]

        if len(recent_texts) == 0:
            return 0.0

        # 1. 新闻数量得分（30%权重）
        news_count = len(recent_texts)
        news_count_score = min(news_count / 10, 1.0)  # 10条为满分

        # 2. 来源多样性得分（30%权重）
        if 'source' in recent_texts.columns:
            sources = recent_texts['source'].nunique()
            source_diversity_score = min(sources / 5, 1.0)  # 5个来源为满分
        else:
            source_diversity_score = 0.5

        # 3. 时间衰减加权得分（40%权重）
        days_ago = (target_date - recent_texts['date']).dt.days
        decay_weights = self._time_decay(days_ago.values)
        time_weighted_score = decay_weights.mean()

        # 4. 加权合成
        popularity = (
            0.3 * news_count_score +
            0.3 * source_diversity_score +
            0.4 * time_weighted_score
        )

        return float(popularity)

    def batch_calculate_popularity(self, text_data, stock_dates, window_days=7):
        """
        批量计算舆情因子

        Parameters:
        -----------
        text_data : pd.DataFrame
            文本数据
        stock_dates : pd.DataFrame
            股票日期对，包含 stock_code, date
        window_days : int
            时间窗口（天）

        Returns:
        --------
        pd.DataFrame
            包含 stock_code, date, popularity_factor
        """
        print("\n" + "="*70)
        print("批量计算舆情因子（统计方法）")
        print("="*70)

        print(f"  股票-日期对: {len(stock_dates)} 个")
        print(f"  时间窗口: {window_days} 天")

        results = []

        for idx, row in stock_dates.iterrows():
            stock_code = row['stock_code']
            date = row['date']

            # 计算舆情（传入前先转换为datetime）
            if not isinstance(date, pd.Timestamp):
                date = pd.to_datetime(date)

            popularity = self.calculate_popularity(
                stock_code, date, text_data, window_days
            )

            results.append({
                'stock_code': stock_code,
                'date': date.date() if hasattr(date, 'date') else date,
                'popularity_factor': popularity
            })

            # 进度
            if (idx + 1) % 500 == 0:
                print(f"    Progress: {idx + 1}/{len(stock_dates)}")

        df_popularity = pd.DataFrame(results)

        print(f"\n  [OK] 计算完成: {len(df_popularity)} 条")
        print(f"  舆情因子统计:")
        print(f"    均值: {df_popularity['popularity_factor'].mean():.4f}")
        print(f"    标准差: {df_popularity['popularity_factor'].std():.4f}")
        print(f"    最小值: {df_popularity['popularity_factor'].min():.4f}")
        print(f"    最大值: {df_popularity['popularity_factor'].max():.4f}")

        return df_popularity


if __name__ == '__main__':
    print("="*70)
    print("舆情因子计算器 - 测试")
    print("="*70)

    # 生成测试数据
    np.random.seed(42)

    stocks = ['600519.SH', '000858.SZ', '600036.SH']
    dates = pd.date_range('2024-01-01', '2024-01-31', freq='D')

    # 模拟文本数据
    text_data = []
    for stock in stocks:
        for date in dates:
            # 随机生成1-5条新闻
            n_news = np.random.randint(0, 6)
            for i in range(n_news):
                text_data.append({
                    'stock_code': stock,
                    'date': date,
                    'source': np.random.choice(['新浪', '东方财富', '证券时报', '财联社']),
                    'content': f'新闻内容{i}'
                })

    df_texts = pd.DataFrame(text_data)
    print(f"\n生成测试数据: {len(df_texts)} 条文本")

    # 初始化计算器
    calculator = PopularityFactorCalculator(time_decay_halflife=3)

    # 测试单个计算
    print("\n测试单个股票:")
    popularity = calculator.calculate_popularity(
        '600519.SH',
        '2024-01-15',
        df_texts,
        window_days=7
    )
    print(f"  600519.SH @ 2024-01-15: {popularity:.4f}")

    # 测试批量计算
    print("\n测试批量计算:")
    stock_dates = pd.DataFrame({
        'stock_code': stocks * 10,
        'date': [dates[i] for i in range(30)]
    })

    df_popularity = calculator.batch_calculate_popularity(
        df_texts,
        stock_dates,
        window_days=7
    )

    print("\n结果预览:")
    print(df_popularity.head(10))

    print("\n" + "="*70)
    print("测试完成！完全不调用LLM，纯统计计算")
    print("="*70)
