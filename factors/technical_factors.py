# factors/technical_factors.py
# 股票多因子选股策略 - 技术因子

import pandas as pd
import numpy as np


class TechnicalFactors:
    """
    技术因子类

    技术因子基于价格和成交量的技术指标

    包含因子：
    1. volatility: 波动率
    2. turnover_rate: 换手率
    3. volume_ratio: 量比
    4. amplitude: 振幅

    理论基础：
    - 技术分析理论
    - 市场微观结构
    - 流动性溢价
    """

    @staticmethod
    def calculate_volatility(returns, window=20):
        """
        计算波动率（历史波动率）

        波动率 = 收益率标准差 × √252（年化）

        Parameters:
        -----------
        returns : pd.Series
            日收益率序列
        window : int
            计算窗口（默认20天）

        Returns:
        --------
        pd.Series
            年化波动率

        理论：
        - 衡量价格波动程度
        - 高波动意味着高风险
        - 低波动率异常（Low Volatility Anomaly）
        """
        # 滚动标准差
        rolling_std = returns.rolling(window=window).std()

        # 年化
        volatility = rolling_std * np.sqrt(252)

        return volatility

    @staticmethod
    def calculate_turnover_rate(volume, shares_outstanding):
        """
        计算换手率

        换手率 = 成交量 / 流通股本 × 100%

        Parameters:
        -----------
        volume : pd.Series
            成交量
        shares_outstanding : pd.Series or float
            流通股本

        Returns:
        --------
        pd.Series
            换手率（百分比）

        理论：
        - 衡量股票流动性
        - 高换手率可能意味着投机活跃
        - 异常高换手率可能是主力出货信号
        """
        turnover = (volume / shares_outstanding) * 100

        # 过滤异常值
        turnover = turnover[(turnover >= 0) & (turnover <= 100)]

        return turnover

    @staticmethod
    def calculate_volume_ratio(volume, window=5):
        """
        计算量比

        量比 = 当前成交量 / 过去N日平均成交量

        Parameters:
        -----------
        volume : pd.Series
            成交量序列
        window : int
            平均窗口（默认5天）

        Returns:
        --------
        pd.Series
            量比

        理论：
        - 衡量成交量变化
        - 量比>1表示放量，<1表示缩量
        - 价涨量增是强势信号
        """
        avg_volume = volume.rolling(window=window).mean()
        volume_ratio = volume / avg_volume

        # 过滤异常值
        volume_ratio = volume_ratio[(volume_ratio > 0) & (volume_ratio < 10)]

        return volume_ratio

    @staticmethod
    def calculate_amplitude(high, low, pre_close):
        """
        计算振幅

        振幅 = (最高价 - 最低价) / 昨收价 × 100%

        Parameters:
        -----------
        high : pd.Series
            最高价
        low : pd.Series
            最低价
        pre_close : pd.Series
            昨收价

        Returns:
        --------
        pd.Series
            振幅（百分比）

        理论：
        - 衡量股价波动范围
        - 高振幅表示活跃度高
        - 可能是多空分歧或主力操作
        """
        amplitude = ((high - low) / pre_close) * 100

        # 过滤异常值（A股涨跌停限制为±10%）
        amplitude = amplitude[(amplitude >= 0) & (amplitude <= 20)]

        return amplitude

    @staticmethod
    def calculate_rsi(close_prices, window=14):
        """
        计算RSI（相对强弱指标）

        RSI = 100 - 100 / (1 + RS)
        其中 RS = 平均涨幅 / 平均跌幅

        Parameters:
        -----------
        close_prices : pd.Series
            收盘价序列
        window : int
            计算窗口（默认14天）

        Returns:
        --------
        pd.Series
            RSI值（0-100）

        理论：
        - 衡量超买超卖
        - >70 超买，<30 超卖
        - 背离信号
        """
        # 计算价格变化
        delta = close_prices.diff()

        # 分离涨跌
        gain = delta.where(delta > 0, 0)
        loss = -delta.where(delta < 0, 0)

        # 计算平均涨跌幅
        avg_gain = gain.rolling(window=window).mean()
        avg_loss = loss.rolling(window=window).mean()

        # 计算RS和RSI
        rs = avg_gain / avg_loss
        rsi = 100 - (100 / (1 + rs))

        return rsi

    @staticmethod
    def calculate_macd(close_prices, fast=12, slow=26, signal=9):
        """
        计算MACD（指数平滑移动平均线）

        MACD = EMA(fast) - EMA(slow)
        Signal = EMA(MACD, signal)
        Histogram = MACD - Signal

        Parameters:
        -----------
        close_prices : pd.Series
            收盘价序列
        fast : int
            快线周期（默认12）
        slow : int
            慢线周期（默认26）
        signal : int
            信号线周期（默认9）

        Returns:
        --------
        dict
            包含macd、signal、histogram

        理论：
        - 趋势跟踪指标
        - 金叉（MACD上穿Signal）买入
        - 死叉（MACD下穿Signal）卖出
        """
        # 计算EMA
        ema_fast = close_prices.ewm(span=fast, adjust=False).mean()
        ema_slow = close_prices.ewm(span=slow, adjust=False).mean()

        # MACD线
        macd_line = ema_fast - ema_slow

        # 信号线
        signal_line = macd_line.ewm(span=signal, adjust=False).mean()

        # 柱状图
        histogram = macd_line - signal_line

        return {
            'macd': macd_line,
            'signal': signal_line,
            'histogram': histogram
        }

    @staticmethod
    def calculate_bollinger_bands(close_prices, window=20, num_std=2):
        """
        计算布林带

        中轨 = MA(close, window)
        上轨 = 中轨 + num_std × std
        下轨 = 中轨 - num_std × std

        Parameters:
        -----------
        close_prices : pd.Series
            收盘价序列
        window : int
            计算窗口（默认20天）
        num_std : float
            标准差倍数（默认2倍）

        Returns:
        --------
        dict
            包含upper、middle、lower

        理论：
        - 价格通道指标
        - 价格触及上轨可能回调
        - 价格触及下轨可能反弹
        - 带宽收窄后往往有大行情
        """
        # 中轨（移动平均）
        middle = close_prices.rolling(window=window).mean()

        # 标准差
        std = close_prices.rolling(window=window).std()

        # 上下轨
        upper = middle + num_std * std
        lower = middle - num_std * std

        return {
            'upper': upper,
            'middle': middle,
            'lower': lower,
            'bandwidth': (upper - lower) / middle  # 带宽
        }

    @staticmethod
    def calculate_atr(high, low, close, window=14):
        """
        计算ATR（平均真实波幅）

        TR = max(high-low, abs(high-pre_close), abs(low-pre_close))
        ATR = MA(TR, window)

        Parameters:
        -----------
        high : pd.Series
            最高价
        low : pd.Series
            最低价
        close : pd.Series
            收盘价
        window : int
            计算窗口（默认14天）

        Returns:
        --------
        pd.Series
            ATR值

        理论：
        - 衡量市场波动性
        - 用于设置止损位
        - ATR上升表示波动加剧
        """
        pre_close = close.shift(1)

        # 计算真实波幅
        tr1 = high - low
        tr2 = (high - pre_close).abs()
        tr3 = (low - pre_close).abs()

        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)

        # 计算ATR
        atr = tr.rolling(window=window).mean()

        return atr


