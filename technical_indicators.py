"""
技术指标计算模块
用于计算各种量化交易中常用的技术指标
"""
import numpy as np
import pandas as pd
from typing import List, Tuple, Optional, Dict


class TechnicalIndicators:
    """技术指标计算类"""
    
    @staticmethod
    def calculate_ema(prices: List[float], period: int) -> float:
        """
        计算指数移动平均线 (Exponential Moving Average) - 优化版本
        :param prices: 价格序列(从旧到新)
        :param period: 周期
        :return: 当前EMA值
        """
        if len(prices) < period:
            return None
        
        # 使用NumPy加速计算
        prices_array = np.array(prices, dtype=np.float64)
        alpha = 2 / (period + 1)
        
        # 初始化EMA为SMA
        ema = np.mean(prices_array[:period])
        
        # 递推计算EMA
        for price in prices_array[period:]:
            ema = alpha * price + (1 - alpha) * ema
        
        return float(ema)
    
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
        计算相对强弱指数 (Relative Strength Index) - 优化版本
        :param prices: 价格序列
        :param period: 周期,默认14
        :return: RSI值 (0-100)
        """
        if len(prices) < period + 1:
            return None
        
        # 使用NumPy加速
        prices_array = np.array(prices, dtype=np.float64)
        deltas = np.diff(prices_array)
        
        gains = np.where(deltas > 0, deltas, 0)
        losses = np.where(deltas < 0, -deltas, 0)
        
        # 使用指数移动平均
        avg_gain = np.mean(gains[:period])
        avg_loss = np.mean(losses[:period])
        
        alpha = 1 / period
        for i in range(period, len(gains)):
            avg_gain = alpha * gains[i] + (1 - alpha) * avg_gain
            avg_loss = alpha * losses[i] + (1 - alpha) * avg_loss
        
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
    def calculate_stochastic(highs: List[float], lows: List[float], closes: List[float], k_period: int = 14, d_period: int = 3, slowing_period: int = 3) -> Tuple[Optional[List[float]], Optional[List[float]]]:
        """
        计算慢速随机指标 (Slow Stochastic Oscillator) %K 和 %D
        :param highs: 最高价列表
        :param lows: 最低价列表
        :param closes: 收盘价列表
        :param k_period: %K的周期
        :param d_period: %D的周期 (对慢速%K的移动平均)
        :param slowing_period: 慢速%K的平滑周期
        :return: (慢速%K值列表, 慢速%D值列表)
        """
        if len(closes) < k_period + slowing_period + d_period:
            return None, None
        
        try:
            highs_series = pd.Series(highs)
            lows_series = pd.Series(lows)
            closes_series = pd.Series(closes)
            
            # 计算 快速 %K
            low_min = lows_series.rolling(window=k_period).min()
            high_max = highs_series.rolling(window=k_period).max()
            fast_k = 100 * ((closes_series - low_min) / (high_max - low_min))
            
            # 计算 慢速 %K (对快速%K进行平滑)
            slow_k = fast_k.rolling(window=slowing_period).mean()
            
            # 计算 慢速 %D (对慢速%K进行平滑)
            slow_d = slow_k.rolling(window=d_period).mean()
            
            return slow_k.tolist(), slow_d.tolist()
        except Exception as e:
            print(f"计算Stochastic时出错: {e}")
            return None, None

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
    
    @staticmethod
    def calculate_wr(highs: List[float], lows: List[float], closes: List[float], period: int = 14) -> Optional[List[float]]:
        """
        计算威廉指标 (Williams %R)
        :param highs: 最高价列表
        :param lows: 最低价列表
        :param closes: 收盘价列表
        :param period: 周期，默认14
        :return: WR值列表 (范围-100到0)
        """
        if len(closes) < period:
            return None
        
        highs_series = pd.Series(highs)
        lows_series = pd.Series(lows)
        closes_series = pd.Series(closes)
        
        highest_high = highs_series.rolling(window=period).max()
        lowest_low = lows_series.rolling(window=period).min()
        
        wr = -100 * ((highest_high - closes_series) / (highest_high - lowest_low))
        
        return wr.tolist()
    
    @staticmethod
    def calculate_cci(highs: List[float], lows: List[float], closes: List[float], period: int = 20) -> Optional[List[float]]:
        """
        计算顺势指标 (Commodity Channel Index)
        :param highs: 最高价列表
        :param lows: 最低价列表
        :param closes: 收盘价列表
        :param period: 周期，默认20
        :return: CCI值列表
        """
        if len(closes) < period:
            return None
        
        # 计算典型价格 (Typical Price)
        tp = (pd.Series(highs) + pd.Series(lows) + pd.Series(closes)) / 3
        
        # 计算移动平均
        sma_tp = tp.rolling(window=period).mean()
        
        # 计算平均偏差
        mean_deviation = tp.rolling(window=period).apply(lambda x: np.abs(x - x.mean()).mean())
        
        # 计算CCI
        cci = (tp - sma_tp) / (0.015 * mean_deviation)
        
        return cci.tolist()
    
    @staticmethod
    def calculate_obv(closes: List[float], volumes: List[float]) -> Optional[List[float]]:
        """
        计算能量潮指标 (On Balance Volume)
        :param closes: 收盘价列表
        :param volumes: 成交量列表
        :return: OBV值列表
        """
        if len(closes) != len(volumes) or len(closes) < 2:
            return None
        
        obv = [0]
        for i in range(1, len(closes)):
            if closes[i] > closes[i-1]:
                obv.append(obv[-1] + volumes[i])
            elif closes[i] < closes[i-1]:
                obv.append(obv[-1] - volumes[i])
            else:
                obv.append(obv[-1])
        
        return obv
    
    @staticmethod
    def calculate_mfi(highs: List[float], lows: List[float], closes: List[float], volumes: List[float], period: int = 14) -> Optional[List[float]]:
        """
        计算资金流量指标 (Money Flow Index)
        :param highs: 最高价列表
        :param lows: 最低价列表
        :param closes: 收盘价列表
        :param volumes: 成交量列表
        :param period: 周期，默认14
        :return: MFI值列表 (范围0-100)
        """
        if len(closes) < period + 1:
            return None
        
        # 计算典型价格
        tp = (pd.Series(highs) + pd.Series(lows) + pd.Series(closes)) / 3
        
        # 计算资金流量
        mf = tp * pd.Series(volumes)
        
        # 分别计算正负资金流量
        positive_mf = []
        negative_mf = []
        
        for i in range(1, len(tp)):
            if tp.iloc[i] > tp.iloc[i-1]:
                positive_mf.append(mf.iloc[i])
                negative_mf.append(0)
            elif tp.iloc[i] < tp.iloc[i-1]:
                positive_mf.append(0)
                negative_mf.append(mf.iloc[i])
            else:
                positive_mf.append(0)
                negative_mf.append(0)
        
        # 在开头添加0以对齐长度
        positive_mf.insert(0, 0)
        negative_mf.insert(0, 0)
        
        positive_mf_series = pd.Series(positive_mf)
        negative_mf_series = pd.Series(negative_mf)
        
        # 计算资金流量比率
        positive_mf_sum = positive_mf_series.rolling(window=period).sum()
        negative_mf_sum = negative_mf_series.rolling(window=period).sum()
        
        mfr = positive_mf_sum / negative_mf_sum.replace(0, 1)
        
        # 计算MFI
        mfi = 100 - (100 / (1 + mfr))
        
        return mfi.tolist()
    
    @staticmethod
    def calculate_dmi(highs: List[float], lows: List[float], closes: List[float], period: int = 14) -> Tuple[Optional[List[float]], Optional[List[float]], Optional[List[float]]]:
        """
        计算DMI指标 (Directional Movement Index)，包含ADX
        :return: (ADX列表, +DI列表, -DI列表)
        """
        if len(highs) < period * 2:
            return None, None, None
        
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
        
        return adx.tolist(), plus_di.tolist(), minus_di.tolist()
    
    @staticmethod
    def calculate_roc(closes: List[float], period: int = 12) -> Optional[List[float]]:
        """
        计算变动率指标 (Rate of Change)
        :param closes: 收盘价列表
        :param period: 周期，默认12
        :return: ROC值列表 (百分比)
        """
        if len(closes) < period + 1:
            return None
        
        closes_series = pd.Series(closes)
        roc = ((closes_series - closes_series.shift(period)) / closes_series.shift(period)) * 100
        
        return roc.tolist()
    
    @staticmethod
    def calculate_trix(closes: List[float], period: int = 15) -> Optional[List[float]]:
        """
        计算三重指数平滑移动平均线 (TRIX)
        :param closes: 收盘价列表
        :param period: 周期，默认15
        :return: TRIX值列表
        """
        if len(closes) < period * 3:
            return None
        
        closes_series = pd.Series(closes)
        
        # 第一次EMA
        ema1 = closes_series.ewm(span=period, adjust=False).mean()
        
        # 第二次EMA
        ema2 = ema1.ewm(span=period, adjust=False).mean()
        
        # 第三次EMA
        ema3 = ema2.ewm(span=period, adjust=False).mean()
        
        # 计算TRIX
        trix = ((ema3 - ema3.shift(1)) / ema3.shift(1)) * 100
        
        return trix.tolist()
    
    @staticmethod
    def calculate_brar(opens: List[float], highs: List[float], lows: List[float], closes: List[float], period: int = 26) -> Tuple[Optional[List[float]], Optional[List[float]]]:
        """
        计算BRAR指标 (人气指标和意愿指标)
        :return: (BR列表, AR列表)
        """
        if len(closes) < period + 1:
            return None, None
        
        df = pd.DataFrame({
            'open': opens,
            'high': highs,
            'low': lows,
            'close': closes
        })
        
        # 计算AR
        df['ho'] = df['high'] - df['open']
        df['ol'] = df['open'] - df['low']
        
        ar_sum_ho = df['ho'].rolling(window=period).sum()
        ar_sum_ol = df['ol'].rolling(window=period).sum()
        
        ar = (ar_sum_ho / ar_sum_ol.replace(0, 1)) * 100
        
        # 计算BR
        df['hc'] = df['high'] - df['close'].shift(1)
        df['cl'] = df['close'].shift(1) - df['low']
        
        br_sum_hc = df['hc'].rolling(window=period).sum()
        br_sum_cl = df['cl'].rolling(window=period).sum()
        
        br = (br_sum_hc / br_sum_cl.replace(0, 1)) * 100
        
        return br.tolist(), ar.tolist()
    
    @staticmethod
    def calculate_kdj(highs: List[float], lows: List[float], closes: List[float], 
                      n: int = 9, m1: int = 3, m2: int = 3) -> Tuple[Optional[List[float]], Optional[List[float]], Optional[List[float]]]:
        """
        计算KDJ指标 (随机指标)
        :param n: RSV周期，默认9
        :param m1: K值的平滑周期，默认3
        :param m2: D值的平滑周期，默认3
        :return: (K列表, D列表, J列表)
        """
        if len(closes) < n + m1 + m2:
            return None, None, None
        
        highs_series = pd.Series(highs)
        lows_series = pd.Series(lows)
        closes_series = pd.Series(closes)
        
        # 计算RSV
        low_min = lows_series.rolling(window=n).min()
        high_max = highs_series.rolling(window=n).max()
        rsv = ((closes_series - low_min) / (high_max - low_min).replace(0, 1)) * 100
        
        # 计算K值
        k = rsv.ewm(com=m1-1, adjust=False).mean()
        
        # 计算D值
        d = k.ewm(com=m2-1, adjust=False).mean()
        
        # 计算J值
        j = 3 * k - 2 * d
        
        return k.tolist(), d.tolist(), j.tolist()
    
    @staticmethod
    def calculate_vwap(highs: List[float], lows: List[float], closes: List[float], volumes: List[float]) -> Optional[List[float]]:
        """
        计算成交量加权平均价 (Volume Weighted Average Price)
        :return: VWAP值列表
        """
        if len(closes) != len(volumes) or len(closes) < 1:
            return None
        
        # 计算典型价格
        tp = (pd.Series(highs) + pd.Series(lows) + pd.Series(closes)) / 3
        volumes_series = pd.Series(volumes)
        
        # 计算累积的价格*成交量
        cumulative_tp_vol = (tp * volumes_series).cumsum()
        
        # 计算累积成交量
        cumulative_vol = volumes_series.cumsum()
        
        # 计算VWAP
        vwap = cumulative_tp_vol / cumulative_vol.replace(0, 1)
        
        return vwap.tolist()
    
    @staticmethod
    def calculate_pivot_points(high: float, low: float, close: float) -> Dict[str, float]:
        """
        计算枢轴点 (Pivot Points)
        :param high: 前一周期最高价
        :param low: 前一周期最低价
        :param close: 前一周期收盘价
        :return: 包含PP, R1, R2, R3, S1, S2, S3的字典
        """
        pp = (high + low + close) / 3
        
        r1 = 2 * pp - low
        s1 = 2 * pp - high
        
        r2 = pp + (high - low)
        s2 = pp - (high - low)
        
        r3 = high + 2 * (pp - low)
        s3 = low - 2 * (high - pp)
        
        return {
            'PP': pp,
            'R1': r1, 'R2': r2, 'R3': r3,
            'S1': s1, 'S2': s2, 'S3': s3
        }
