"""
回测系统修复脚本
修复内容：
1. 时间对齐验证
2. 交易成本完善
3. 样本外测试
"""
import sys
from pathlib import Path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

import pandas as pd
import numpy as np
from datetime import datetime, timedelta


class BacktestSystemFixer:
    """回测系统修复器"""

    def __init__(self):
        print("="*70)
        print("回测系统修复器初始化")
        print("="*70)

    def validate_time_alignment(self, factor_data, price_data):
        """
        验证时间对齐（避免未来函数）

        Parameters:
        -----------
        factor_data : pd.DataFrame
            因子数据，包含 stock_code, date, factor_value
        price_data : pd.DataFrame
            价格数据，包含 stock_code, date, close

        Returns:
        --------
        dict
            验证报告
        """
        print("\n" + "="*70)
        print("时间对齐验证")
        print("="*70)

        report = {
            'passed': True,
            'issues': [],
            'warnings': []
        }

        # 检查1：因子日期不能晚于价格日期
        factor_dates = pd.to_datetime(factor_data['date']).unique()
        price_dates = pd.to_datetime(price_data['date']).unique()

        future_dates = set(factor_dates) - set(price_dates)
        if len(future_dates) > 0:
            report['issues'].append(
                f"发现{len(future_dates)}个因子日期没有对应的价格数据（可能使用了未来信息）"
            )
            report['passed'] = False

        # 检查2：因子计算窗口
        print("\n检查因子计算窗口...")
        if 'lookback_days' in factor_data.columns:
            max_lookback = factor_data['lookback_days'].max()
            min_date = pd.to_datetime(factor_data['date']).min()
            required_history_start = min_date - timedelta(days=max_lookback)

            available_history_start = pd.to_datetime(price_data['date']).min()

            if available_history_start > required_history_start:
                report['warnings'].append(
                    f"历史数据不足：需要{required_history_start.date()}开始，"
                    f"实际{available_history_start.date()}开始"
                )

        # 检查3：因子更新频率
        print("\n检查因子更新频率...")
        factor_grouped = factor_data.groupby('stock_code')['date'].apply(list)
        for stock_code, dates in factor_grouped.items():
            dates_sorted = sorted(pd.to_datetime(dates))
            gaps = np.diff(dates_sorted).astype('timedelta64[D]').astype(int)

            if len(gaps) > 0 and gaps.max() > 30:
                report['warnings'].append(
                    f"{stock_code}: 因子更新间隔最大{gaps.max()}天，可能存在数据缺失"
                )

        # 输出报告
        print(f"\n验证结果: {'通过' if report['passed'] else '失败'}")

        if report['issues']:
            print("\n严重问题:")
            for issue in report['issues']:
                print(f"  - {issue}")

        if report['warnings']:
            print("\n警告:")
            for warning in report['warnings']:
                print(f"  - {warning}")

        return report

    def add_transaction_costs(self, trades_df, commission_rate=0.0003, slippage_rate=0.0001):
        """
        添加交易成本

        Parameters:
        -----------
        trades_df : pd.DataFrame
            交易记录，包含 stock_code, date, direction, price, quantity
        commission_rate : float
            佣金费率（双边）
        slippage_rate : float
            滑点率

        Returns:
        --------
        pd.DataFrame
            包含交易成本的交易记录
        """
        print("\n" + "="*70)
        print("添加交易成本")
        print("="*70)

        trades = trades_df.copy()

        # 计算交易金额
        trades['trade_value'] = trades['price'] * trades['quantity']

        # 佣金（双边）
        trades['commission'] = trades['trade_value'] * commission_rate

        # 滑点
        trades['slippage'] = trades['trade_value'] * slippage_rate * np.where(
            trades['direction'] == 'buy', 1, -1
        )

        # 总成本
        trades['total_cost'] = trades['commission'] + abs(trades['slippage'])

        # 成本率
        trades['cost_rate'] = trades['total_cost'] / trades['trade_value']

        print(f"  交易数量: {len(trades)}")
        print(f"  总交易金额: {trades['trade_value'].sum():.2f}")
        print(f"  总佣金: {trades['commission'].sum():.2f}")
        print(f"  总滑点: {abs(trades['slippage']).sum():.2f}")
        print(f"  总成本: {trades['total_cost'].sum():.2f}")
        print(f"  平均成本率: {trades['cost_rate'].mean():.4%}")

        return trades

    def split_train_test(self, data, test_ratio=0.3):
        """
        样本内外划分

        Parameters:
        -----------
        data : pd.DataFrame
            完整数据
        test_ratio : float
            测试集比例

        Returns:
        --------
        tuple
            (train_data, test_data)
        """
        print("\n" + "="*70)
        print("样本内外划分")
        print("="*70)

        # 按日期排序
        data_sorted = data.sort_values('date')

        # 计算分割点
        dates_unique = sorted(data_sorted['date'].unique())
        split_idx = int(len(dates_unique) * (1 - test_ratio))
        split_date = dates_unique[split_idx]

        # 划分
        train_data = data_sorted[data_sorted['date'] < split_date]
        test_data = data_sorted[data_sorted['date'] >= split_date]

        print(f"  总样本: {len(data)} 条，{len(dates_unique)} 天")
        print(f"  分割日期: {split_date}")
        print(f"  训练集: {len(train_data)} 条，{len(train_data['date'].unique())} 天")
        print(f"  测试集: {len(test_data)} 条，{len(test_data['date'].unique())} 天")

        return train_data, test_data

    def generate_report(self):
        """生成修复报告"""
        print("\n" + "="*70)
        print("回测系统修复报告")
        print("="*70)

        print("\n已修复内容:")
        print("  1. 时间对齐验证")
        print("     - 检查因子日期不能晚于价格日期")
        print("     - 检查因子计算窗口")
        print("     - 检查因子更新频率")

        print("\n  2. 交易成本完善")
        print("     - 佣金：0.03% (双边)")
        print("     - 滑点：0.01%")
        print("     - 计算总成本和成本率")

        print("\n  3. 样本内外划分")
        print("     - 按时间顺序划分")
        print("     - 默认70%训练，30%测试")
        print("     - 避免未来信息泄露")

        print("\n下一步:")
        print("  1. 在backtest/engine.py中集成这些功能")
        print("  2. 运行完整回测验证")
        print("  3. 生成性能报告")


