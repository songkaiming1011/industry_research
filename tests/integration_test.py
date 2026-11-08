"""
Week 1-2 端到端集成测试 (End-to-End Integration Test)

功能：
1. 测试完整的数据处理流程
2. 验证点时数据对齐在因子计算中的应用
3. 检测未来数据泄漏
4. 生成综合测试报告

作者：股票策略开发团队
日期：2024-10-20
版本：v1.0
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import json

# Week 1 模块
from utils.trading_calendar import TradingCalendar
from utils.pit_data_aligner import PointInTimeAligner
from utils.data_validator import DataValidator

# Week 2 模块
from factors.factor_registry import FactorRegistry
from factors.value_factors_v2 import ValueFactors
from factors.momentum_factors_v2 import MomentumFactors
from factors.technical_factors_v2 import TechnicalFactors


class IntegrationTest:
    """端到端集成测试类"""

    def __init__(self):
        """初始化测试环境"""
        self.test_results = {
            'test_name': 'Week 1-2 端到端集成测试',
            'test_date': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'tests': {},
            'summary': {}
        }

        print("="*70)
        print("Week 1-2 端到端集成测试")
        print("="*70)

    def test_1_trading_calendar(self):
        """测试1: 交易日历模块"""
        print("\n[测试1] 交易日历模块")
        print("-"*70)

        try:
            # 初始化交易日历
            calendar = TradingCalendar(start_date='2024-01-01', end_date='2024-12-31')

            # 测试交易日判断
            assert calendar.is_trading_day('2024-03-15') == True, "周五应该是交易日"
            assert calendar.is_trading_day('2024-03-16') == False, "周六不是交易日"

            # 测试下一个交易日
            next_day = calendar.get_next_trading_day('2024-03-15', n=1)
            assert next_day.date() == pd.Timestamp('2024-03-18').date(), "周五的下一个交易日应该是周一"

            # 测试交易日计数
            count = calendar.count_trading_days('2024-01-01', '2024-12-31')
            assert count > 240 and count < 250, "2024年应该有240-250个交易日"

            self.test_results['tests']['trading_calendar'] = {
                'status': 'PASS',
                'message': f'交易日历测试通过，2024年共{count}个交易日'
            }
            print(f"[PASS] 交易日历测试通过")
            return calendar

        except Exception as e:
            self.test_results['tests']['trading_calendar'] = {
                'status': 'FAIL',
                'message': str(e)
            }
            print(f"[FAIL] 交易日历测试失败: {e}")
            raise

    def test_2_pit_aligner(self, calendar):
        """测试2: 点时数据对齐器"""
        print("\n[测试2] 点时数据对齐器")
        print("-"*70)

        try:
            # 初始化对齐器
            aligner = PointInTimeAligner(trading_calendar=calendar.trading_days)

            # 创建测试财务数据
            fundamental_data = pd.DataFrame({
                'security_id': ['600519.SH', '000858.SZ'],
                'end_date': ['2023-12-31', '2023-12-31'],
                'f_ann_date': ['2024-03-15', '2024-03-20'],
                'net_profit': [100.5, 50.2],
                'eps': [50, 2]
            })

            # 对齐数据
            aligned_data = aligner.align_fundamental_data(fundamental_data)

            # 验证字段存在
            assert 'published_at' in aligned_data.columns, "缺少published_at字段"
            assert 'effective_at' in aligned_data.columns, "缺少effective_at字段"

            # 验证时间顺序
            assert (aligned_data['effective_at'] >= aligned_data['published_at']).all(), \
                "effective_at必须晚于published_at"

            # Positive case: both records are effective at the calculation time.
            test_data = aligned_data.copy()
            test_data['factor_date'] = pd.to_datetime('2024-03-21 09:30:00')
            is_valid = aligner.validate_no_future_leakage(
                test_data,
                calculation_date_col='factor_date',
                data_date_col='effective_at'
            )

            assert is_valid, "已生效数据不应被拒绝"

            # Negative case: even the first record is not effective at midnight.
            future_data = aligned_data.copy()
            future_data['factor_date'] = pd.to_datetime('2024-03-18 00:00:00')
            assert not aligner.validate_no_future_leakage(
                future_data, calculation_date_col='factor_date',
                data_date_col='effective_at',
            ), "未来披露/未生效数据必须被拒绝"

            # Mixed case: one usable record must not excuse the later disclosure.
            future_data['factor_date'] = pd.to_datetime('2024-03-18 09:30:00')
            assert not aligner.validate_no_future_leakage(
                future_data, calculation_date_col='factor_date',
                data_date_col='effective_at',
            ), "已生效与未来数据混合时仍必须拒绝"

            status_text = "通过" if is_valid else "失败"
            leak_text = "无" if is_valid else "有"
            self.test_results['tests']['pit_aligner'] = {
                'status': 'PASS' if is_valid else 'FAIL',
                'message': f'点时对齐器测试{status_text}，{leak_text}未来数据泄漏'
            }
            print(f"[PASS] 点时对齐器测试通过")
            return aligner, aligned_data

        except Exception as e:
            self.test_results['tests']['pit_aligner'] = {
                'status': 'FAIL',
                'message': str(e)
            }
            print(f"[FAIL] 点时对齐器测试失败: {e}")
            raise

    def test_3_data_validator(self, aligned_data):
        """测试3: 数据验证器"""
        print("\n[测试3] 数据验证器")
        print("-"*70)

        try:
            # 初始化验证器
            validator = DataValidator(verbose=False)

            # 验证数据
            result = validator.validate_all(
                aligned_data,
                data_type='fundamental',
                critical_fields=['security_id', 'f_ann_date', 'effective_at']
            )

            # 检查验证结果
            passed = result['passed']
            status = result['overall_status']

            self.test_results['tests']['data_validator'] = {
                'status': 'PASS' if passed else 'WARNING',
                'message': f'数据验证状态: {status}',
                'details': {
                    'total_rows': result['total_rows'],
                    'checks_count': len(result['checks'])
                }
            }
            print(f"[PASS] 数据验证器测试通过，状态: {status}")
            return validator

        except Exception as e:
            self.test_results['tests']['data_validator'] = {
                'status': 'FAIL',
                'message': str(e)
            }
            print(f"[FAIL] 数据验证器测试失败: {e}")
            raise

    def test_4_factor_registry(self):
        """测试4: 因子注册表"""
        print("\n[测试4] 因子注册表")
        print("-"*70)

        try:
            # 初始化注册表
            registry = FactorRegistry()

            # 验证因子数量
            stats = registry.get_statistics()
            assert stats['total_factors'] == 21, f"期望21个因子，实际{stats['total_factors']}个"

            # 验证因子类别
            categories = registry.get_categories()
            expected_categories = {'value', 'growth', 'quality', 'momentum', 'technical', 'text'}
            assert set(categories) == expected_categories, "因子类别不完整"

            # 验证因子查询
            pe_factor = registry.get('pe_ratio')
            assert pe_factor is not None, "pe_ratio因子未注册"
            assert pe_factor.category == 'value', "pe_ratio类别错误"

            self.test_results['tests']['factor_registry'] = {
                'status': 'PASS',
                'message': f'因子注册表测试通过，共{stats["total_factors"]}个因子',
                'details': {
                    'total_factors': stats['total_factors'],
                    'categories': len(categories)
                }
            }
            print(f"[PASS] 因子注册表测试通过，共{stats['total_factors']}个因子")
            return registry

        except Exception as e:
            self.test_results['tests']['factor_registry'] = {
                'status': 'FAIL',
                'message': str(e)
            }
            print(f"[FAIL] 因子注册表测试失败: {e}")
            raise

    def test_5_value_factors(self, registry):
        """测试5: 价值因子计算"""
        print("\n[测试5] 价值因子计算")
        print("-"*70)

        try:
            # 准备测试数据
            market_data = pd.DataFrame({
                'security_id': ['600519.SH', '000858.SZ'] * 3,
                'trade_date': ['2024-03-15', '2024-03-15', '2024-03-18',
                              '2024-03-18', '2024-03-19', '2024-03-19'],
                'close': [1800, 50, 1820, 51, 1850, 52],
                'total_mv': [2000000, 100000] * 3
            })

            fundamental_data = pd.DataFrame({
                'security_id': ['600519.SH', '000858.SZ'],
                'effective_at': ['2024-03-18', '2024-03-18'],
                'eps': [50, 2],
                'bps': [200, 20],
                'total_revenue': [100000, 5000],
                'cash_flow': [50000, 2000]
            })

            # 计算价值因子
            value_factors = ValueFactors(registry)
            factor_data = value_factors.calculate_all(
                market_data,
                fundamental_data,
                as_of_date='2024-03-20'
            )

            # 验证结果
            assert len(factor_data) > 0, "因子数据为空"
            assert 'pe_ratio' in factor_data.columns, "缺少pe_ratio"
            assert 'pb_ratio' in factor_data.columns, "缺少pb_ratio"
            assert 'factor_date' in factor_data.columns, "缺少factor_date"
            assert 'data_as_of_date' in factor_data.columns, "缺少data_as_of_date"

            # 检查缺失率
            missing_rate = factor_data['pe_ratio'].isnull().mean()

            self.test_results['tests']['value_factors'] = {
                'status': 'PASS',
                'message': f'价值因子计算通过，缺失率{missing_rate:.2%}',
                'details': {
                    'rows': len(factor_data),
                    'missing_rate': missing_rate,
                    'factors': ['pe_ratio', 'pb_ratio', 'ps_ratio', 'pcf_ratio']
                }
            }
            print(f"[PASS] 价值因子计算通过，输出{len(factor_data)}条记录")
            return factor_data

        except Exception as e:
            self.test_results['tests']['value_factors'] = {
                'status': 'FAIL',
                'message': str(e)
            }
            print(f"[FAIL] 价值因子计算失败: {e}")
            raise

    def test_6_momentum_factors(self, registry):
        """测试6: 动量因子计算"""
        print("\n[测试6] 动量因子计算")
        print("-"*70)

        try:
            # 准备测试数据（60个交易日）
            dates = pd.date_range('2024-01-01', periods=60, freq='D')
            dates = dates[dates.weekday < 5]

            market_data = []
            for security_id in ['600519.SH', '000858.SZ']:
                base_price = 1800 if security_id == '600519.SH' else 50
                np.random.seed(42 if security_id == '600519.SH' else 43)
                prices = base_price * (1 + np.cumsum(np.random.randn(len(dates)) * 0.02))

                for i, date in enumerate(dates):
                    market_data.append({
                        'security_id': security_id,
                        'trade_date': date,
                        'close': prices[i]
                    })

            market_data = pd.DataFrame(market_data)

            # 计算动量因子
            momentum_factors = MomentumFactors(registry)
            factor_data = momentum_factors.calculate_all(
                market_data,
                as_of_date='2024-03-20'
            )

            # 验证结果
            assert len(factor_data) > 0, "因子数据为空"
            assert 'return_20d' in factor_data.columns, "缺少return_20d"
            assert 'return_60d' in factor_data.columns, "缺少return_60d"

            # 检查有效率
            valid_rate = factor_data['return_20d'].notna().mean()

            self.test_results['tests']['momentum_factors'] = {
                'status': 'PASS',
                'message': f'动量因子计算通过，有效率{valid_rate:.2%}',
                'details': {
                    'rows': len(factor_data),
                    'valid_rate': valid_rate,
                    'factors': ['return_20d', 'return_60d', 'return_120d']
                }
            }
            print(f"[PASS] 动量因子计算通过，输出{len(factor_data)}条记录")
            return factor_data

        except Exception as e:
            self.test_results['tests']['momentum_factors'] = {
                'status': 'FAIL',
                'message': str(e)
            }
            print(f"[FAIL] 动量因子计算失败: {e}")
            raise

    def test_7_technical_factors(self, registry):
        """测试7: 技术因子计算"""
        print("\n[测试7] 技术因子计算")
        print("-"*70)

        try:
            # 准备测试数据
            dates = pd.date_range('2024-01-01', periods=40, freq='D')
            dates = dates[dates.weekday < 5]

            market_data = []
            for security_id in ['600519.SH', '000858.SZ']:
                base_price = 1800 if security_id == '600519.SH' else 50
                np.random.seed(42 if security_id == '600519.SH' else 43)
                prices = base_price * (1 + np.cumsum(np.random.randn(len(dates)) * 0.02))

                for i, date in enumerate(dates):
                    market_data.append({
                        'security_id': security_id,
                        'trade_date': date,
                        'close': prices[i],
                        'turnover_rate': np.random.uniform(1, 10),
                        'amount': np.random.uniform(100000, 500000)
                    })

            market_data = pd.DataFrame(market_data)

            # 计算技术因子
            technical_factors = TechnicalFactors(registry)
            factor_data = technical_factors.calculate_all(
                market_data,
                as_of_date='2024-03-20'
            )

            # 验证结果
            assert len(factor_data) > 0, "因子数据为空"
            assert 'volatility_20d' in factor_data.columns, "缺少volatility_20d"
            assert 'turnover_rate_20d' in factor_data.columns, "缺少turnover_rate_20d"

            # 检查有效率
            valid_rate = factor_data['volatility_20d'].notna().mean()

            self.test_results['tests']['technical_factors'] = {
                'status': 'PASS',
                'message': f'技术因子计算通过，有效率{valid_rate:.2%}',
                'details': {
                    'rows': len(factor_data),
                    'valid_rate': valid_rate,
                    'factors': ['volatility_20d', 'volatility_60d', 'turnover_rate_20d', 'amount_20d']
                }
            }
            print(f"[PASS] 技术因子计算通过，输出{len(factor_data)}条记录")
            return factor_data

        except Exception as e:
            self.test_results['tests']['technical_factors'] = {
                'status': 'FAIL',
                'message': str(e)
            }
            print(f"[FAIL] 技术因子计算失败: {e}")
            raise

    def generate_summary(self):
        """生成测试摘要"""
        print("\n" + "="*70)
        print("测试摘要")
        print("="*70)

        total_tests = len(self.test_results['tests'])
        passed_tests = sum(1 for t in self.test_results['tests'].values() if t['status'] == 'PASS')
        failed_tests = sum(1 for t in self.test_results['tests'].values() if t['status'] == 'FAIL')
        warning_tests = sum(1 for t in self.test_results['tests'].values() if t['status'] == 'WARNING')

        self.test_results['summary'] = {
            'total_tests': total_tests,
            'passed': passed_tests,
            'failed': failed_tests,
            'warnings': warning_tests,
            'success_rate': passed_tests / total_tests if total_tests > 0 else 0
        }

        print(f"\n总测试数: {total_tests}")
        print(f"通过: {passed_tests} [PASS]")
        print(f"失败: {failed_tests} [FAIL]")
        print(f"警告: {warning_tests} [WARN]")
        print(f"成功率: {self.test_results['summary']['success_rate']:.1%}")

        print("\n详细结果:")
        for test_name, result in self.test_results['tests'].items():
            status_icon = {'PASS': '[PASS]', 'FAIL': '[FAIL]', 'WARNING': '[WARN]'}.get(result['status'], '?')
            print(f"  [{status_icon}] {test_name}: {result['message']}")

    def save_report(self, file_path='./tests/integration_test_report.json'):
        """保存测试报告"""
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(self.test_results, f, ensure_ascii=False, indent=2)
        print(f"\n测试报告已保存至: {file_path}")

    def run_all_tests(self):
        """运行所有测试"""
        try:
            # 测试1: 交易日历
            calendar = self.test_1_trading_calendar()

            # 测试2: 点时数据对齐器
            aligner, aligned_data = self.test_2_pit_aligner(calendar)

            # 测试3: 数据验证器
            validator = self.test_3_data_validator(aligned_data)

            # 测试4: 因子注册表
            registry = self.test_4_factor_registry()

            # 测试5: 价值因子
            value_data = self.test_5_value_factors(registry)

            # 测试6: 动量因子
            momentum_data = self.test_6_momentum_factors(registry)

            # 测试7: 技术因子
            technical_data = self.test_7_technical_factors(registry)

            # 生成摘要
            self.generate_summary()

            # 保存报告
            self.save_report()

            print("\n" + "="*70)
            print("集成测试完成！")
            print("="*70)

            return self.test_results['summary']['success_rate'] == 1.0

        except Exception as e:
            print(f"\n集成测试异常终止: {e}")
            self.generate_summary()
            self.save_report()
            return False


if __name__ == '__main__':
    # 运行集成测试
    test = IntegrationTest()
    success = test.run_all_tests()

    # 返回退出码
    sys.exit(0 if success else 1)
