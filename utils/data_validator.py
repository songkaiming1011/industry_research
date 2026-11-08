"""
数据验证器 (Data Validator)

功能：
1. 验证点时数据规则，检测未来数据泄漏
2. 验证数据完整性和一致性
3. 验证时间戳格式和顺序
4. 生成数据质量报告

作者：股票策略开发团队
日期：2024-10-20
版本：v2.0
"""

import pandas as pd
import numpy as np
from datetime import datetime
from typing import Dict, List, Optional, Tuple
import warnings
import json


class DataValidator:
    """
    数据验证器

    验证规则：
    1. 点时数据规则：effective_at >= published_at
    2. 未来数据泄漏检测
    3. 时间戳格式验证
    4. 数据完整性检查
    5. 字段格式验证
    """

    def __init__(self, verbose: bool = True):
        """
        初始化验证器

        Parameters:
        -----------
        verbose : bool
            是否打印详细信息
        """
        self.verbose = verbose
        self.validation_results = []

        if self.verbose:
            print("[DataValidator] 数据验证器初始化完成")

    def validate_all(self,
                    df: pd.DataFrame,
                    data_type: str,
                    critical_fields: Optional[List[str]] = None) -> Dict:
        """
        执行所有验证检查

        Parameters:
        -----------
        df : pd.DataFrame
            待验证数据
        data_type : str
            数据类型（market/fundamental/text/event等）
        critical_fields : List[str], optional
            关键字段列表

        Returns:
        --------
        Dict : 验证结果汇总
        """
        results = {
            'data_type': data_type,
            'total_rows': len(df),
            'validation_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'checks': {}
        }

        # 1. 数据完整性检查
        results['checks']['completeness'] = self.check_completeness(df, critical_fields)

        # 2. 时间字段验证
        if data_type in ['fundamental', 'text', 'event']:
            results['checks']['time_consistency'] = self.check_time_consistency(df)

        # 3. 未来数据泄漏检测
        if 'effective_at' in df.columns:
            results['checks']['future_leakage'] = self.check_future_leakage(df)

        # 4. 字段格式验证
        results['checks']['field_format'] = self.check_field_format(df, data_type)

        # 5. 重复记录检测
        results['checks']['duplicates'] = self.check_duplicates(df, data_type)

        # 6. 异常值检测
        if data_type == 'market':
            results['checks']['anomaly'] = self.check_market_anomalies(df)

        # 汇总结果
        results['overall_status'] = self._get_overall_status(results['checks'])
        results['passed'] = results['overall_status'] == 'PASS'

        # 保存结果
        self.validation_results.append(results)

        # 打印摘要
        if self.verbose:
            self._print_summary(results)

        return results

    def check_completeness(self,
                          df: pd.DataFrame,
                          critical_fields: Optional[List[str]] = None) -> Dict:
        """
        检查数据完整性

        Parameters:
        -----------
        df : pd.DataFrame
            待检查数据
        critical_fields : List[str], optional
            关键字段列表（这些字段不能有缺失）

        Returns:
        --------
        Dict : 完整性检查结果
        """
        result = {
            'status': 'PASS',
            'missing_summary': {},
            'critical_missing': {},
            'issues': []
        }

        # 计算每列的缺失率
        missing_rates = df.isnull().mean()
        result['missing_summary'] = missing_rates.to_dict()

        # 检查关键字段
        if critical_fields:
            for field in critical_fields:
                if field not in df.columns:
                    result['status'] = 'FAIL'
                    result['issues'].append(f"缺少关键字段: {field}")
                    continue

                missing_count = df[field].isnull().sum()
                if missing_count > 0:
                    result['status'] = 'FAIL'
                    result['critical_missing'][field] = {
                        'count': int(missing_count),
                        'rate': float(missing_count / len(df))
                    }
                    result['issues'].append(
                        f"关键字段 {field} 有 {missing_count} 个缺失值 "
                        f"({missing_count/len(df)*100:.2f}%)"
                    )

        # 检查整体缺失率
        overall_missing_rate = df.isnull().mean().mean()
        result['overall_missing_rate'] = float(overall_missing_rate)

        if overall_missing_rate > 0.1:  # 10%阈值
            # A global warning must never downgrade a critical-field failure.
            if result['status'] != 'FAIL':
                result['status'] = 'WARNING'
            result['issues'].append(
                f"整体缺失率过高: {overall_missing_rate*100:.2f}%"
            )

        return result

    def check_time_consistency(self, df: pd.DataFrame) -> Dict:
        """
        检查时间一致性

        验证规则：
        1. effective_at >= published_at
        2. published_at 不能是未来日期
        3. 时间字段格式正确

        Parameters:
        -----------
        df : pd.DataFrame
            待检查数据

        Returns:
        --------
        Dict : 时间一致性检查结果
        """
        result = {
            'status': 'PASS',
            'inconsistent_count': 0,
            'issues': []
        }

        # 检查是否包含必要的时间字段
        required_fields = ['published_at', 'effective_at']
        missing_fields = [f for f in required_fields if f not in df.columns]

        if missing_fields:
            result['status'] = 'SKIP'
            result['issues'].append(f"缺少时间字段: {', '.join(missing_fields)}")
            return result

        # 转换为datetime类型
        try:
            published_at = pd.to_datetime(df['published_at'])
            effective_at = pd.to_datetime(df['effective_at'])
        except Exception as e:
            result['status'] = 'FAIL'
            result['issues'].append(f"时间字段格式错误: {str(e)}")
            return result

        # 检查 effective_at >= published_at
        inconsistent_mask = effective_at < published_at
        inconsistent_count = inconsistent_mask.sum()

        if inconsistent_count > 0:
            result['status'] = 'FAIL'
            result['inconsistent_count'] = int(inconsistent_count)
            result['inconsistent_rate'] = float(inconsistent_count / len(df))
            result['issues'].append(
                f"发现 {inconsistent_count} 条记录的 effective_at < published_at "
                f"({inconsistent_count/len(df)*100:.2f}%)"
            )

            # 提供样例
            if inconsistent_count <= 5:
                sample_indices = df[inconsistent_mask].index.tolist()
                result['sample_indices'] = sample_indices

        # 检查published_at不是未来日期
        now = pd.Timestamp.now()
        future_mask = published_at > now
        future_count = future_mask.sum()

        if future_count > 0:
            result['status'] = 'FAIL'
            result['future_published_count'] = int(future_count)
            result['issues'].append(
                f"发现 {future_count} 条记录的 published_at 是未来日期"
            )

        return result

    def check_future_leakage(self,
                           df: pd.DataFrame,
                           calculation_date_col: Optional[str] = None) -> Dict:
        """
        检测未来数据泄漏

        验证逻辑：
        - 如果有calculation_date列，检查 calculation_date >= effective_at
        - 如果没有，只检查effective_at的合理性

        Parameters:
        -----------
        df : pd.DataFrame
            待检查数据
        calculation_date_col : str, optional
            计算日期列名

        Returns:
        --------
        Dict : 未来数据泄漏检测结果
        """
        result = {
            'status': 'PASS',
            'leakage_count': 0,
            'issues': []
        }

        if 'effective_at' not in df.columns:
            result['status'] = 'SKIP'
            result['issues'].append("缺少 effective_at 字段")
            return result

        # 如果指定了计算日期列，检查泄漏
        if calculation_date_col and calculation_date_col in df.columns:
            try:
                calc_date = pd.to_datetime(df[calculation_date_col])
                eff_date = pd.to_datetime(df['effective_at'])

                # 检查 calc_date < eff_date（使用未来数据）
                leakage_mask = calc_date < eff_date
                leakage_count = leakage_mask.sum()

                if leakage_count > 0:
                    result['status'] = 'FAIL'
                    result['leakage_count'] = int(leakage_count)
                    result['leakage_rate'] = float(leakage_count / len(df))
                    result['issues'].append(
                        f"检测到 {leakage_count} 条未来数据泄漏 "
                        f"({leakage_count/len(df)*100:.2f}%)"
                    )

                    # 提供样例
                    if leakage_count <= 5:
                        sample_indices = df[leakage_mask].index.tolist()
                        result['sample_indices'] = sample_indices

            except Exception as e:
                result['status'] = 'FAIL'
                result['issues'].append(f"泄漏检测失败: {str(e)}")
        else:
            result['status'] = 'SKIP'
            result['issues'].append("未提供计算日期列，跳过泄漏检测")

        return result

    def check_field_format(self, df: pd.DataFrame, data_type: str) -> Dict:
        """
        检查字段格式

        验证规则：
        1. security_id 格式：6位数字 + "." + SH/SZ
        2. 日期字段为datetime类型
        3. 数值字段无非数值

        Parameters:
        -----------
        df : pd.DataFrame
            待检查数据
        data_type : str
            数据类型

        Returns:
        --------
        Dict : 字段格式检查结果
        """
        result = {
            'status': 'PASS',
            'issues': []
        }

        # 检查 security_id 格式
        if 'security_id' in df.columns:
            invalid_pattern = ~df['security_id'].str.match(r'^\d{6}\.(SH|SZ)$', na=False)
            invalid_count = invalid_pattern.sum()

            if invalid_count > 0:
                result['status'] = 'FAIL'
                result['invalid_security_id_count'] = int(invalid_count)
                result['issues'].append(
                    f"发现 {invalid_count} 个格式错误的 security_id"
                )

                # 提供样例
                if invalid_count <= 5:
                    samples = df[invalid_pattern]['security_id'].head().tolist()
                    result['sample_invalid_ids'] = samples

        # 检查日期字段
        date_fields = [col for col in df.columns if 'date' in col.lower() or col in ['published_at', 'effective_at']]
        for field in date_fields:
            try:
                pd.to_datetime(df[field])
            except Exception as e:
                result['status'] = 'FAIL'
                result['issues'].append(f"日期字段 {field} 格式错误: {str(e)}")

        # 检查数值字段（根据data_type）
        if data_type == 'market':
            numeric_fields = ['open', 'high', 'low', 'close', 'vol', 'amount']
        elif data_type == 'fundamental':
            numeric_fields = ['total_revenue', 'total_profit', 'net_profit', 'eps', 'roe', 'roa']
        else:
            numeric_fields = []

        for field in numeric_fields:
            if field in df.columns:
                non_numeric = pd.to_numeric(df[field], errors='coerce').isnull().sum() - df[field].isnull().sum()
                if non_numeric > 0:
                    result['status'] = 'FAIL'
                    result['issues'].append(
                        f"数值字段 {field} 包含 {non_numeric} 个非数值"
                    )

        return result

    def check_duplicates(self, df: pd.DataFrame, data_type: str) -> Dict:
        """
        检查重复记录

        Parameters:
        -----------
        df : pd.DataFrame
            待检查数据
        data_type : str
            数据类型

        Returns:
        --------
        Dict : 重复检查结果
        """
        result = {
            'status': 'PASS',
            'duplicate_count': 0,
            'issues': []
        }

        # 根据数据类型确定唯一性字段
        if data_type == 'market':
            unique_fields = ['security_id', 'trade_date']
        elif data_type == 'fundamental':
            unique_fields = ['security_id', 'end_date']
        elif data_type == 'text':
            unique_fields = ['document_id']
        elif data_type == 'event':
            unique_fields = ['event_id']
        else:
            unique_fields = None

        if unique_fields:
            # 检查字段是否存在
            missing = [f for f in unique_fields if f not in df.columns]
            if missing:
                result['status'] = 'SKIP'
                result['issues'].append(f"缺少唯一性字段: {', '.join(missing)}")
                return result

            # 检查重复
            duplicates = df.duplicated(subset=unique_fields, keep='first')
            duplicate_count = duplicates.sum()

            if duplicate_count > 0:
                result['status'] = 'WARNING'
                result['duplicate_count'] = int(duplicate_count)
                result['duplicate_rate'] = float(duplicate_count / len(df))
                result['issues'].append(
                    f"发现 {duplicate_count} 条重复记录 "
                    f"({duplicate_count/len(df)*100:.2f}%)"
                )
        else:
            result['status'] = 'SKIP'
            result['issues'].append(f"数据类型 {data_type} 无法确定唯一性字段")

        return result

    def check_market_anomalies(self, df: pd.DataFrame) -> Dict:
        """
        检查市场数据异常值

        验证规则：
        1. 价格为正
        2. high >= low
        3. high >= open, close
        4. low <= open, close
        5. 涨跌幅在合理范围（-20% ~ +20%，除涨跌停）

        Parameters:
        -----------
        df : pd.DataFrame
            市场数据

        Returns:
        --------
        Dict : 异常检测结果
        """
        result = {
            'status': 'PASS',
            'anomaly_count': 0,
            'issues': []
        }

        required_fields = ['open', 'high', 'low', 'close']
        missing = [f for f in required_fields if f not in df.columns]
        if missing:
            result['status'] = 'SKIP'
            result['issues'].append(f"缺少必要字段: {', '.join(missing)}")
            return result

        anomalies = []

        # 1. 价格为正
        negative_mask = (df[required_fields] <= 0).any(axis=1)
        if negative_mask.sum() > 0:
            anomalies.append(f"价格为负或零: {negative_mask.sum()}条")

        # 2. high >= low
        invalid_high_low = df['high'] < df['low']
        if invalid_high_low.sum() > 0:
            anomalies.append(f"最高价 < 最低价: {invalid_high_low.sum()}条")

        # 3. high >= open, close
        invalid_high = (df['high'] < df['open']) | (df['high'] < df['close'])
        if invalid_high.sum() > 0:
            anomalies.append(f"最高价异常: {invalid_high.sum()}条")

        # 4. low <= open, close
        invalid_low = (df['low'] > df['open']) | (df['low'] > df['close'])
        if invalid_low.sum() > 0:
            anomalies.append(f"最低价异常: {invalid_low.sum()}条")

        # 5. 涨跌幅检查
        if 'pct_chg' in df.columns:
            extreme_chg = (df['pct_chg'].abs() > 20) & (df['pct_chg'].abs() < 21)  # 排除涨跌停
            if extreme_chg.sum() > 0:
                anomalies.append(f"异常涨跌幅: {extreme_chg.sum()}条")

        # 汇总
        if anomalies:
            result['status'] = 'WARNING'
            result['anomaly_count'] = len(anomalies)
            result['issues'] = anomalies

        return result

    def _get_overall_status(self, checks: Dict) -> str:
        """
        获取整体验证状态

        Parameters:
        -----------
        checks : Dict
            所有检查结果

        Returns:
        --------
        str : 整体状态（PASS/WARNING/FAIL）
        """
        statuses = [check['status'] for check in checks.values()]

        if 'FAIL' in statuses:
            return 'FAIL'
        elif 'WARNING' in statuses:
            return 'WARNING'
        else:
            return 'PASS'

    def _print_summary(self, results: Dict):
        """
        打印验证结果摘要

        Parameters:
        -----------
        results : Dict
            验证结果
        """
        print("\n" + "="*60)
        print(f"数据验证报告 - {results['data_type']}")
        print("="*60)
        print(f"总记录数: {results['total_rows']}")
        print(f"验证时间: {results['validation_time']}")
        print(f"整体状态: {results['overall_status']}")
        print("-"*60)

        for check_name, check_result in results['checks'].items():
            status_symbol = {
                'PASS': '✓',
                'WARNING': '⚠',
                'FAIL': '✗',
                'SKIP': '-'
            }.get(check_result['status'], '?')

            print(f"\n[{status_symbol}] {check_name.upper()}: {check_result['status']}")

            if check_result['issues']:
                for issue in check_result['issues']:
                    print(f"    • {issue}")

        print("\n" + "="*60)

    def save_results(self, file_path: str):
        """
        保存验证结果到文件

        Parameters:
        -----------
        file_path : str
            保存路径
        """
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(self.validation_results, f, ensure_ascii=False, indent=2)

        print(f"[DataValidator] 验证结果已保存至: {file_path}")

    def get_summary_report(self) -> pd.DataFrame:
        """
        获取验证结果汇总报告

        Returns:
        --------
        pd.DataFrame : 汇总报告
        """
        if not self.validation_results:
            return pd.DataFrame()

        summary = []
        for result in self.validation_results:
            summary.append({
                'data_type': result['data_type'],
                'total_rows': result['total_rows'],
                'overall_status': result['overall_status'],
                'passed': result['passed'],
                'validation_time': result['validation_time']
            })

        return pd.DataFrame(summary)


