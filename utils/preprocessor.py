# utils/preprocessor.py
# 股票多因子选股策略 - 数据预处理器

import pandas as pd
import numpy as np
from scipy import stats


class DataPreprocessor:
    """
    数据预处理器

    功能：
    1. 去极值处理（MAD方法、3σ方法）
    2. 标准化处理（Z-score）
    3. 中性化处理（行业中性化、市值中性化）
    4. 缺失值处理

    使用示例：
    --------
    preprocessor = DataPreprocessor()

    # 去极值
    cleaned_data = preprocessor.remove_outliers(data, method='mad', n=3)

    # 标准化
    standardized_data = preprocessor.standardize(cleaned_data)

    # 中性化
    neutralized_data = preprocessor.neutralize(
        factor_data,
        industry_data=industry,
        market_cap=market_cap
    )
    """

    def __init__(self):
        """初始化预处理器"""
        print("[DataPreprocessor] 数据预处理器初始化完成")

    def remove_outliers(self, data, method='mad', n=3):
        """
        去除极值（Winsorize处理）

        Parameters:
        -----------
        data : pd.Series or pd.DataFrame
            原始数据
        method : str
            方法选择
            'mad': 中位数绝对偏差法（推荐，更稳健）
            '3sigma': 3倍标准差法
        n : float
            倍数（默认3倍）

        Returns:
        --------
        pd.Series or pd.DataFrame
            处理后的数据（极值被替换为上下界）

        原理：
        -----
        MAD方法：
        - 计算中位数 median
        - 计算绝对偏差 MAD = median(|x - median|)
        - 上界 = median + n × 1.4826 × MAD
        - 下界 = median - n × 1.4826 × MAD
        - 1.4826是正态分布下的修正系数

        3σ方法：
        - 上界 = mean + n × std
        - 下界 = mean - n × std
        """
        if data is None or len(data) == 0:
            return data

        if method == 'mad':
            # MAD方法（更稳健，不受极值影响）
            if isinstance(data, pd.DataFrame):
                result = data.copy()
                for col in data.columns:
                    median = data[col].median()
                    mad = (data[col] - median).abs().median()

                    # 1.4826是使MAD与标准差在正态分布下等价的系数
                    upper = median + n * 1.4826 * mad
                    lower = median - n * 1.4826 * mad

                    # Winsorize：将极值替换为上下界
                    result[col] = data[col].clip(lower, upper)
            else:
                median = data.median()
                mad = (data - median).abs().median()
                upper = median + n * 1.4826 * mad
                lower = median - n * 1.4826 * mad
                result = data.clip(lower, upper)

        elif method == '3sigma':
            # 3σ方法（传统方法）
            if isinstance(data, pd.DataFrame):
                result = data.copy()
                for col in data.columns:
                    mean = data[col].mean()
                    std = data[col].std()
                    upper = mean + n * std
                    lower = mean - n * std
                    result[col] = data[col].clip(lower, upper)
            else:
                mean = data.mean()
                std = data.std()
                upper = mean + n * std
                lower = mean - n * std
                result = data.clip(lower, upper)

        else:
            raise ValueError("method必须是'mad'或'3sigma'")

        return result

    def standardize(self, data, method='zscore'):
        """
        标准化处理

        Parameters:
        -----------
        data : pd.Series or pd.DataFrame
            原始数据
        method : str
            标准化方法
            'zscore': Z-score标准化（默认）
            'minmax': 最小-最大标准化
            'rank': 排名标准化

        Returns:
        --------
        pd.Series or pd.DataFrame
            标准化后的数据

        原理：
        -----
        Z-score: (x - mean) / std
        - 均值为0，标准差为1
        - 保留数据分布形态

        MinMax: (x - min) / (max - min)
        - 缩放到[0, 1]区间

        Rank: rank(x) / n
        - 转换为百分位排名
        - 消除非线性关系
        """
        if data is None or len(data) == 0:
            return data

        if method == 'zscore':
            # Z-score标准化
            if isinstance(data, pd.DataFrame):
                result = (data - data.mean()) / data.std()
            else:
                result = (data - data.mean()) / data.std()

        elif method == 'minmax':
            # 最小-最大标准化
            if isinstance(data, pd.DataFrame):
                result = (data - data.min()) / (data.max() - data.min())
            else:
                result = (data - data.min()) / (data.max() - data.min())

        elif method == 'rank':
            # 排名标准化
            if isinstance(data, pd.DataFrame):
                result = data.rank(pct=True)
            else:
                result = data.rank(pct=True)

        else:
            raise ValueError("method必须是'zscore'、'minmax'或'rank'")

        return result

    def neutralize(self, factor_data, industry_data=None, market_cap=None):
        """
        因子中性化处理

        去除因子中的行业效应和市值效应，使因子更纯粹

        Parameters:
        -----------
        factor_data : pd.Series
            因子值
        industry_data : pd.Series, optional
            行业分类数据
        market_cap : pd.Series, optional
            市值数据

        Returns:
        --------
        pd.Series
            中性化后的因子值

        原理：
        -----
        行业中性化：
        - 因子值 = 因子值 - 行业均值
        - 去除行业整体效应

        市值中性化：
        - 线性回归：factor = α + β × log(market_cap) + ε
        - 因子值 = 残差ε
        - 去除市值效应
        """
        if factor_data is None or len(factor_data) == 0:
            return factor_data

        result = factor_data.copy()

        # 行业中性化
        if industry_data is not None:
            # 按行业分组，减去行业均值
            result = result.groupby(industry_data).transform(
                lambda x: x - x.mean()
            )
            print(f"[DataPreprocessor] 已完成行业中性化")

        # 市值中性化
        if market_cap is not None:
            # 对市值取对数
            log_mv = np.log(market_cap)

            # 只使用有效数据进行回归
            valid_idx = factor_data.notna() & market_cap.notna()

            if valid_idx.sum() > 10:  # 至少需要10个样本
                # 线性回归：factor = α + β × log(market_cap) + ε
                slope, intercept, r_value, p_value, std_err = stats.linregress(
                    log_mv[valid_idx],
                    result.loc[valid_idx]
                )

                # 残差作为中性化后的因子值
                result = result - (slope * log_mv + intercept)

                print(f"[DataPreprocessor] 已完成市值中性化 (R2={r_value**2:.4f})")

        return result

    def handle_missing_values(self, data, method='fill_median', threshold=0.3):
        """
        缺失值处理

        Parameters:
        -----------
        data : pd.DataFrame
            原始数据
        method : str
            处理方法
            'fill_median': 用中位数填充（默认）
            'fill_mean': 用均值填充
            'drop': 删除含缺失值的行
            'industry_median': 用行业中位数填充
        threshold : float
            缺失值比例阈值（0-1）
            如果某列缺失值超过此比例，直接删除该列

        Returns:
        --------
        pd.DataFrame
            处理后的数据
        """
        if data is None or len(data) == 0:
            return data

        result = data.copy()

        # 删除缺失值过多的列
        missing_ratio = result.isnull().sum() / len(result)
        cols_to_drop = missing_ratio[missing_ratio > threshold].index.tolist()

        if cols_to_drop:
            result = result.drop(columns=cols_to_drop)
            print(f"[DataPreprocessor] 删除缺失值>{threshold*100:.0f}%的列: {cols_to_drop}")

        # 处理剩余缺失值
        if method == 'fill_median':
            result = result.fillna(result.median())

        elif method == 'fill_mean':
            result = result.fillna(result.mean())

        elif method == 'drop':
            result = result.dropna()

        elif method == 'industry_median':
            # 需要额外的行业信息
            print("[DataPreprocessor] industry_median方法需要提供行业数据")

        else:
            raise ValueError("method必须是'fill_median'、'fill_mean'、'drop'或'industry_median'")

        print(f"[DataPreprocessor] 缺失值处理完成，剩余数据: {len(result)} 行")

        return result

    def preprocess_factor(self, factor_data,
                         remove_outliers=True,
                         standardize=True,
                         neutralize_industry=False,
                         neutralize_market_cap=False,
                         industry_data=None,
                         market_cap=None):
        """
        因子预处理完整流程

        标准流程：去极值 → 标准化 → 中性化

        Parameters:
        -----------
        factor_data : pd.Series
            原始因子值
        remove_outliers : bool
            是否去极值
        standardize : bool
            是否标准化
        neutralize_industry : bool
            是否行业中性化
        neutralize_market_cap : bool
            是否市值中性化
        industry_data : pd.Series, optional
            行业数据
        market_cap : pd.Series, optional
            市值数据

        Returns:
        --------
        pd.Series
            预处理后的因子值
        """
        print(f"\n[DataPreprocessor] 开始因子预处理流程...")

        result = factor_data.copy()

        # Step 1: 去极值
        if remove_outliers:
            result = self.remove_outliers(result, method='mad', n=3)
            print(f"  [OK] 去极值完成")

        # Step 2: 标准化
        if standardize:
            result = self.standardize(result, method='zscore')
            print(f"  [OK] 标准化完成")

        # Step 3: 中性化
        if neutralize_industry or neutralize_market_cap:
            result = self.neutralize(
                result,
                industry_data=industry_data if neutralize_industry else None,
                market_cap=market_cap if neutralize_market_cap else None
            )
            print(f"  [OK] 中性化完成")

        print(f"[DataPreprocessor] 因子预处理完成\n")

        return result

    def clean_price_data(self, price_data):
        """
        清洗价格数据

        Parameters:
        -----------
        price_data : pd.DataFrame
            价格数据

        Returns:
        --------
        pd.DataFrame
            清洗后的价格数据
        """
        if price_data is None or len(price_data) == 0:
            return price_data

        result = price_data.copy()

        print(f"[DataPreprocessor] 开始清洗价格数据...")
        print(f"  原始数据: {len(result)} 条")

        # 1. 删除停牌日（成交量为0或NaN）
        if 'vol' in result.columns:
            result = result[result['vol'] > 0]
            print(f"  过滤停牌日后: {len(result)} 条")

        # 2. 删除涨跌停板（可选）
        if 'pct_chg' in result.columns:
            # A股涨跌停限制为±10%（ST股为±5%）
            result = result[result['pct_chg'].abs() < 9.9]
            print(f"  过滤涨跌停后: {len(result)} 条")

        # 3. 删除异常价格
        if 'close' in result.columns:
            result = result[result['close'] > 0]
            print(f"  过滤异常价格后: {len(result)} 条")

        print(f"[DataPreprocessor] 价格数据清洗完成\n")

        return result


