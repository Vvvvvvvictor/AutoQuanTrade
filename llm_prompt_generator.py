"""
LLM提示词生成器 - 优化版本
使用并行处理和矢量运算加速数据获取和指标计算
"""
from market_data_collector import MarketDataCollector
from datetime import datetime, timedelta
from typing import Dict, List, Optional
import numpy as np
from decimal import Decimal
from prompt_template import get_system_prompt
from trading_precision import TradingPrecision
from concurrent.futures import ThreadPoolExecutor, as_completed
import time


class LLMPromptGenerator:
    """LLM提示词生成器 - 优化版本"""
    
    def __init__(self, data_collector: MarketDataCollector, precision_manager: TradingPrecision = None):
        """
        初始化提示词生成器
        :param data_collector: 市场数据收集器实例
        :param precision_manager: 交易精度管理器实例（可选，如果不提供会自动创建）
        """
        self.collector = data_collector
        self.precision_manager = precision_manager or TradingPrecision(data_collector)
        self.executor = ThreadPoolExecutor(max_workers=10)
    
    def format_candles_for_display(self, candles: List[Dict], price_decimals: int, num_candles: int = 6) -> str:
        """
        格式化K线数据用于显示
        :param candles: K线数据列表
        :param price_decimals: 价格小数位数
        :param num_candles: 显示的K线数量
        :return: 格式化的字符串
        """
        if not candles:
            return "无数据"
        
        recent_candles = candles[-num_candles:] if len(candles) > num_candles else candles
        output = []
        
        for i, candle in enumerate(recent_candles):
            idx = len(recent_candles) - i - 1
            # 确保volume是float类型
            volume = float(candle['volume']) if not isinstance(candle['volume'], (int, float)) else candle['volume']
            line = (f"- T-{idx}: O:${candle['open']:.{price_decimals}f} H:${candle['high']:.{price_decimals}f} "
                   f"L:${candle['low']:.{price_decimals}f} C:${candle['close']:.{price_decimals}f} V:{volume:.2f} BTC")
            output.append(line)
        
        return "\n".join(output)
    
    def format_orderbook(self, orderbook: Dict, price_decimals: int, depth: int = 3) -> str:
        """
        格式化订单簿数据
        :param orderbook: 订单簿数据
        :param price_decimals: 价格小数位数
        :param depth: 显示深度
        :return: 格式化的字符串
        """
        if not orderbook:
            return "无订单簿数据"
        
        bids_str = ", ".join([f"[{bid[1]:.2f} BTC @ ${bid[0]:.{price_decimals}f}]" 
                             for bid in orderbook['bids'][:depth]])
        asks_str = ", ".join([f"[{ask[1]:.2f} BTC @ ${ask[0]:.{price_decimals}f}]" 
                             for ask in orderbook['asks'][:depth]])
        
        return f"  Bids(买): {bids_str}\n  Asks(卖): {asks_str}"
    
    def format_trading_precision(self, instId: str, current_price: float = None) -> str:
        """
        格式化交易精度信息
        :param instId: 交易对ID
        :param current_price: 当前价格（用于计算最小保证金）
        :return: 格式化的精度信息字符串
        """
        precision = self.precision_manager.get_precision(instId)
        
        tick_sz = precision['tickSz']
        lot_sz = precision['lotSz']
        min_sz = precision['minSz']
        ct_val = float(precision.get('ctVal', 1.0))
        ct_val_ccy = precision.get('ctValCcy', instId.split('-')[0])
        
        def get_decimals(value):
            value_decimal = Decimal(str(value))
            return -value_decimal.normalize().as_tuple().exponent
        
        price_decimals = get_decimals(tick_sz)
        size_decimals = get_decimals(lot_sz)
        
        info = f"""价格精度(tickSz): {tick_sz} (小数位: {price_decimals}位)
数量精度(lotSz): {lot_sz} 张 (小数位: {size_decimals}位)
最小下单量(minSz): {min_sz} 张
合约面值(ctVal): 1张 = {ct_val} {ct_val_ccy}"""
        
        return info
    
    def analyze_market_sentiment(self, orderbook: Dict, funding_rate: Optional[Dict], 
                                 open_interest: Optional[Dict]) -> Dict:
        """
        分析市场情绪
        :return: 情绪分析结果
        """
        sentiment = {}
        
        # 订单簿压力分析
        if orderbook:
            total_bid_volume = sum([bid[1] for bid in orderbook['bids'][:10]])
            total_ask_volume = sum([ask[1] for ask in orderbook['asks'][:10]])
            
            if total_bid_volume > total_ask_volume * 1.2:
                sentiment['orderbook_pressure'] = 'bullish'
            elif total_ask_volume > total_bid_volume * 1.2:
                sentiment['orderbook_pressure'] = 'bearish'
            else:
                sentiment['orderbook_pressure'] = 'neutral'
            
            spread = orderbook['asks'][0][0] - orderbook['bids'][0][0]
            sentiment['spread'] = spread
        
        # 资金费率分析
        if funding_rate:
            rate = funding_rate.get('funding_rate', 0)
            if rate > 0.001:
                sentiment['funding'] = 'high_positive'
            elif rate < -0.001:
                sentiment['funding'] = 'high_negative'
            else:
                sentiment['funding'] = 'neutral'
        
        return sentiment
    
    def _format_indicator_section(self, title: str, candles: List[Dict], indicators: Dict, 
                                  data_config: Dict, indicator_config: Dict, 
                                  current_price: float, price_decimals: int) -> str:
        """
        格式化单个时间周期的完整指标部分（增强版 - 展示历史变化趋势）
        """
        analysis = f"\n{title}\n"
        timeframe = title.split(' ')[2].split('K')[0]
        
        display_key = f"display_candles_{timeframe}"
        display_count = data_config.get(display_key, 12)

        if len(candles) >= display_count:
            analysis += self.format_candles_for_display(candles, price_decimals, display_count)
            analysis += "\n"

        # 辅助函数：格式化指标变化趋势
        def format_trend(values, decimals=2, show_count=None):
            """展示指标最近N个周期的变化"""
            if show_count is None:
                show_count = indicator_config.get('trend_periods', 5)
            if not values or not isinstance(values, list):
                return "N/A"
            recent = values[-show_count:] if len(values) > show_count else values
            if not recent:
                return "N/A"
            trend_str = " -> ".join([f"{v:.{decimals}f}" for v in recent if v is not None])
            
            # 添加趋势箭头
            if len(recent) >= 2 and recent[-1] is not None and recent[-2] is not None:
                if recent[-1] > recent[-2]:
                    trend_str += " /"
                elif recent[-1] < recent[-2]:
                    trend_str += " \\"
                else:
                    trend_str += " -"
            return trend_str
        
        # 辅助函数：获取最新值
        def get_latest(value):
            if isinstance(value, list) and value:
                return value[-1]
            return value
        
        # === 1. 均线系统 ===
        analysis += "\n**均线系统 (EMA)**\n"
        ema_periods = indicator_config.get('ema_periods', [7, 12, 26, 50, 100, 200])
        for p in ema_periods:
            if indicators.get(f'ema_{p}'):
                ema_val = get_latest(indicators[f'ema_{p}'])
                if ema_val:
                    analysis += f"  EMA{p}: ${ema_val:.{price_decimals}f}"
                    # 相对当前价格的位置
                    diff_pct = ((current_price - ema_val) / ema_val) * 100
                    if diff_pct > 0:
                        analysis += f" (价格高于均线 +{diff_pct:.2f}%)\n"
                    else:
                        analysis += f" (价格低于均线 {diff_pct:.2f}%)\n"
        
        # 均线排列
        ema_values = {p: get_latest(indicators.get(f'ema_{p}')) for p in ema_periods if indicators.get(f'ema_{p}')}
        if len(ema_values) >= 3:
            sorted_emas = sorted(ema_values.items(), key=lambda x: x[1] if x[1] else 0, reverse=True)
            if sorted_emas[0][1] and sorted_emas[-1][1]:
                if sorted_emas[0][0] < sorted_emas[-1][0]:  # 短期均线在上
                    analysis += "  均线多头排列 (看涨)\n"
                else:
                    analysis += "  均线空头排列 (看跌)\n"

        # === 2. 动量指标 ===
        analysis += "\n**动量指标**\n"
        
        # RSI - 多周期
        rsi_periods = indicator_config.get('rsi_periods', [6, 14, 24])
        for period in rsi_periods:
            rsi_key = f'rsi_{period}'
            if indicators.get(rsi_key):
                rsi_list = indicators[rsi_key]
                rsi_latest = get_latest(rsi_list)
                if rsi_latest:
                    analysis += f"  RSI({period}): {rsi_latest:.2f}"
                    if rsi_latest > 70:
                        analysis += " [超买]"
                    elif rsi_latest < 30:
                        analysis += " [超卖]"
                    analysis += f"\n    趋势: {format_trend(rsi_list, 2)}\n"
        
        # WR - 多周期
        wr_periods = indicator_config.get('wr_periods', [6, 14])
        for period in wr_periods:
            wr_key = f'wr_{period}'
            if indicators.get(wr_key):
                wr_list = indicators[wr_key]
                wr_latest = get_latest(wr_list)
                if wr_latest:
                    analysis += f"  WR({period}): {wr_latest:.2f}"
                    if wr_latest > -20:
                        analysis += " [超买]"
                    elif wr_latest < -80:
                        analysis += " [超卖]"
                    analysis += f"\n    趋势: {format_trend(wr_list, 2)}\n"
        
        # CCI - 多周期
        cci_periods = indicator_config.get('cci_periods', [14, 20])
        for period in cci_periods:
            cci_key = f'cci_{period}'
            if indicators.get(cci_key):
                cci_list = indicators[cci_key]
                cci_latest = get_latest(cci_list)
                if cci_latest:
                    analysis += f"  CCI({period}): {cci_latest:.2f}"
                    if cci_latest > 100:
                        analysis += " [超买]"
                    elif cci_latest < -100:
                        analysis += " [超卖]"
                    analysis += f"\n    趋势: {format_trend(cci_list, 2)}\n"
        
        # ROC - 多周期
        roc_periods = indicator_config.get('roc_periods', [12, 25])
        for period in roc_periods:
            roc_key = f'roc_{period}'
            if indicators.get(roc_key):
                roc_list = indicators[roc_key]
                roc_latest = get_latest(roc_list)
                if roc_latest:
                    analysis += f"  ROC({period}): {roc_latest:.2f}%"
                    if roc_latest > 0:
                        analysis += " [上涨动能]"
                    else:
                        analysis += " [下跌动能]"
                    analysis += f"\n    趋势: {format_trend(roc_list, 2)}\n"

        # === 3. 趋势指标 ===
        analysis += "\n**趋势指标**\n"
        
        # MACD
        if indicators.get('macd_line') and indicators.get('macd_signal'):
            macd_list = indicators['macd_line']
            signal_list = indicators['macd_signal']
            hist_list = indicators.get('macd_histogram', [0])
            
            macd = get_latest(macd_list)
            signal = get_latest(signal_list)
            hist = get_latest(hist_list)
            
            if macd is not None and signal is not None and hist is not None:
                analysis += f"  MACD: {macd:.{price_decimals}f}, 信号: {signal:.{price_decimals}f}, 柱: {hist:.{price_decimals}f}"
                if macd > signal:
                    analysis += " [金叉]"
                else:
                    analysis += " [死叉]"
                analysis += "\n"
        
        # ADX/DMI
        if indicators.get('adx'):
            adx_list = indicators['adx']
            plus_di_list = indicators.get('plus_di', [])
            minus_di_list = indicators.get('minus_di', [])
            
            adx_latest = get_latest(adx_list)
            plus_di_latest = get_latest(plus_di_list)
            minus_di_latest = get_latest(minus_di_list)
            
            if adx_latest:
                analysis += f"  ADX: {adx_latest:.2f}"
                if adx_latest > 25:
                    analysis += " [强趋势]"
                elif adx_latest < 20:
                    analysis += " [弱趋势/震荡]"
                analysis += f"\n    趋势: {format_trend(adx_list, 2)}\n"
            
            if plus_di_latest and minus_di_latest:
                analysis += f"  +DI: {plus_di_latest:.2f}, -DI: {minus_di_latest:.2f}"
                if plus_di_latest > minus_di_latest:
                    analysis += " [多头主导]"
                else:
                    analysis += " [空头主导]"
                analysis += "\n"
        
        # TRIX
        if indicators.get('trix'):
            trix_list = indicators['trix']
            trix_latest = get_latest(trix_list)
            if trix_latest:
                analysis += f"  TRIX: {trix_latest:.4f}"
                if trix_latest > 0:
                    analysis += " [看涨]"
                else:
                    analysis += " [看跌]"
                analysis += f"\n    趋势: {format_trend(trix_list, 4)}\n"

        # === 4. 震荡指标 ===
        analysis += "\n**震荡指标**\n"
        
        # Stochastic
        if indicators.get('stoch_k') and indicators.get('stoch_d'):
            stoch_k_list = indicators['stoch_k']
            stoch_d_list = indicators['stoch_d']
            stoch_k = get_latest(stoch_k_list)
            stoch_d = get_latest(stoch_d_list)
            if stoch_k and stoch_d:
                analysis += f"  Stochastic: %K={stoch_k:.2f}, %D={stoch_d:.2f}"
                if stoch_k > 80 and stoch_d > 80:
                    analysis += " [超买区域]"
                elif stoch_k < 20 and stoch_d < 20:
                    analysis += " [超卖区域]"
                if stoch_k > stoch_d:
                    analysis += " (K线上穿D线)"
                analysis += f"\n    K趋势: {format_trend(stoch_k_list, 2)}\n"
        
        # KDJ
        if indicators.get('kdj_k') and indicators.get('kdj_d') and indicators.get('kdj_j'):
            kdj_k_list = indicators['kdj_k']
            kdj_d_list = indicators['kdj_d']
            kdj_j_list = indicators['kdj_j']
            
            kdj_k = get_latest(kdj_k_list)
            kdj_d = get_latest(kdj_d_list)
            kdj_j = get_latest(kdj_j_list)
            
            if kdj_k and kdj_d and kdj_j:
                analysis += f"  KDJ: K={kdj_k:.2f}, D={kdj_d:.2f}, J={kdj_j:.2f}"
                if kdj_j > 100:
                    analysis += " [超买]"
                elif kdj_j < 0:
                    analysis += " [超卖]"
                analysis += f"\n    J趋势: {format_trend(kdj_j_list, 2)}\n"

        # === 5. 成交量指标 ===
        analysis += "\n**成交量指标**\n"
        
        # OBV
        if indicators.get('obv'):
            obv_list = indicators['obv']
            obv_latest = get_latest(obv_list)
            if obv_latest:
                analysis += f"  OBV: {obv_latest:.2f}"
                if len(obv_list) >= 2:
                    if obv_list[-1] > obv_list[-2]:
                        analysis += " [资金流入]"
                    else:
                        analysis += " [资金流出]"
                analysis += f"\n    趋势: {format_trend(obv_list, 0)}\n"
        
        # MFI
        if indicators.get('mfi'):
            mfi_list = indicators['mfi']
            mfi_latest = get_latest(mfi_list)
            if mfi_latest:
                analysis += f"  MFI(资金流量): {mfi_latest:.2f}"
                if mfi_latest > 80:
                    analysis += " [超买]"
                elif mfi_latest < 20:
                    analysis += " [超卖]"
                analysis += f"\n    趋势: {format_trend(mfi_list, 2)}\n"
        
        # VWAP
        if indicators.get('vwap'):
            vwap_list = indicators['vwap']
            vwap_latest = get_latest(vwap_list)
            if vwap_latest:
                analysis += f"  VWAP: ${vwap_latest:.{price_decimals}f}"
                diff_pct = ((current_price - vwap_latest) / vwap_latest) * 100
                if diff_pct > 0:
                    analysis += f" (价格高于VWAP +{diff_pct:.2f}%)\n"
                else:
                    analysis += f" (价格低于VWAP {diff_pct:.2f}%)\n"

        # === 6. 波动率指标 ===
        analysis += "\n**波动率指标**\n"
        
        # 布林带
        if indicators.get('bb_upper'):
            bb_upper = get_latest(indicators['bb_upper'])
            bb_middle = get_latest(indicators['bb_middle'])
            bb_lower = get_latest(indicators['bb_lower'])
            bb_width = get_latest(indicators.get('bb_width', [0]))
            
            if bb_upper and bb_middle and bb_lower:
                analysis += f"  布林带: 上=${bb_upper:.{price_decimals}f}, 中=${bb_middle:.{price_decimals}f}, 下=${bb_lower:.{price_decimals}f}\n"
                if bb_width:
                    analysis += f"  带宽: {bb_width:.4f}"
                
                # 价格相对布林带位置
                if current_price > bb_upper:
                    analysis += " (价格突破上轨)\n"
                elif current_price < bb_lower:
                    analysis += " (价格突破下轨)\n"
                else:
                    bb_position = ((current_price - bb_lower) / (bb_upper - bb_lower)) * 100
                    analysis += f" (价格位于带内 {bb_position:.1f}%位置)\n"

        # ATR
        if indicators.get('atr_14'):
            atr = get_latest(indicators['atr_14'])
            if atr:
                atr_pct = (atr / current_price) * 100
                analysis += f"  ATR(14): ${atr:.{price_decimals}f} ({atr_pct:.2f}%)"
                if atr_pct > 2.0:
                    analysis += " [高波动]"
                elif atr_pct < 0.5:
                    analysis += " [低波动]"
                analysis += "\n"

        # === 7. 人气与意愿指标 ===
        if indicators.get('br') and indicators.get('ar'):
            analysis += "\n**BRAR指标**\n"
            br_list = indicators['br']
            ar_list = indicators['ar']
            br_latest = get_latest(br_list)
            ar_latest = get_latest(ar_list)
            
            if br_latest and ar_latest:
                analysis += f"  BR(人气): {br_latest:.2f}, AR(意愿): {ar_latest:.2f}\n"
                if br_latest > 300:
                    analysis += "  BR过高，可能回调\n"
                elif br_latest < 50:
                    analysis += "  BR过低，可能反弹\n"

        # === 8. 枢轴点 ===
        if indicators.get('pivot_points'):
            pp_data = indicators['pivot_points']
            # pivot_points 可能是字典或包含字典的列表
            pp = get_latest(pp_data) if isinstance(pp_data, list) else pp_data
            
            if pp and isinstance(pp, dict):
                analysis += f"\n**枢轴点 (Pivot Points)**\n"
                analysis += f"  PP: ${pp['PP']:.{price_decimals}f}\n"
                analysis += f"  阻力: R1=${pp['R1']:.{price_decimals}f}, R2=${pp['R2']:.{price_decimals}f}, R3=${pp['R3']:.{price_decimals}f}\n"
                analysis += f"  支撑: S1=${pp['S1']:.{price_decimals}f}, S2=${pp['S2']:.{price_decimals}f}, S3=${pp['S3']:.{price_decimals}f}\n"

        # === 9. K线形态 ===
        if indicators.get('pattern') and indicators['pattern'] != '无明显形态':
            analysis += f"\n**K线形态**: {indicators['pattern']}\n"
            
        return analysis

    def get_prompt_header(self) -> str:
        """
        获取通用的prompt头部，即系统指令
        :return: 系统指令字符串
        """
        return get_system_prompt()
    
    def generate_trading_prompt(self, 
                                instId: str = 'BTC-USDT',
                                prediction_window: str = "10-30分钟",
                                include_header: bool = True) -> str:
        """
        生成完整的交易分析提示词（优化版本 - 使用并行处理）
        :param instId: 产品ID
        :param prediction_window: 预测时间窗口
        :param include_header: 是否包含通用的系统指令头
        :return: 完整的LLM提示词或仅市场分析部分
        """
        if self.collector.verbose:
            print(f"正在收集 {instId} 的市场数据...")
        start_time = time.time()
        
        # 导入配置
        from config import DATA_CONFIG, INDICATOR_CONFIG

        # 获取交易精度
        precision = self.precision_manager.get_precision(instId)
        tick_sz = precision['tickSz']
        
        def get_decimals(value):
            value_decimal = Decimal(str(value))
            return -value_decimal.normalize().as_tuple().exponent
            
        price_decimals = get_decimals(tick_sz)
        
        # 并行获取所有数据
        futures = {}
        
        # 提交所有API请求到线程池
        futures['ticker'] = self.executor.submit(self.collector.get_ticker, instId)
        futures['candles_30m'] = self.executor.submit(
            self.collector.get_candles_batch, instId, '30m', DATA_CONFIG.get('candles_30m_total', 250), None
        )
        futures['candles_5m'] = self.executor.submit(
            self.collector.get_candles, instId, '5m', DATA_CONFIG['candles_5m_limit']
        )
        futures['candles_1m'] = self.executor.submit(
            self.collector.get_candles, instId, '1m', DATA_CONFIG['candles_1m_limit']
        )
        futures['orderbook'] = self.executor.submit(
            self.collector.get_orderbook, instId, DATA_CONFIG['orderbook_depth']
        )
        futures['recent_trades'] = self.executor.submit(
            self.collector.get_recent_trades, instId, DATA_CONFIG['recent_trades_limit']
        )
        
        # 对于合约，获取额外数据
        if 'USDT' in instId:
            swap_instId = instId.replace('-', '-USDT-') if 'SWAP' not in instId else instId
            swap_instId = swap_instId.replace('USDT-USDT', 'USDT') + '-SWAP' if 'SWAP' not in swap_instId else swap_instId
            
            futures['funding_rate'] = self.executor.submit(
                self.collector.get_funding_rate, swap_instId
            )
            futures['open_interest'] = self.executor.submit(
                self.collector.get_open_interest, swap_instId
            )
        
        # 等待并获取结果
        ticker = futures['ticker'].result()
        if not ticker:
            return "无法获取市场数据"
        
        candles_30m = futures['candles_30m'].result()
        candles_5m = futures['candles_5m'].result()
        candles_1m = futures['candles_1m'].result()
        
        data_fetch_time = time.time() - start_time
        if self.collector.verbose:
            print(f"  数据获取完成，耗时 {data_fetch_time:.2f}秒")
        
        # 并行计算技术指标
        calc_start = time.time()
        indicator_futures = {
            '30m': self.executor.submit(self.collector.calculate_indicators_for_candles, candles_30m),
            '5m': self.executor.submit(self.collector.calculate_indicators_for_candles, candles_5m),
            '1m': self.executor.submit(self.collector.calculate_indicators_for_candles, candles_1m)
        }
        
        indicators_30m = indicator_futures['30m'].result()
        indicators_5m = indicator_futures['5m'].result()
        indicators_1m = indicator_futures['1m'].result()
        
        calc_time = time.time() - calc_start
        if self.collector.verbose:
            print(f"  指标计算完成，耗时 {calc_time:.2f}秒")
        
        current_price = ticker['last']
        current_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        
        # 获取其他数据
        orderbook = futures['orderbook'].result()
        recent_trades = futures['recent_trades'].result()
        
        funding_rate = None
        open_interest = None
        if 'USDT' in instId and 'funding_rate' in futures:
            funding_rate = futures['funding_rate'].result()
            open_interest = futures['open_interest'].result()
        
        # 分析市场情绪
        sentiment = self.analyze_market_sentiment(orderbook, funding_rate, open_interest)
        
        # 生成市场数据部分
        market_analysis = f"""
[当前状态]
资产: {instId}
当前时间: {current_time}
当前价格: ${current_price:,.{price_decimals}f}
24小时最高: ${float(ticker['high_24h']):,.{price_decimals}f}
24小时最低: ${float(ticker['low_24h']):,.{price_decimals}f}
24小时成交量: {float(ticker['volume_24h']):,.2f} {instId.split('-')[0]}
买一价/卖一价: ${float(ticker['bid']):,.{price_decimals}f} / ${float(ticker['ask']):,.{price_decimals}f}

[交易精度要求]
{self.format_trading_precision(instId, current_price)}
"""
        
        # 添加30分钟指标
        market_analysis += self._format_indicator_section(
            f"[宏观趋势 - 30分钟K线 (过去{DATA_CONFIG.get('candles_30m_limit', 100) * 30 // 60}小时)]",
            candles_30m, indicators_30m, DATA_CONFIG, INDICATOR_CONFIG, current_price, price_decimals
        )

        # 添加5分钟指标
        market_analysis += self._format_indicator_section(
            f"[中观趋势 - 5分钟K线 (过去{DATA_CONFIG.get('candles_5m_limit', 100)*5//60}小时)]",
            candles_5m, indicators_5m, DATA_CONFIG, INDICATOR_CONFIG, current_price, price_decimals
        )

        # 添加1分钟指标
        market_analysis += self._format_indicator_section(
            f"[微观动量 - 1分钟K线 (过去{DATA_CONFIG['candles_1m_limit']}分钟)]",
            candles_1m, indicators_1m, DATA_CONFIG, INDICATOR_CONFIG, current_price, price_decimals
        )

        # 市场状态与风险分析
        market_analysis += f"\n[!! 市场状态与风险分析 (5分钟周期) !!]\n"
        
        # 1. 波动率评估 (ATR)
        market_analysis += "1.  **波动率评估 (ATR):**\n"
        if indicators_5m.get('atr_14'):
            atr_5m = indicators_5m['atr_14']
            atr_pct = (atr_5m / current_price) * 100
            market_analysis += f"    - 5分钟ATR: ${atr_5m:.{price_decimals}f} ({atr_pct:.2f}%)\n"
            if atr_pct > 1.0:
                market_analysis += f"    - [!] **高波动率警告**: 当前ATR占价格的{atr_pct:.2f}%，市场波动剧烈，交易风险较高\n"
            elif atr_pct < 0.3:
                market_analysis += f"    - 低波动率: 当前ATR占价格的{atr_pct:.2f}%，市场较为平静\n"
            else:
                market_analysis += f"    - 正常波动率: 当前ATR占价格的{atr_pct:.2f}%，市场波动适中\n"

        # 2. 震荡指标 (Stochastic)
        market_analysis += "2.  **震荡指标 (Stochastic):**\n"
        if indicators_5m.get('stoch_k') and indicators_5m.get('stoch_d'):
            stoch_k = indicators_5m['stoch_k']
            stoch_d = indicators_5m['stoch_d']
            # stoch_k 和 stoch_d 可能是列表，取最后一个值
            if isinstance(stoch_k, list):
                stoch_k = stoch_k[-1] if stoch_k else 0
            if isinstance(stoch_d, list):
                stoch_d = stoch_d[-1] if stoch_d else 0
            market_analysis += f"    - %K: {stoch_k:.2f}, %D: {stoch_d:.2f}\n"
            if stoch_k > 80 and stoch_d > 80:
                market_analysis += "    - [!] **超买区域**: 指标处于超买状态，可能出现回调\n"
            elif stoch_k < 20 and stoch_d < 20:
                market_analysis += "    - [!] **超卖区域**: 指标处于超卖状态，可能出现反弹\n"

        # 3. K线形态分析 (最近3根)
        market_analysis += "3.  **K线形态分析 (最近3根):**\n"
        if len(candles_5m) >= 3:
            recent_3 = candles_5m[-3:]
            for i, c in enumerate(recent_3):
                body_pct = abs(c['close'] - c['open']) / c['open'] * 100
                direction = "阳线[UP]" if c['close'] > c['open'] else "阴线[DOWN]"
                upper_shadow = c['high'] - max(c['close'], c['open'])
                lower_shadow = min(c['close'], c['open']) - c['low']
                body_size = abs(c['close'] - c['open'])
                
                shadow_info = ""
                if upper_shadow > body_size * 2:
                    shadow_info = ", 长上影线"
                elif lower_shadow > body_size * 2:
                    shadow_info = ", 长下影线"
                    
                market_analysis += f"    - T-{2-i}: {direction} 实体{body_pct:.2f}%{shadow_info}\n"

        # 添加市场深度与情绪
        market_analysis += f"\n[市场深度与情绪]\n"
        if orderbook:
            market_analysis += self.format_orderbook(orderbook, price_decimals)
            total_bid = sum([bid[1] for bid in orderbook['bids'][:5]])
            total_ask = sum([ask[1] for ask in orderbook['asks'][:5]])
            market_analysis += f"\n  买卖压力比: {total_bid/total_ask:.2f} ({'买盘强势' if total_bid > total_ask else '卖盘强势'})\n"
        
        # 添加合约特有数据
        if funding_rate and 'funding_rate' in funding_rate:
            market_analysis += f"\n[合约数据]\n资金费率: {funding_rate['funding_rate']*100:.4f}%\n"
        
        if open_interest and 'open_interest_coin' in open_interest:
            market_analysis += f"持仓量: {open_interest['open_interest_coin']:,.2f} {instId.split('-')[0]}\n"
        
        # 添加最近成交分析
        if recent_trades:
            buy_volume = sum([t['size'] for t in recent_trades if t['side'] == 'buy'])
            sell_volume = sum([t['size'] for t in recent_trades if t['side'] == 'sell'])
            total_volume = buy_volume + sell_volume
            
            if total_volume > 0:
                buy_ratio = buy_volume / total_volume
                market_analysis += f"\n[最近{len(recent_trades)}笔成交]\n"
                market_analysis += f"主动买入: {buy_volume:.2f} ({buy_ratio*100:.1f}%)\n"
                market_analysis += f"主动卖出: {sell_volume:.2f} ({(1-buy_ratio)*100:.1f}%)\n"
                
                if buy_ratio > 0.6:
                    market_analysis += "[买盘占优]\n"
                elif buy_ratio < 0.4:
                    market_analysis += "[卖盘占优]\n"
                else:
                    market_analysis += "[买卖均衡]\n"
        
        if self.collector.verbose:
            total_time = time.time() - start_time
            print(f"  总耗时: {total_time:.2f}秒")
        
        # 根据参数决定是否包含头部
        if include_header:
            return self.get_prompt_header() + "\n\n" + market_analysis
        else:
            return market_analysis
    
    def generate_multiple_prompts(self, inst_ids: List[str]) -> Dict[str, str]:
        """
        并行生成多个交易对的提示词
        :param inst_ids: 交易对ID列表
        :return: {instId: prompt} 的字典
        """
        print(f"\n并行生成 {len(inst_ids)} 个交易对的提示词...")
        
        start_time = time.time()
        
        # 并行生成所有prompts
        futures = {}
        for inst_id in inst_ids:
            futures[inst_id] = self.executor.submit(
                self.generate_trading_prompt,
                instId=inst_id,
                include_header=False
            )
        
        # 收集结果
        results = {}
        for inst_id, future in futures.items():
            try:
                results[inst_id] = future.result()
            except Exception as e:
                if self.collector.verbose:
                    print(f"  [ERROR] {inst_id} 生成失败: {e}")
                results[inst_id] = f"生成失败: {e}"
        
        total_time = time.time() - start_time
        print(f"  批量生成完成，总耗时 {total_time:.2f}秒 (平均 {total_time/len(inst_ids):.2f}秒/个)")
        
        return results
    
    def save_prompt_to_file(self, prompt: str, filename: str = None):
        """
        保存提示词到文件
        :param prompt: 提示词内容
        :param filename: 文件名,默认使用时间戳
        """
        if filename is None:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"cache/llm_input_raw_{timestamp}.txt"
        
        with open(filename, 'w', encoding='utf-8') as f:
            f.write(prompt)
        
        print(f"\n提示词已保存到: {filename}")
    
    def format_market_analysis_from_data(self, pair_data: Dict) -> str:
        """
        从已获取的市场数据生成格式化的市场分析文本（避免重复获取数据）
        :param pair_data: 由 get_data_for_llm 返回的完整市场数据
        :return: 格式化的市场分析字符串
        """
        instId = pair_data.get('instId', 'UNKNOWN')
        
        if pair_data.get('status') != 'success':
            return f"{instId}: {pair_data.get('message', '数据采集失败')}"
        
        # 导入配置
        from config import DATA_CONFIG, INDICATOR_CONFIG
        
        # 获取精度信息
        precision = self.precision_manager.get_precision(instId)
        tick_sz = precision['tickSz']
        
        def get_decimals(value):
            value_decimal = Decimal(str(value))
            return -value_decimal.normalize().as_tuple().exponent
        
        price_decimals = get_decimals(tick_sz)
        current_price = pair_data.get('current_price', 0)
        current_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        
        # 获取市场数据
        market_data_30m = pair_data.get('market_data', {}).get('30m', {})
        market_data_5m = pair_data.get('market_data', {}).get('5m', {})
        market_data_1m = pair_data.get('market_data', {}).get('1m', {})
        
        candles_30m = market_data_30m.get('candles', [])
        candles_5m = market_data_5m.get('candles', [])
        candles_1m = market_data_1m.get('candles', [])
        
        indicators_30m = market_data_30m.get('indicators', {})
        indicators_5m = market_data_5m.get('indicators', {})
        indicators_1m = market_data_1m.get('indicators', {})
        
        realtime_data = pair_data.get('realtime_data', {})
        orderbook = realtime_data.get('orderbook')
        recent_trades = realtime_data.get('recent_trades')
        
        contract_data = pair_data.get('contract_data', {})
        funding_rate = contract_data.get('funding_rate')
        open_interest = contract_data.get('open_interest')
        
        # 辅助函数：从指标中提取最新值
        def get_latest_value(indicator_data):
            """从指标数据中提取最新值"""
            if isinstance(indicator_data, list) and indicator_data:
                return indicator_data[-1]
            elif isinstance(indicator_data, (int, float)):
                return indicator_data
            return None
        
        # 生成市场分析
        market_analysis = f"""
[当前状态]
资产: {instId}
当前时间: {current_time}
当前价格: ${current_price:,.{price_decimals}f}

[交易精度要求]
{self.format_trading_precision(instId, current_price)}
"""
        
        # 添加30分钟指标（直接使用完整的指标数据）
        market_analysis += self._format_indicator_section(
            f"[宏观趋势 - 30分钟K线 (过去{DATA_CONFIG.get('candles_30m_limit', 100) * 30 // 60}小时)]",
            candles_30m, indicators_30m, DATA_CONFIG, INDICATOR_CONFIG, current_price, price_decimals
        )
        
        # 添加5分钟指标
        market_analysis += self._format_indicator_section(
            f"[中观趋势 - 5分钟K线 (过去{DATA_CONFIG.get('candles_5m_limit', 100)*5//60}小时)]",
            candles_5m, indicators_5m, DATA_CONFIG, INDICATOR_CONFIG, current_price, price_decimals
        )
        
        # 添加1分钟指标
        market_analysis += self._format_indicator_section(
            f"[微观动量 - 1分钟K线 (过去{DATA_CONFIG['candles_1m_limit']}分钟)]",
            candles_1m, indicators_1m, DATA_CONFIG, INDICATOR_CONFIG, current_price, price_decimals
        )
        
        # 市场状态与风险分析
        market_analysis += f"\n[!! 市场状态与风险分析 (5分钟周期) !!]\n"
        
        # 1. 波动率评估 (ATR)
        market_analysis += "1.  **波动率评估 (ATR):**\n"
        atr_14_data = indicators_5m.get('atr_14')
        if atr_14_data:
            atr_5m = get_latest_value(atr_14_data)
            if atr_5m:
                atr_pct = (atr_5m / current_price) * 100
                market_analysis += f"    - 5分钟ATR: ${atr_5m:.{price_decimals}f} ({atr_pct:.2f}%)\n"
                if atr_pct > 1.0:
                    market_analysis += f"    - [!] **高波动率警告**: 当前ATR占价格的{atr_pct:.2f}%，市场波动剧烈，交易风险较高\n"
                elif atr_pct < 0.3:
                    market_analysis += f"    - 低波动率: 当前ATR占价格的{atr_pct:.2f}%，市场较为平静\n"
                else:
                    market_analysis += f"    - 正常波动率: 当前ATR占价格的{atr_pct:.2f}%，市场波动适中\n"
        
        # 2. 震荡指标 (Stochastic)
        market_analysis += "2.  **震荡指标 (Stochastic):**\n"
        stoch_k_data = indicators_5m.get('stoch_k')
        stoch_d_data = indicators_5m.get('stoch_d')
        if stoch_k_data and stoch_d_data:
            stoch_k = get_latest_value(stoch_k_data)
            stoch_d = get_latest_value(stoch_d_data)
            if stoch_k and stoch_d:
                market_analysis += f"    - %K: {stoch_k:.2f}, %D: {stoch_d:.2f}\n"
                if stoch_k > 80 and stoch_d > 80:
                    market_analysis += "    - [!] **超买区域**: 指标处于超买状态，可能出现回调\n"
                elif stoch_k < 20 and stoch_d < 20:
                    market_analysis += "    - [!] **超卖区域**: 指标处于超卖状态，可能出现反弹\n"
        
        # 3. K线形态分析 (最近3根)
        market_analysis += "3.  **K线形态分析 (最近3根):**\n"
        if len(candles_5m) >= 3:
            recent_3 = candles_5m[-3:]
            for i, c in enumerate(recent_3):
                body_pct = abs(c['close'] - c['open']) / c['open'] * 100
                direction = "阳线[UP]" if c['close'] > c['open'] else "阴线[DOWN]"
                upper_shadow = c['high'] - max(c['close'], c['open'])
                lower_shadow = min(c['close'], c['open']) - c['low']
                body_size = abs(c['close'] - c['open'])
                
                shadow_info = ""
                if upper_shadow > body_size * 2:
                    shadow_info = ", 长上影线"
                elif lower_shadow > body_size * 2:
                    shadow_info = ", 长下影线"
                
                market_analysis += f"    - T-{2-i}: {direction} 实体{body_pct:.2f}%{shadow_info}\n"
        
        # 添加市场深度与情绪
        market_analysis += f"\n[市场深度与情绪]\n"
        if orderbook:
            market_analysis += self.format_orderbook(orderbook, price_decimals)
            total_bid = sum([bid[1] for bid in orderbook['bids'][:5]])
            total_ask = sum([ask[1] for ask in orderbook['asks'][:5]])
            market_analysis += f"\n  买卖压力比: {total_bid/total_ask:.2f} ({'买盘强势' if total_bid > total_ask else '卖盘强势'})\n"
        
        # 添加合约特有数据
        if funding_rate and 'funding_rate' in funding_rate:
            market_analysis += f"\n[合约数据]\n资金费率: {funding_rate['funding_rate']*100:.4f}%\n"
        
        if open_interest and 'open_interest_coin' in open_interest:
            market_analysis += f"持仓量: {open_interest['open_interest_coin']:,.2f} {instId.split('-')[0]}\n"
        
        # 添加最近成交分析
        if recent_trades:
            buy_volume = sum([t['size'] for t in recent_trades if t['side'] == 'buy'])
            sell_volume = sum([t['size'] for t in recent_trades if t['side'] == 'sell'])
            total_volume = buy_volume + sell_volume
            
            if total_volume > 0:
                buy_ratio = buy_volume / total_volume
                market_analysis += f"\n[最近{len(recent_trades)}笔成交]\n"
                market_analysis += f"主动买入: {buy_volume:.2f} ({buy_ratio*100:.1f}%)\n"
                market_analysis += f"主动卖出: {sell_volume:.2f} ({(1-buy_ratio)*100:.1f}%)\n"
                
                if buy_ratio > 0.6:
                    market_analysis += "[买盘占优]\n"
                elif buy_ratio < 0.4:
                    market_analysis += "[卖盘占优]\n"
                else:
                    market_analysis += "[买卖均衡]\n"
        
        return market_analysis