# ============================================
# 使用示例
# ============================================

def example_usage():
    """
    使用示例
    """
    print("="*60)
    print("数据验证器使用示例")
    print("="*60)

    # 1. 初始化验证器
    validator = DataValidator(verbose=True)

    # 2. 模拟市场数据
    print("\n[示例1] 验证市场数据")
    market_data = pd.DataFrame({
        'security_id': ['600519.SH', '000858.SZ', '600519.SH'],
        'trade_date': ['2024-03-15', '2024-03-15', '2024-03-16'],
        'open': [100.0, 50.0, 101.0],
        'high': [105.0, 52.0, 103.0],
        'low': [99.0, 49.0, 100.0],
        'close': [103.0, 51.0, 102.0],
        'vol': [1000000, 500000, 1100000],
        'pct_chg': [3.0, 2.0, 1.0]
    })

    result1 = validator.validate_all(
        market_data,
        data_type='market',
        critical_fields=['security_id', 'trade_date', 'close']
    )

    # 3. 模拟财务数据（带时间一致性问题）
    print("\n[示例2] 验证财务数据（含时间一致性问题）")
    fundamental_data = pd.DataFrame({
        'security_id': ['600519.SH', '000858.SZ'],
        'end_date': ['2023-12-31', '2023-12-31'],
        'published_at': ['2024-03-15 16:00:00', '2024-03-20 16:00:00'],
        'effective_at': ['2024-03-14 09:30:00', '2024-03-21 09:30:00'],  # 第一条有问题
        'net_profit': [100.5, 50.2]
    })

    result2 = validator.validate_all(
        fundamental_data,
        data_type='fundamental',
        critical_fields=['security_id', 'published_at', 'effective_at']
    )

    # 4. 获取汇总报告
    print("\n[示例3] 验证结果汇总")
    summary = validator.get_summary_report()
    print(summary)

    print("\n"+"="*60)
    print("示例运行完成！")
    print("="*60)


if __name__ == "__main__":
    # 运行示例
    example_usage()