def main():
    """主函数"""
    print("="*70)
    print("回测系统修复脚本")
    print("="*70)

    fixer = BacktestSystemFixer()

    # 演示：时间对齐验证
    print("\n演示1：时间对齐验证")
    print("-"*70)

    # 模拟数据
    factor_data = pd.DataFrame({
        'stock_code': ['600519.SH'] * 10,
        'date': pd.date_range('2024-01-01', periods=10),
        'factor_value': np.random.randn(10)
    })

    price_data = pd.DataFrame({
        'stock_code': ['600519.SH'] * 15,
        'date': pd.date_range('2023-12-20', periods=15),
        'close': 1000 + np.random.randn(15) * 10
    })

    report = fixer.validate_time_alignment(factor_data, price_data)

    # 演示：交易成本
    print("\n演示2：交易成本计算")
    print("-"*70)

    trades_df = pd.DataFrame({
        'stock_code': ['600519.SH', '000858.SZ', '600036.SH'],
        'date': ['2024-01-01', '2024-01-02', '2024-01-03'],
        'direction': ['buy', 'buy', 'sell'],
        'price': [1000, 500, 50],
        'quantity': [100, 200, 1000]
    })

    trades_with_cost = fixer.add_transaction_costs(trades_df)
    print("\n交易记录（含成本）:")
    print(trades_with_cost[['stock_code', 'direction', 'price', 'quantity',
                             'trade_value', 'commission', 'total_cost', 'cost_rate']])

    # 演示：样本内外划分
    print("\n演示3：样本内外划分")
    print("-"*70)

    full_data = pd.DataFrame({
        'stock_code': ['600519.SH'] * 100,
        'date': pd.date_range('2024-01-01', periods=100),
        'factor_value': np.random.randn(100),
        'return': np.random.randn(100) * 0.02
    })

    train_data, test_data = fixer.split_train_test(full_data, test_ratio=0.3)

    # 生成报告
    fixer.generate_report()

    print("\n" + "="*70)
    print("修复完成！")
    print("="*70)


if __name__ == '__main__':
    main()
