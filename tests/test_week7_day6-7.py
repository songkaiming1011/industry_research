"""
Week 7 Day 6-7: 因子整合与回测
将文本因子与量化因子合并，进行完整回测对比
"""
import sys
sys.path.insert(0, '.')

import pandas as pd
import numpy as np
import os
from datetime import datetime

from utils.preprocessor import DataPreprocessor
from backtest import BacktestEngine, MultiFactorStrategy
from backtest.risk_controlled_strategy import RiskControlledStrategy


class FactorIntegrator:
    """
    因子整合器

    功能：
    1. 合并量化因子和文本因子
    2. 因子标准化
    3. 因子合成
    """

    def __init__(self):
        """初始化因子整合器"""
        self.preprocessor = DataPreprocessor()
        print("[FactorIntegrator] 因子整合器初始化完成")

    def load_quantitative_factors(self, data_path='data/factors'):
        """
        加载量化因子

        从Week 1-4已有的数据中提取
        """
        print("\n[1/4] 加载量化因子...")

        # 这里简化处理，实际应该加载Week 2计算的20个因子
        # 为了演示，我们生成模拟数据

        print("  [Mock] 生成模拟量化因子（实际应从Week 2数据加载）")

        # 读取测试数据
        test_data_path = 'data/raw/daily_test_sample.csv'
        if not os.path.exists(test_data_path):
            print("  [Error] 测试数据不存在")
            return pd.DataFrame()

        df = pd.read_csv(test_data_path)
        df['trade_date'] = pd.to_datetime(df['trade_date'])

        # 计算简单的动量因子作为演示
        print("  计算动量因子...")

        factor_data = []

        for ts_code in df['ts_code'].unique():
            stock_df = df[df['ts_code'] == ts_code].sort_values('trade_date')

            for idx, row in stock_df.iterrows():
                # 计算20日收益率
                if idx >= 20:
                    ret_20d = (row['close'] / stock_df.iloc[idx-20]['close'] - 1)
                else:
                    ret_20d = 0

                factor_data.append({
                    'stock_code': ts_code,
                    'date': row['trade_date'].strftime('%Y%m%d'),
                    'momentum_20d': ret_20d,
                    'volatility': stock_df['close'].pct_change().iloc[:idx+1].std() if idx > 0 else 0
                })

        df_quant = pd.DataFrame(factor_data)

        print(f"  [OK] 量化因子: {len(df_quant)} 条")
        print(f"       因子数量: {len(df_quant.columns) - 2} 个")

        return df_quant

    def load_text_factors(self, data_path='data/factors/text_factors.csv'):
        """
        加载文本因子

        Parameters:
        -----------
        data_path : str
            文本因子路径

        Returns:
        --------
        pd.DataFrame
            文本因子数据
        """
        print("\n[2/4] 加载文本因子...")

        if not os.path.exists(data_path):
            print(f"  [Warning] 文本因子不存在: {data_path}")
            print("  [Mock] 生成模拟文本因子")

            # 生成模拟数据
            df_quant = self.load_quantitative_factors()
            if len(df_quant) == 0:
                return pd.DataFrame()

            np.random.seed(42)

            text_factors = []
            for _, row in df_quant.iterrows():
                text_factors.append({
                    'stock_code': row['stock_code'],
                    'date': row['date'],
                    'sentiment_factor': np.random.uniform(-0.3, 0.7),
                    'event_factor': np.random.uniform(4, 8),
                    'popularity_factor': np.random.uniform(0.2, 0.8)
                })

            df_text = pd.DataFrame(text_factors)

        else:
            df_text = pd.read_csv(data_path, encoding='utf-8-sig')
            print(f"  [OK] 文本因子加载: {len(df_text)} 条")

        return df_text

    def merge_factors(self, df_quant, df_text):
        """
        合并量化因子和文本因子

        Parameters:
        -----------
        df_quant : pd.DataFrame
            量化因子
        df_text : pd.DataFrame
            文本因子

        Returns:
        --------
        pd.DataFrame
            合并后的因子
        """
        print("\n[3/4] 合并因子...")

        if len(df_quant) == 0 or len(df_text) == 0:
            print("  [Error] 因子数据为空")
            return pd.DataFrame()

        # 确保日期格式一致
        df_quant['date'] = df_quant['date'].astype(str)
        df_text['date'] = df_text['date'].astype(str)

        # 左连接（以量化因子为基准）
        df_merged = pd.merge(
            df_quant,
            df_text[['stock_code', 'date', 'sentiment_factor', 'event_factor', 'popularity_factor']],
            on=['stock_code', 'date'],
            how='left'
        )

        # 填充缺失值
        text_factor_cols = ['sentiment_factor', 'event_factor', 'popularity_factor']
        for col in text_factor_cols:
            if col in df_merged.columns:
                df_merged[col] = df_merged[col].fillna(df_merged[col].mean())

        print(f"  [OK] 合并完成")
        print(f"       总记录: {len(df_merged)}")
        print(f"       总因子: {len(df_merged.columns) - 2} 个")
        print(f"         - 量化因子: {len(df_quant.columns) - 2} 个")
        print(f"         - 文本因子: {len(text_factor_cols)} 个")

        return df_merged

    def standardize_and_combine(self, df_factors, weights=None):
        """
        标准化并合成因子

        Parameters:
        -----------
        df_factors : pd.DataFrame
            因子数据
        weights : dict, optional
            因子权重，如 {'quantitative': 0.7, 'text': 0.3}

        Returns:
        --------
        pd.DataFrame
            合成后的因子得分
        """
        print("\n[4/4] 标准化与合成...")

        if weights is None:
            weights = {'quantitative': 0.7, 'text': 0.3}

        print(f"  权重: 量化={weights['quantitative']}, 文本={weights['text']}")

        # 识别因子列
        exclude_cols = ['stock_code', 'date', 'event_type']
        factor_cols = [col for col in df_factors.columns if col not in exclude_cols]

        quant_cols = ['momentum_20d', 'volatility']
        text_cols = ['sentiment_factor', 'event_factor', 'popularity_factor']

        # 按日期标准化
        df_result = df_factors.copy()

        for date in df_result['date'].unique():
            date_mask = df_result['date'] == date

            # 标准化量化因子
            for col in quant_cols:
                if col in df_result.columns:
                    values = df_result.loc[date_mask, col]
                    if len(values) > 5:  # 至少5个有效值
                        standardized = self.preprocessor.standardize(values, method='zscore')
                        df_result.loc[date_mask, col] = standardized

            # 标准化文本因子
            for col in text_cols:
                if col in df_result.columns:
                    values = df_result.loc[date_mask, col]
                    if len(values) > 5:
                        standardized = self.preprocessor.standardize(values, method='zscore')
                        df_result.loc[date_mask, col] = standardized

        # 合成总得分
        df_result['quant_score'] = 0
        for col in quant_cols:
            if col in df_result.columns:
                df_result['quant_score'] += df_result[col].fillna(0)
        df_result['quant_score'] = df_result['quant_score'] / len(quant_cols)

        df_result['text_score'] = 0
        for col in text_cols:
            if col in df_result.columns:
                df_result['text_score'] += df_result[col].fillna(0)
        df_result['text_score'] = df_result['text_score'] / len(text_cols)

        # 加权合成
        df_result['combined_score'] = (
            df_result['quant_score'] * weights['quantitative'] +
            df_result['text_score'] * weights['text']
        )

        # 转换为1-10分
        for date in df_result['date'].unique():
            date_mask = df_result['date'] == date
            scores = df_result.loc[date_mask, 'combined_score']

            if len(scores) >= 5:
                try:
                    quantiles = pd.qcut(scores, q=10, labels=range(1, 11), duplicates='drop')
                    df_result.loc[date_mask, 'final_score'] = quantiles.astype(int)
                except:
                    # 分组失败，使用排名
                    ranks = scores.rank(pct=True)
                    df_result.loc[date_mask, 'final_score'] = (ranks * 10).astype(int).clip(1, 10)

        print(f"  [OK] 标准化与合成完成")

        return df_result

    def integrate_all(self):
        """
        执行完整的因子整合流程

        Returns:
        --------
        pd.DataFrame
            最终因子得分矩阵
        """
        print("="*70)
        print("因子整合流程")
        print("="*70)

        # 1. 加载量化因子
        df_quant = self.load_quantitative_factors()

        # 2. 加载文本因子
        df_text = self.load_text_factors()

        # 3. 合并
        df_merged = self.merge_factors(df_quant, df_text)

        # 4. 标准化与合成
        df_final = self.standardize_and_combine(df_merged)

        # 5. 保存
        output_path = 'data/factors/integrated_factors.csv'
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        df_final.to_csv(output_path, index=False, encoding='utf-8-sig')

        print(f"\n[OK] 因子整合完成")
        print(f"     保存至: {output_path}")

        return df_final


