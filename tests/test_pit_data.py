"""
点时数据测试用例 (Point-in-Time Data Tests)

功能：
1. 测试点时数据对齐器的各项功能
2. 验证未来数据泄漏检测
3. 测试交易日历功能
4. 测试数据验证器

作者：股票策略开发团队
日期：2024-10-20
版本：v2.0
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import unittest
import pandas as pd
import numpy as np
from datetime import datetime, timedelta

from utils.pit_data_aligner import PointInTimeAligner
from utils.trading_calendar import TradingCalendar
from utils.data_validator import DataValidator


class TestTradingCalendar(unittest.TestCase):
    """测试交易日历功能"""

    def setUp(self):
        """测试前准备"""
        self.calendar = TradingCalendar(
            start_date='2023-01-01',
            end_date='2024-12-31'
        )

    def test_is_trading_day(self):
        """测试交易日判断"""
        # 周五应该是交易日
        self.assertTrue(self.calendar.is_trading_day('2024-03-15'))

        # 周六不是交易日
        self.assertFalse(self.calendar.is_trading_day('2024-03-16'))

        # 周日不是交易日
        self.assertFalse(self.calendar.is_trading_day('2024-03-17'))

    def test_get_next_trading_day(self):
        """测试获取下一个交易日"""
        # 周五的下一个交易日应该是下周一
        next_day = self.calendar.get_next_trading_day('2024-03-15', n=1)
        self.assertEqual(next_day.date(), pd.Timestamp('2024-03-18').date())

    def test_count_trading_days(self):
        """测试交易日计数"""
        # 2024年1月1日到1月31日
        count = self.calendar.count_trading_days('2024-01-01', '2024-01-31', inclusive='both')
        # 应该有约20-22个交易日
        self.assertGreater(count, 15)
        self.assertLess(count, 25)

    def test_trading_calendar_range(self):
        """测试交易日历范围"""
        info = self.calendar.get_info()

        # 验证起止日期
        self.assertEqual(info['start_date'], '2023-01-01')
        self.assertEqual(info['end_date'], '2024-12-31')

        # 验证交易日总数（2年约480-490个交易日）
        self.assertGreater(info['total_trading_days'], 450)
        self.assertLess(info['total_trading_days'], 500)


class TestPointInTimeAligner(unittest.TestCase):
    """测试点时数据对齐器"""

    def setUp(self):
        """测试前准备"""
        self.aligner = PointInTimeAligner()

    def test_align_fundamental_data(self):
        """测试财务数据对齐"""
        # 创建测试数据
        df = pd.DataFrame({
            'security_id': ['600519.SH', '000858.SZ'],
            'end_date': ['2023-12-31', '2023-12-31'],
            'f_ann_date': ['2024-03-15', '2024-03-20'],
            'net_profit': [100.5, 50.2]
        })

        # 对齐数据
        aligned_df = self.aligner.align_fundamental_data(df, announcement_date_col='f_ann_date')

        # 验证字段存在
        self.assertIn('published_at', aligned_df.columns)
        self.assertIn('effective_at', aligned_df.columns)

        # 验证时间顺序
        self.assertTrue((aligned_df['effective_at'] >= aligned_df['published_at']).all())

    def test_align_text_data(self):
        """测试文本数据对齐"""
        # 创建测试数据
        df = pd.DataFrame({
            'document_id': ['doc001', 'doc002'],
            'security_id': ['600519.SH', '000858.SZ'],
            'content': ['利好消息1', '利好消息2'],
            'published_at': ['2024-03-15 18:30:00', '2024-03-20 09:00:00']
        })

        # 对齐数据
        aligned_df = self.aligner.align_text_data(df)

        # 验证字段存在
        self.assertIn('effective_at', aligned_df.columns)

        # 验证时间顺序
        self.assertTrue((aligned_df['effective_at'] >= aligned_df['published_at']).all())

    def test_merge_asof(self):
        """测试时序合并"""
        # 创建左表（日线数据）
        left_df = pd.DataFrame({
            'security_id': ['600519.SH'] * 5,
            'trade_date': pd.date_range('2024-03-11', periods=5, freq='D')
        })

        # 创建右表（财务数据）
        right_df = pd.DataFrame({
            'security_id': ['600519.SH', '600519.SH'],
            'trade_date': ['2024-03-12', '2024-03-14'],
            'net_profit': [100.0, 105.0]
        })

        # 时序合并
        merged_df = self.aligner.merge_asof(
            left_df,
            right_df,
            on='trade_date',
            by='security_id'
        )

        # 验证合并结果
        self.assertEqual(len(merged_df), len(left_df))
        self.assertIn('net_profit', merged_df.columns)

    def test_get_asof_data(self):
        """测试as-of查询"""
        # 创建测试数据
        df = pd.DataFrame({
            'security_id': ['600519.SH', '600519.SH', '600519.SH'],
            'effective_at': ['2024-03-10', '2024-03-15', '2024-03-20'],
            'value': [100, 105, 110]
        })
        df['effective_at'] = pd.to_datetime(df['effective_at'])

        # 查询截至2024-03-16的数据
        result_df = self.aligner.get_asof_data(df, as_of_date='2024-03-16')

        # 应该只返回前两条
        self.assertEqual(len(result_df), 2)
        self.assertEqual(result_df['value'].max(), 105)

    def test_validate_no_future_leakage(self):
        """测试未来数据泄漏检测"""
        # 创建无泄漏的数据
        df_valid = pd.DataFrame({
            'factor_date': ['2024-03-20', '2024-03-21'],
            'effective_at': ['2024-03-18', '2024-03-19']
        })
        df_valid['factor_date'] = pd.to_datetime(df_valid['factor_date'])
        df_valid['effective_at'] = pd.to_datetime(df_valid['effective_at'])

        # 应该通过验证
        is_valid = self.aligner.validate_no_future_leakage(
            df_valid,
            calculation_date_col='factor_date',
            data_date_col='effective_at'
        )
        self.assertTrue(is_valid)

        # 创建有泄漏的数据
        df_invalid = pd.DataFrame({
            'factor_date': ['2024-03-15', '2024-03-16'],
            'effective_at': ['2024-03-18', '2024-03-19']
        })
        df_invalid['factor_date'] = pd.to_datetime(df_invalid['factor_date'])
        df_invalid['effective_at'] = pd.to_datetime(df_invalid['effective_at'])

        # 应该检测到泄漏
        is_valid = self.aligner.validate_no_future_leakage(
            df_invalid,
            calculation_date_col='factor_date',
            data_date_col='effective_at'
        )
        self.assertFalse(is_valid)


class TestDataValidator(unittest.TestCase):
    """测试数据验证器"""

    def setUp(self):
        """测试前准备"""
        self.validator = DataValidator(verbose=False)

    def test_check_completeness(self):
        """测试完整性检查"""
        # 创建完整数据
        df_complete = pd.DataFrame({
            'security_id': ['600519.SH', '000858.SZ'],
            'value': [100.0, 200.0]
        })

        result = self.validator.check_completeness(
            df_complete,
            critical_fields=['security_id', 'value']
        )
        self.assertEqual(result['status'], 'PASS')

        # 创建有缺失的数据
        df_incomplete = pd.DataFrame({
            'security_id': ['600519.SH', None],
            'value': [100.0, 200.0]
        })

        result = self.validator.check_completeness(
            df_incomplete,
            critical_fields=['security_id']
        )
        self.assertEqual(result['status'], 'FAIL')

    def test_check_time_consistency(self):
        """测试时间一致性检查"""
        # 创建时间一致的数据
        df_consistent = pd.DataFrame({
            'published_at': ['2024-03-15 16:00:00', '2024-03-20 16:00:00'],
            'effective_at': ['2024-03-18 09:30:00', '2024-03-21 09:30:00']
        })

        result = self.validator.check_time_consistency(df_consistent)
        self.assertEqual(result['status'], 'PASS')

        # 创建时间不一致的数据
        df_inconsistent = pd.DataFrame({
            'published_at': ['2024-03-15 16:00:00', '2024-03-20 16:00:00'],
            'effective_at': ['2024-03-14 09:30:00', '2024-03-21 09:30:00']  # 第一条有问题
        })

        result = self.validator.check_time_consistency(df_inconsistent)
        self.assertEqual(result['status'], 'FAIL')
        self.assertGreater(result['inconsistent_count'], 0)

    def test_check_field_format(self):
        """测试字段格式检查"""
        # 创建格式正确的数据
        df_valid = pd.DataFrame({
            'security_id': ['600519.SH', '000858.SZ'],
            'value': [100.0, 200.0]
        })

        result = self.validator.check_field_format(df_valid, 'market')
        self.assertEqual(result['status'], 'PASS')

        # 创建格式错误的数据
        df_invalid = pd.DataFrame({
            'security_id': ['600519', '000858.SZ'],  # 第一个格式错误
            'value': [100.0, 200.0]
        })

        result = self.validator.check_field_format(df_invalid, 'market')
        self.assertEqual(result['status'], 'FAIL')

    def test_check_duplicates(self):
        """测试重复检查"""
        # 创建无重复数据
        df_unique = pd.DataFrame({
            'security_id': ['600519.SH', '000858.SZ'],
            'trade_date': ['2024-03-15', '2024-03-15']
        })

        result = self.validator.check_duplicates(df_unique, 'market')
        self.assertEqual(result['status'], 'PASS')

        # 创建有重复数据
        df_duplicated = pd.DataFrame({
            'security_id': ['600519.SH', '600519.SH', '000858.SZ'],
            'trade_date': ['2024-03-15', '2024-03-15', '2024-03-15']  # 前两条重复
        })

        result = self.validator.check_duplicates(df_duplicated, 'market')
        self.assertIn(result['status'], ['WARNING', 'FAIL'])

    def test_check_market_anomalies(self):
        """测试市场数据异常检测"""
        # 创建正常数据
        df_normal = pd.DataFrame({
            'open': [100.0, 50.0],
            'high': [105.0, 52.0],
            'low': [99.0, 49.0],
            'close': [103.0, 51.0]
        })

        result = self.validator.check_market_anomalies(df_normal)
        self.assertEqual(result['status'], 'PASS')

        # 创建异常数据（high < low）
        df_anomaly = pd.DataFrame({
            'open': [100.0, 50.0],
            'high': [98.0, 52.0],  # 第一条 high < low
            'low': [99.0, 49.0],
            'close': [103.0, 51.0]
        })

        result = self.validator.check_market_anomalies(df_anomaly)
        self.assertIn(result['status'], ['WARNING', 'FAIL'])

    def test_validate_all(self):
        """测试完整验证流程"""
        # 创建测试数据
        df = pd.DataFrame({
            'security_id': ['600519.SH', '000858.SZ'],
            'trade_date': ['2024-03-15', '2024-03-15'],
            'open': [100.0, 50.0],
            'high': [105.0, 52.0],
            'low': [99.0, 49.0],
            'close': [103.0, 51.0]
        })

        result = self.validator.validate_all(
            df,
            data_type='market',
            critical_fields=['security_id', 'trade_date', 'close']
        )

        # 验证结果结构
        self.assertIn('data_type', result)
        self.assertIn('total_rows', result)
        self.assertIn('checks', result)
        self.assertIn('overall_status', result)
        self.assertIn('passed', result)


class TestIntegration(unittest.TestCase):
    """集成测试"""

    def test_full_pipeline(self):
        """测试完整的数据处理管线"""
        # 1. 创建交易日历
        calendar = TradingCalendar(start_date='2024-01-01', end_date='2024-12-31')

        # 2. 创建对齐器
        aligner = PointInTimeAligner(trading_calendar=calendar.trading_days)

        # 3. 创建测试财务数据
        fundamental_data = pd.DataFrame({
            'security_id': ['600519.SH', '000858.SZ'],
            'end_date': ['2023-12-31', '2023-12-31'],
            'f_ann_date': ['2024-03-15', '2024-03-20'],
            'net_profit': [100.5, 50.2]
        })

        # 4. 对齐数据
        aligned_data = aligner.align_fundamental_data(fundamental_data)

        # 5. 验证数据
        validator = DataValidator(verbose=False)
        result = validator.validate_all(
            aligned_data,
            data_type='fundamental',
            critical_fields=['security_id', 'f_ann_date', 'published_at', 'effective_at']
        )

        # 6. 验证结果
        self.assertEqual(result['data_type'], 'fundamental')
        self.assertEqual(result['total_rows'], 2)
        self.assertIn('checks', result)

        # 时间一致性应该通过
        self.assertEqual(result['checks']['time_consistency']['status'], 'PASS')


def run_all_tests():
    """运行所有测试"""
    print("="*60)
    print("点时数据测试套件")
    print("="*60)

    # 创建测试套件
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()

    # 添加测试类
    suite.addTests(loader.loadTestsFromTestCase(TestTradingCalendar))
    suite.addTests(loader.loadTestsFromTestCase(TestPointInTimeAligner))
    suite.addTests(loader.loadTestsFromTestCase(TestDataValidator))
    suite.addTests(loader.loadTestsFromTestCase(TestIntegration))

    # 运行测试
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    # 打印摘要
    print("\n" + "="*60)
    print("测试摘要")
    print("="*60)
    print(f"总测试数: {result.testsRun}")
    print(f"成功: {result.testsRun - len(result.failures) - len(result.errors)}")
    print(f"失败: {len(result.failures)}")
    print(f"错误: {len(result.errors)}")
    print(f"通过率: {(result.testsRun - len(result.failures) - len(result.errors)) / result.testsRun * 100:.2f}%")
    print("="*60)

    return result.wasSuccessful()


if __name__ == '__main__':
    success = run_all_tests()
    sys.exit(0 if success else 1)
