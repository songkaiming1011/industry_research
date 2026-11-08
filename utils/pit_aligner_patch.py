"""
点时数据对齐器优化补丁 - v2.1

功能：为现有的PointInTimeAligner添加优化方法
- 自动过滤未来数据
- 增强的泄漏检测
- 数据质量报告

使用方法：
from utils.pit_aligner_patch import apply_enhancements
apply_enhancements()  # 应用增强功能
"""

import pandas as pd
from typing import Union, Optional, List, Dict
from datetime import datetime
import warnings


def apply_enhancements():
    """应用所有增强功能到PointInTimeAligner"""
    from utils.pit_data_aligner import PointInTimeAligner

    # 添加新方法
    PointInTimeAligner.filter_future_data = filter_future_data
    PointInTimeAligner.validate_v2 = validate_no_future_leakage_v2

    print("[优化] PointInTimeAligner已增强（v2.1）")


def filter_future_data(self, data: pd.DataFrame,
                      as_of_date: Union[str, datetime, pd.Timestamp],
                      data_date_col: str = 'effective_at') -> pd.DataFrame:
    """自动过滤未来数据"""
    as_of_date = pd.to_datetime(as_of_date)
    data_copy = data.copy()

    if data_date_col not in data_copy.columns:
        warnings.warn(f"列 '{data_date_col}' 不存在")
        return data_copy

    data_copy[data_date_col] = pd.to_datetime(data_copy[data_date_col])
    before = len(data_copy)
    data_copy = data_copy[data_copy[data_date_col] <= as_of_date].copy()
    after = len(data_copy)

    if before > after:
        print(f"[过滤] 移除{before-after}条未来数据 (保留{after}/{before})")

    return data_copy


def validate_no_future_leakage_v2(self, df: pd.DataFrame,
                                  calculation_date_col: str,
                                  data_date_col: str,
                                  tolerance_hours: int = 0) -> Dict:
    """增强的泄漏检测"""
    df_check = df.copy()
    df_check[calculation_date_col] = pd.to_datetime(df_check[calculation_date_col])
    df_check[data_date_col] = pd.to_datetime(df_check[data_date_col])

    time_diff = (df_check[data_date_col] - df_check[calculation_date_col]).dt.total_seconds() / 3600
    leakage_mask = time_diff > tolerance_hours
    n_leakage = leakage_mask.sum()

    result = {
        'passed': n_leakage == 0,
        'total': len(df),
        'leakage_count': int(n_leakage),
        'leakage_rate': n_leakage / len(df) if len(df) > 0 else 0
    }

    if n_leakage > 0:
        print(f"[WARNING] 检测到{n_leakage}条泄漏 ({result['leakage_rate']:.1%})")
    else:
        print(f"[OK] 无泄漏，验证通过 ({len(df)}条记录)")

    return result


if __name__ == "__main__":
    print("点时数据对齐器优化补丁 v2.1")
    print("使用: from utils.pit_aligner_patch import apply_enhancements")
