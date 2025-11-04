"""
技术指标计算模块
用于计算各种量化交易中常用的技术指标
"""
import numpy as np
import pandas as pd
from typing import List, Tuple


class TechnicalIndicators:
    """技术指标计算类"""
    
    @staticmethod
    def calculate_ema(prices: List[float], period: int) -> float:
        """
        计算指数移动平均线 (Exponential Moving Average)
        :param prices: 价格序列(从旧到新)
        :param period: 周期
        :return: 当前EMA值
        """
        if len(prices) < period:
            return None
        
        df = pd.DataFrame({'price': prices})
        ema = df['price'].ewm(span=period, adjust=False).mean()
        return float(ema.iloc[-1])
    
    @staticmethod
    def calculate_sma(prices: List[float], period: int) -> float:
        """
        计算简单移动平均线 (Simple Moving Average)
        :param prices: 价格序列
        :param period: 周期
        :return: 当前SMA值
        """
        if len(prices) < period:
            return None
        return float(np.mean(prices[-period:]))
    
    @staticmethod
    def calculate_rsi(prices: List[float], period: int = 14) -> float:
        """
        计算相对强弱指数 (Relative Strength Index)
        :param prices: 价格序列
        :param period: 周期,默认14
        :return: RSI值 (0-100)
        """
        if len(prices) < period + 1:
            return None
        
        deltas = np.diff(prices)
        gains = np.where(deltas > 0, deltas, 0)
        losses = np.where(deltas < 0, -deltas, 0)
        
        avg_gain = np.mean(gains[-period:])
        avg_loss = np.mean(losses[-period:])
        
        if avg_loss == 0:
            return 100.0
        
        rs = avg_gain / avg_loss
        rsi = 100 - (100 / (1 + rs))
        return float(rsi)
    
    @staticmethod
    def calculate_macd(prices: List[float], 
                      fast_period: int = 12, 
                      slow_period: int = 26, 
                      signal_period: int = 9) -> Tuple[float, float, float]:
        """
        计算MACD指标 (Moving Average Convergence Divergence)
        :param prices: 价格序列
        :param fast_period: 快线周期
        :param slow_period: 慢线周期
        :param signal_period: 信号线周期
        :return: (MACD线, 信号线, 柱状图)
        """
        if len(prices) < slow_period + signal_period:
            return None, None, None
        
        df = pd.DataFrame({'price': prices})
        ema_fast = df['price'].ewm(span=fast_period, adjust=False).mean()
        ema_slow = df['price'].ewm(span=slow_period, adjust=False).mean()
        
        macd_line = ema_fast - ema_slow
        signal_line = macd_line.ewm(span=signal_period, adjust=False).mean()
        histogram = macd_line - signal_line
        
        return (float(macd_line.iloc[-1]), 
                float(signal_line.iloc[-1]), 
                float(histogram.iloc[-1]))
    
    @staticmethod
    def calculate_bollinger_bands(prices: List[float], 
                                  period: int = 20, 
                                  num_std: float = 2.0) -> Tuple[float, float, float]:
        """
        计算布林带 (Bollinger Bands)
        :param prices: 价格序列
        :param period: 周期
        :param num_std: 标准差倍数
        :return: (上轨, 中轨, 下轨)
        """
        if len(prices) < period:
            return None, None, None
        
        recent_prices = prices[-period:]
        middle = np.mean(recent_prices)
        std = np.std(recent_prices)
        
        upper = middle + (num_std * std)
        lower = middle - (num_std * std)
        
        return (float(upper), float(middle), float(lower))
    
    @staticmethod
    def calculate_atr(high: List[float], 
                     low: List[float], 
                     close: List[float], 
                     period: int = 14) -> float:
        """
        计算平均真实波幅 (Average True Range)
        :param high: 最高价序列
        :param low: 最低价序列
        :param close: 收盘价序列
        :param period: 周期
        :return: ATR值
        """
        if len(high) < period + 1 or len(low) < period + 1 or len(close) < period + 1:
            return None
        
        tr_list = []
        for i in range(1, len(close)):
            h_l = high[i] - low[i]
            h_pc = abs(high[i] - close[i-1])
            l_pc = abs(low[i] - close[i-1])
            tr = max(h_l, h_pc, l_pc)
            tr_list.append(tr)
        
        if len(tr_list) < period:
            return None
        
        atr = np.mean(tr_list[-period:])
        return float(atr)
    
    @staticmethod
    def calculate_volume_profile(prices: List[float], 
                                 volumes: List[float], 
                                 num_bins: int = 10) -> dict:
        """
        计算成交量分布 (Volume Profile)
        :param prices: 价格序列
        :param volumes: 成交量序列
        :param num_bins: 价格区间数量
        :return: 各价格区间的成交量分布
        """
        if len(prices) != len(volumes) or len(prices) == 0:
            return {}
        
        price_min = min(prices)
        price_max = max(prices)
        bin_size = (price_max - price_min) / num_bins
        
        volume_profile = {}
        for price, volume in zip(prices, volumes):
            bin_idx = int((price - price_min) / bin_size) if bin_size > 0 else 0
            bin_idx = min(bin_idx, num_bins - 1)
            bin_range = f"${price_min + bin_idx * bin_size:.2f}-${price_min + (bin_idx + 1) * bin_size:.2f}"
            
            if bin_range not in volume_profile:
                volume_profile[bin_range] = 0
            volume_profile[bin_range] += volume
        
        return volume_profile
    
    @staticmethod
    def detect_pattern(candles: List[dict]) -> str:
        """
        检测K线形态
        :param candles: K线数据列表,每个元素包含 open, high, low, close
        :return: 形态名称
        """
        if len(candles) < 3:
            return "数据不足"
        
        last = candles[-1]
        prev = candles[-2]
        prev2 = candles[-3]
        
        # 检测锤子线
        body = abs(last['close'] - last['open'])
        lower_shadow = min(last['open'], last['close']) - last['low']
        upper_shadow = last['high'] - max(last['open'], last['close'])
        
        if lower_shadow > body * 2 and upper_shadow < body * 0.5:
            return "锤子线(Hammer)"
        
        # 检测吞没形态
        if (prev['close'] < prev['open'] and  # 前一根是阴线
            last['close'] > last['open'] and  # 当前是阳线
            last['open'] < prev['close'] and  # 当前开盘低于前收盘
            last['close'] > prev['open']):    # 当前收盘高于前开盘
            return "看涨吞没(Bullish Engulfing)"
        
        if (prev['close'] > prev['open'] and  # 前一根是阳线
            last['close'] < last['open'] and  # 当前是阴线
            last['open'] > prev['close'] and  # 当前开盘高于前收盘
            last['close'] < prev['open']):    # 当前收盘低于前开盘
            return "看跌吞没(Bearish Engulfing)"
        
        # 检测三连阳/阴
        if (candles[-1]['close'] > candles[-1]['open'] and
            candles[-2]['close'] > candles[-2]['open'] and
            candles[-3]['close'] > candles[-3]['open']):
            return "三连阳(Three White Soldiers)"
        
        if (candles[-1]['close'] < candles[-1]['open'] and
            candles[-2]['close'] < candles[-2]['open'] and
            candles[-3]['close'] < candles[-3]['open']):
            return "三连阴(Three Black Crows)"
        
        return "无明显形态"
    
    @staticmethod
    def calculate_adx(highs: List[float], lows: List[float], closes: List[float], period: int = 14) -> Tuple[float, float, float]:
        """计算ADX, +DI, -DI"""
        if len(highs) < period * 2:
            return 0.0, 0.0, 0.0
        
        df = pd.DataFrame({'high': highs, 'low': lows, 'close': closes})
        
        # +DM and -DM
        df['up_move'] = df['high'].diff()
        df['down_move'] = -df['low'].diff()
        
        df['plus_dm'] = np.where((df['up_move'] > df['down_move']) & (df['up_move'] > 0), df['up_move'], 0)
        df['minus_dm'] = np.where((df['down_move'] > df['up_move']) & (df['down_move'] > 0), df['down_move'], 0)

        # ATR for smoothing
        df['tr'] = np.maximum(df['high'] - df['low'], 
                              np.maximum(abs(df['high'] - df['close'].shift(1)), 
                                         abs(df['low'] - df['close'].shift(1))))
        
        atr = df['tr'].ewm(span=period, adjust=False).mean()
        
        # +DI and -DI
        plus_di = 100 * (df['plus_dm'].ewm(span=period, adjust=False).mean() / atr)
        minus_di = 100 * (df['minus_dm'].ewm(span=period, adjust=False).mean() / atr)
        
        # ADX
        dx = 100 * (abs(plus_di - minus_di) / (plus_di + minus_di).replace(0, 1))
        adx = dx.ewm(span=period, adjust=False).mean()
        
        return adx.iloc[-1], plus_di.iloc[-1], minus_di.iloc[-1]

    @staticmethod
    def calculate_stochastic(highs: List[float], lows: List[float], closes: List[float], k_period: int = 14, d_period: int = 3) -> Tuple[float, float]:
        """计算随机指标 (Stochastic Oscillator)"""
        if len(closes) < k_period:
            return 50.0, 50.0
        
        series_h = pd.Series(highs)
        series_l = pd.Series(lows)
        series_c = pd.Series(closes)
        
        lowest_low = series_l.rolling(window=k_period).min()
        highest_high = series_h.rolling(window=k_period).max()
        
        k_line = 100 * ((series_c - lowest_low) / (highest_high - lowest_low))
        d_line = k_line.rolling(window=d_period).mean()
        
        return k_line.iloc[-1], d_line.iloc[-1]

    @staticmethod
    def calculate_bollinger_band_width(upper_band: float, lower_band: float, middle_band: float) -> float:
        """计算布林带宽度"""
        if middle_band == 0:
            return 0.0
        return (upper_band - lower_band) / middle_band

    @staticmethod
    def calculate_historical_volatility(prices: List[float], period: int = 20) -> float:
        """计算历史波动率"""
        if len(prices) < period:
            return 0.0
        
        series = pd.Series(prices)
        log_returns = np.log(series / series.shift(1))
        
        # 年化波动率 (假设每天一个数据点)
        # 如果是小时或分钟数据，这个年化因子需要调整，但这里只返回原始波动率
        volatility = log_returns.rolling(window=period).std()
        
        return volatility.iloc[-1]