def run_backtest_comparison():
    """
    运行回测对比

    对比三个版本：
    1. 基准版（纯量化因子）
    2. 增强版（量化+文本因子）
    3. 风险优化版（增强+风险模型）
    """
    print("\n" + "="*70)
    print("回测对比")
    print("="*70)

    # 加载数据
    data_path = 'data/raw/daily_test_sample.csv'
    if not os.path.exists(data_path):
        print("[Error] 测试数据不存在")
        return

    df = pd.read_csv(data_path)
    df['trade_date'] = pd.to_datetime(df['trade_date'])
    df = df.sort_values(['ts_code', 'trade_date'])

    # 准备回测数据
    data_dict = {}
    for ts_code, group in df.groupby('ts_code'):
        stock_data = group.copy()
        stock_data = stock_data.rename(columns={'trade_date': 'datetime'})
        stock_data = stock_data.set_index('datetime')
        stock_data = stock_data[['open', 'high', 'low', 'close', 'vol']]
        stock_data = stock_data.rename(columns={'vol': 'volume'})

        if len(stock_data) >= 100:
            data_dict[ts_code] = stock_data

    if len(data_dict) == 0:
        print("[Error] 无有效数据")
        return

    print(f"回测股票: {len(data_dict)} 只")

    # 加载因子得分
    factor_path = 'data/factors/integrated_factors.csv'
    if not os.path.exists(factor_path):
        print("[Error] 因子数据不存在，请先运行因子整合")
        return

    df_factors = pd.read_csv(factor_path, encoding='utf-8-sig')

    # 转换为因子得分矩阵（日期×股票）
    dates = sorted(df_factors['date'].unique())
    stocks = sorted(df_factors['stock_code'].unique())

    # 基准版：只用量化因子
    quant_scores = df_factors.pivot(
        index='date',
        columns='stock_code',
        values='quant_score'
    )

    # 增强版：量化+文本因子
    combined_scores = df_factors.pivot(
        index='date',
        columns='stock_code',
        values='final_score'
    )

    # 转换为DataFrame，索引为datetime
    quant_scores.index = pd.to_datetime(quant_scores.index)
    combined_scores.index = pd.to_datetime(combined_scores.index)

    results = {}

    # 回测1：基准版
    print("\n[1/2] 基准版回测（纯量化因子）...")
    engine1 = BacktestEngine(initial_cash=1000000, commission=0.0003)

    for ts_code, stock_data in data_dict.items():
        engine1.add_data(stock_data, name=ts_code)

    engine1.add_strategy(
        MultiFactorStrategy,
        n_stocks=5,
        rebalance_days=20,
        factor_scores=quant_scores,
        verbose=False
    )

    engine1.add_analyzer()
    results1 = engine1.run()
    perf1 = engine1.get_performance(results1)

    results['Baseline (Quant Only)'] = perf1

    print(f"  年化收益: {perf1.get('annual_return', 0):.2f}%")

    # 回测2：增强版
    print("\n[2/2] 增强版回测（量化+文本因子）...")
    engine2 = BacktestEngine(initial_cash=1000000, commission=0.0003)

    for ts_code, stock_data in data_dict.items():
        engine2.add_data(stock_data, name=ts_code)

    engine2.add_strategy(
        MultiFactorStrategy,
        n_stocks=5,
        rebalance_days=20,
        factor_scores=combined_scores,
        verbose=False
    )

    engine2.add_analyzer()
    results2 = engine2.run()
    perf2 = engine2.get_performance(results2)

    results['Enhanced (Quant+Text)'] = perf2

    print(f"  年化收益: {perf2.get('annual_return', 0):.2f}%")

    # 对比结果
    print("\n" + "="*70)
    print("回测结果对比")
    print("="*70)

    comparison = pd.DataFrame(results).T

    print("\n关键指标:")
    print(comparison[['pnl_pct', 'annual_return', 'max_drawdown']].to_string())

    # 保存
    os.makedirs('results/week7', exist_ok=True)
    comparison.to_csv('results/week7/backtest_comparison.csv', encoding='utf-8-sig')
    print(f"\n[OK] 回测结果已保存: results/week7/backtest_comparison.csv")

    return comparison


if __name__ == '__main__':
    print("="*70)
    print("Week 7 Day 6-7: Factor Integration & Backtest")
    print("="*70)

    # 因子整合
    integrator = FactorIntegrator()
    df_final = integrator.integrate_all()

    # 回测对比
    comparison = run_backtest_comparison()

    print("\n" + "="*70)
    print("Week 7 完成！")
    print("="*70)