if __name__ == '__main__':
    # 测试代码
    print("="*70)
    print("技术因子测试")
    print("="*70)

    # 模拟OHLCV数据
    n = 100
    np.random.seed(42)

    dates = pd.date_range('2023-01-01', periods=n, freq='D')
    close = pd.Series(np.cumsum(np.random.randn(n)) + 100, index=dates, name='close')
    high = close + np.random.uniform(0, 2, n)
    low = close - np.random.uniform(0, 2, n)
    volume = pd.Series(np.random.uniform(1e6, 1e7, n), index=dates, name='volume')
    shares = 1e8  # 1亿股流通股本

    # 计算因子
    print("\n计算技术因子...")

    # 日收益率
    returns = close.pct_change()

    volatility = TechnicalFactors.calculate_volatility(returns, window=20)
    print(f"\n波动率 (20日):")
    print(f"  均值: {volatility.mean():.4f} ({volatility.mean()*100:.2f}%)")
    print(f"  最新值: {volatility.iloc[-1]:.4f} ({volatility.iloc[-1]*100:.2f}%)")

    turnover = TechnicalFactors.calculate_turnover_rate(volume, shares)
    print(f"\n换手率:")
    print(f"  均值: {turnover.mean():.4f}%")
    print(f"  最新值: {turnover.iloc[-1]:.4f}%")

    volume_ratio = TechnicalFactors.calculate_volume_ratio(volume, window=5)
    print(f"\n量比 (5日):")
    print(f"  均值: {volume_ratio.mean():.4f}")
    print(f"  最新值: {volume_ratio.iloc[-1]:.4f}")

    pre_close = close.shift(1)
    amplitude = TechnicalFactors.calculate_amplitude(high, low, pre_close)
    print(f"\n振幅:")
    print(f"  均值: {amplitude.mean():.4f}%")
    print(f"  最新值: {amplitude.iloc[-1]:.4f}%")

    rsi = TechnicalFactors.calculate_rsi(close, window=14)
    print(f"\nRSI (14日):")
    print(f"  均值: {rsi.mean():.2f}")
    print(f"  最新值: {rsi.iloc[-1]:.2f}")
    if rsi.iloc[-1] > 70:
        print(f"  状态: 超买")
    elif rsi.iloc[-1] < 30:
        print(f"  状态: 超卖")
    else:
        print(f"  状态: 正常")

    macd_result = TechnicalFactors.calculate_macd(close)
    print(f"\nMACD:")
    print(f"  MACD值: {macd_result['macd'].iloc[-1]:.4f}")
    print(f"  信号线: {macd_result['signal'].iloc[-1]:.4f}")
    print(f"  柱状图: {macd_result['histogram'].iloc[-1]:.4f}")

    bb = TechnicalFactors.calculate_bollinger_bands(close, window=20)
    print(f"\n布林带 (20日):")
    print(f"  上轨: {bb['upper'].iloc[-1]:.2f}")
    print(f"  中轨: {bb['middle'].iloc[-1]:.2f}")
    print(f"  下轨: {bb['lower'].iloc[-1]:.2f}")
    print(f"  当前价格: {close.iloc[-1]:.2f}")
    print(f"  带宽: {bb['bandwidth'].iloc[-1]:.4f}")

    atr = TechnicalFactors.calculate_atr(high, low, close, window=14)
    print(f"\nATR (14日):")
    print(f"  均值: {atr.mean():.4f}")
    print(f"  最新值: {atr.iloc[-1]:.4f}")

    print("\n" + "="*70)
    print("技术因子测试完成！")
    print("="*70)