if __name__ == '__main__':
    # 测试代码
    print("="*70)
    print("数据预处理器测试")
    print("="*70)

    # 创建测试数据
    np.random.seed(42)

    # 测试1：去极值
    print("\n测试1: 去极值处理")
    print("-"*70)

    # 生成包含极值的数据
    test_data = pd.Series(np.random.randn(1000))
    test_data.iloc[0] = 10  # 添加极值
    test_data.iloc[1] = -10

    preprocessor = DataPreprocessor()

    print(f"原始数据统计:")
    print(f"  均值: {test_data.mean():.4f}")
    print(f"  标准差: {test_data.std():.4f}")
    print(f"  最大值: {test_data.max():.4f}")
    print(f"  最小值: {test_data.min():.4f}")

    # MAD方法
    cleaned_mad = preprocessor.remove_outliers(test_data, method='mad', n=3)
    print(f"\nMAD方法处理后:")
    print(f"  均值: {cleaned_mad.mean():.4f}")
    print(f"  标准差: {cleaned_mad.std():.4f}")
    print(f"  最大值: {cleaned_mad.max():.4f}")
    print(f"  最小值: {cleaned_mad.min():.4f}")

    # 3σ方法
    cleaned_3sigma = preprocessor.remove_outliers(test_data, method='3sigma', n=3)
    print(f"\n3σ方法处理后:")
    print(f"  均值: {cleaned_3sigma.mean():.4f}")
    print(f"  标准差: {cleaned_3sigma.std():.4f}")
    print(f"  最大值: {cleaned_3sigma.max():.4f}")
    print(f"  最小值: {cleaned_3sigma.min():.4f}")

    # 测试2：标准化
    print("\n\n测试2: 标准化处理")
    print("-"*70)

    test_data2 = pd.Series([1, 2, 3, 4, 5, 6, 7, 8, 9, 10])

    # Z-score标准化
    standardized = preprocessor.standardize(test_data2, method='zscore')
    print(f"Z-score标准化:")
    print(f"  均值: {standardized.mean():.4f}")
    print(f"  标准差: {standardized.std():.4f}")
    print(f"  前5个值: {standardized.head().tolist()}")

    # MinMax标准化
    minmax = preprocessor.standardize(test_data2, method='minmax')
    print(f"\nMinMax标准化:")
    print(f"  最小值: {minmax.min():.4f}")
    print(f"  最大值: {minmax.max():.4f}")
    print(f"  前5个值: {minmax.head().tolist()}")

    # 测试3：中性化
    print("\n\n测试3: 中性化处理")
    print("-"*70)

    # 创建测试数据
    n = 100
    factor = pd.Series(np.random.randn(n))
    industry = pd.Series(['A'] * 30 + ['B'] * 40 + ['C'] * 30)
    market_cap = pd.Series(np.random.uniform(1e8, 1e11, n))

    print(f"原始因子统计:")
    print(f"  均值: {factor.mean():.4f}")
    print(f"  标准差: {factor.std():.4f}")

    # 行业中性化
    neutralized_ind = preprocessor.neutralize(factor, industry_data=industry)
    print(f"\n行业中性化后:")
    print(f"  均值: {neutralized_ind.mean():.4f}")
    print(f"  标准差: {neutralized_ind.std():.4f}")

    # 市值中性化
    neutralized_mv = preprocessor.neutralize(factor, market_cap=market_cap)
    print(f"\n市值中性化后:")
    print(f"  均值: {neutralized_mv.mean():.4f}")
    print(f"  标准差: {neutralized_mv.std():.4f}")

    # 测试4：完整流程
    print("\n\n测试4: 完整预处理流程")
    print("-"*70)

    processed = preprocessor.preprocess_factor(
        factor_data=factor,
        remove_outliers=True,
        standardize=True,
        neutralize_industry=True,
        neutralize_market_cap=True,
        industry_data=industry,
        market_cap=market_cap
    )

    print(f"最终处理后:")
    print(f"  均值: {processed.mean():.4f}")
    print(f"  标准差: {processed.std():.4f}")

    print("\n" + "="*70)
    print("数据预处理器测试完成！")
    print("="*70)
