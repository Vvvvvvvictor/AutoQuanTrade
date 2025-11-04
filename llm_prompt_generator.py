"""
LLM提示词生成器
将市场数据格式化为适合大语言模型分析的结构化提示词
"""
from market_data_collector import MarketDataCollector
from datetime import datetime, timedelta
from typing import Dict, List, Optional
import json
from prompt_template import get_system_prompt
from trading_precision import TradingPrecision


class LLMPromptGenerator:
    """LLM提示词生成器"""
    
    def __init__(self, data_collector: MarketDataCollector, precision_manager: TradingPrecision = None):
        """
        初始化提示词生成器
        :param data_collector: 市场数据收集器实例
        :param precision_manager: 交易精度管理器实例（可选，如果不提供会自动创建）
        """
        self.collector = data_collector
        self.precision_manager = precision_manager or TradingPrecision(data_collector)
    
    def format_candles_for_display(self, candles: List[Dict], num_candles: int = 6) -> str:
        """
        格式化K线数据用于显示
        :param candles: K线数据列表
        :param num_candles: 显示的K线数量
        :return: 格式化的字符串
        """
        if not candles:
            return "无数据"
        
        recent_candles = candles[-num_candles:] if len(candles) > num_candles else candles
        output = []
        
        for i, candle in enumerate(recent_candles):
            idx = len(recent_candles) - i - 1
            line = (f"- T-{idx}: O:${candle['open']:.2f} H:${candle['high']:.2f} "
                   f"L:${candle['low']:.2f} C:${candle['close']:.2f} V:{candle['volume']:.2f} BTC")
            output.append(line)
        
        return "\n".join(output)
    
    def format_orderbook(self, orderbook: Dict, depth: int = 3) -> str:
        """
        格式化订单簿数据
        :param orderbook: 订单簿数据
        :param depth: 显示深度
        :return: 格式化的字符串
        """
        if not orderbook:
            return "无订单簿数据"
        
        bids_str = ", ".join([f"[{bid[1]:.2f} BTC @ ${bid[0]:.2f}]" 
                             for bid in orderbook['bids'][:depth]])
        asks_str = ", ".join([f"[{ask[1]:.2f} BTC @ ${ask[0]:.2f}]" 
                             for ask in orderbook['asks'][:depth]])
        
        return f"  Bids(买): {bids_str}\n  Asks(卖): {asks_str}"
    
    def format_trading_precision(self, instId: str) -> str:
        """
        格式化交易精度信息
        :param instId: 交易对ID
        :return: 格式化的精度信息字符串
        """
        precision = self.precision_manager.get_precision(instId)
        
        tick_sz = precision['tickSz']
        lot_sz = precision['lotSz']
        min_sz = precision['minSz']
        
        # 计算小数位数
        def get_decimals(value):
            if value >= 1:
                return 0
            value_str = f"{value:.18f}".rstrip('0')
            if '.' in value_str:
                return len(value_str.split('.')[1])
            return 0
        
        price_decimals = get_decimals(tick_sz)
        size_decimals = get_decimals(lot_sz)
        
        # 计算最小交易金额
        min_notional = 10.0  # OKX的最小交易金额通常是10 USDT
        
        info = f"""价格精度(tickSz): {tick_sz} (小数位: {price_decimals}位)
数量精度(lotSz): {lot_sz} (小数位: {size_decimals}位)
最小下单量(minSz): {min_sz}
最小交易金额: ${min_notional} USDT
注意: 价格和数量必须符合精度要求，订单总价值不能低于${min_notional} USDT"""
        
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
                sentiment['orderbook_pressure'] = "买盘明显强于卖盘"
            elif total_ask_volume > total_bid_volume * 1.2:
                sentiment['orderbook_pressure'] = "卖盘明显强于买盘"
            else:
                sentiment['orderbook_pressure'] = "买卖盘相对平衡"
            
            spread = orderbook['asks'][0][0] - orderbook['bids'][0][0]
            sentiment['spread'] = spread
            
            if spread < 1:
                sentiment['liquidity'] = "流动性极好"
            elif spread < 5:
                sentiment['liquidity'] = "流动性良好"
            else:
                sentiment['liquidity'] = "流动性一般"
        
        # 资金费率分析
        if funding_rate:
            rate = funding_rate['funding_rate'] * 100
            if rate > 0.01:
                sentiment['funding_sentiment'] = "多头情绪积极(费率较高)"
            elif rate < -0.01:
                sentiment['funding_sentiment'] = "空头情绪占优(负费率)"
            else:
                sentiment['funding_sentiment'] = "多空相对平衡"
        
        # 持仓量分析
        if open_interest:
            sentiment['open_interest'] = "数据可用"
        
        return sentiment
    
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
        生成完整的交易分析提示词
        :param instId: 产品ID
        :param prediction_window: 预测时间窗口
        :param include_header: 是否包含通用的系统指令头
        :return: 完整的LLM提示词或仅市场分析部分
        """
        print(f"正在收集 {instId} 的市场数据...")
        
        # 导入配置
        from config import DATA_CONFIG, INDICATOR_CONFIG
        
        # 获取当前行情
        ticker = self.collector.get_ticker(instId)
        if not ticker:
            return "无法获取市场数据"
        
        current_price = ticker['last']
        current_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        
        # 获取多时间框架K线数据(使用配置文件中的数量)
        print("获取1小时K线数据(批量获取以确保指标计算准确)...")
        candles_1h = self.collector.get_candles_batch(instId, '1H', total_limit=DATA_CONFIG.get('candles_1h_total', 250))
        print(f"  获取了 {len(candles_1h)} 根1小时K线")
        
        print("获取15分钟K线数据...")
        candles_15m = self.collector.get_candles(instId, '15m', limit=DATA_CONFIG['candles_15m_limit'])
        
        print("获取1分钟K线数据...")
        candles_1m = self.collector.get_candles(instId, '1m', limit=DATA_CONFIG['candles_1m_limit'])
        
        print("计算技术指标...")
        indicators_1h = self.collector.calculate_indicators_for_candles(candles_1h)
        indicators_15m = self.collector.calculate_indicators_for_candles(candles_15m)
        indicators_1m = self.collector.calculate_indicators_for_candles(candles_1m)
        
        # 获取市场深度
        print("获取市场深度数据...")
        orderbook = self.collector.get_orderbook(instId, depth=DATA_CONFIG['orderbook_depth'])
        
        # 获取最近成交
        recent_trades = self.collector.get_recent_trades(instId, limit=DATA_CONFIG['recent_trades_limit'])
        
        # 对于合约,获取额外数据
        swap_instId = instId.replace('-', '-USDT-') if 'SWAP' not in instId else instId
        swap_instId = swap_instId.replace('USDT-USDT', 'USDT') + '-SWAP' if 'SWAP' not in swap_instId else swap_instId
        
        funding_rate = None
        open_interest = None
        
        if 'USDT' in instId:
            print("获取合约市场数据...")
            try:
                funding_rate = self.collector.get_funding_rate(swap_instId)
            except Exception as e:
                print(f"  获取资金费率失败: {e}")
            
            try:
                open_interest = self.collector.get_open_interest(swap_instId)
            except Exception as e:
                print(f"  获取持仓量失败: {e}")
        
        # 分析市场情绪
        sentiment = self.analyze_market_sentiment(orderbook, funding_rate, open_interest)
        
        # 生成市场数据部分
        market_analysis = f"""
[当前状态]
资产: {instId}
当前时间: {current_time}
当前价格: ${current_price:,.2f}
24小时最高: ${ticker['high_24h']:,.2f}
24小时最低: ${ticker['low_24h']:,.2f}
24小时成交量: {ticker['volume_24h']:,.2f} {instId.split('-')[0]}
买一价/卖一价: ${ticker['bid']:,.2f} / ${ticker['ask']:,.2f}

[交易精度要求]
{self.format_trading_precision(instId)}

[宏观趋势 - 1小时K线 (过去{DATA_CONFIG['candles_1h_limit']}H)]
"""
        
        # 添加1小时指标
        if len(candles_1h) >= DATA_CONFIG['display_candles_1h']:
            market_analysis += f"最近{DATA_CONFIG['display_candles_1h']}根1小时K线:\n"
            market_analysis += self.format_candles_for_display(candles_1h, DATA_CONFIG['display_candles_1h'])
            market_analysis += "\n"

        # 均线系统
        ema_periods = INDICATOR_CONFIG.get('ema_periods', [12, 26, 50])
        ema_values = {p: indicators_1h.get(f'ema_{p}') for p in ema_periods}
        
        ema_str = []
        for p, v in ema_values.items():
            if v:
                ema_str.append(f"EMA-{p}: ${v:.2f}")
        market_analysis += ", ".join(ema_str) + "\n"

        # 判断趋势
        if all(ema_values.values()):
            sorted_emas = sorted(ema_values.values(), reverse=True)
            current_emas = [ema_values[p] for p in ema_periods]
            if current_emas == sorted_emas:
                trend = "多头排列 (看涨)"
            elif current_emas == sorted(ema_values.values()):
                trend = "空头排列 (看跌)"
            else:
                trend = "震荡或趋势不明"
            market_analysis += f"趋势判断: {trend}\n"
        
        # RSI
        if indicators_1h.get('rsi_14'):
            rsi_1h = indicators_1h['rsi_14']
            rsi_status = "超买(>70)" if rsi_1h > 70 else "超卖(<30)" if rsi_1h < 30 else "中性"
            market_analysis += f"RSI(14): {rsi_1h:.1f} ({rsi_status})\n"
        
        # MACD
        if indicators_1h.get('macd_line') and indicators_1h.get('macd_signal'):
            macd_cross = "金叉(看涨)" if indicators_1h['macd_line'] > indicators_1h['macd_signal'] else "死叉(看跌)"
            market_analysis += f"MACD: {macd_cross}, 柱状图={indicators_1h.get('macd_histogram', 0):.2f}\n"
        
        # 布林带
        if indicators_1h.get('bb_upper') and indicators_1h.get('bb_lower'):
            bb_width = indicators_1h.get('bb_width', 0)
            bb_position = "上轨附近" if current_price > indicators_1h['bb_upper'] else "下轨附近" if current_price < indicators_1h['bb_lower'] else "中轨附近"
            market_analysis += f"布林带: 上=${indicators_1h['bb_upper']:.2f}, 中=${indicators_1h['bb_middle']:.2f}, 下=${indicators_1h['bb_lower']:.2f} (位置: {bb_position}, 带宽: {bb_width:.2%})\n"
        
        # K线形态
        if indicators_1h.get('pattern'):
            market_analysis += f"K线形态: {indicators_1h['pattern']}\n"
        
        # ADX
        if indicators_1h.get('adx'):
            adx_1h = indicators_1h['adx']
            adx_status = "趋势强劲(>25)" if adx_1h > 25 else "趋势较弱或盘整"
            market_analysis += f"ADX(14): {adx_1h:.1f} ({adx_status}), +DI: {indicators_1h.get('plus_di', 0):.1f}, -DI: {indicators_1h.get('minus_di', 0):.1f}\n"

        # ATR
        if indicators_1h.get('atr_14'):
            atr_pct = (indicators_1h['atr_14'] / current_price) * 100
            market_analysis += f"ATR(14): ${indicators_1h['atr_14']:.2f} ({atr_pct:.2f}%)\n"

        # Stochastic Oscillator
        if indicators_1h.get('stoch_k'):
            stoch_k = indicators_1h['stoch_k']
            stoch_d = indicators_1h['stoch_d']
            stoch_status = "超买(>80)" if stoch_k > 80 else "超卖(<20)" if stoch_k < 20 else "中性"
            market_analysis += f"随机指标(Stoch): %K={stoch_k:.1f}, %D={stoch_d:.1f} ({stoch_status})\n"

        # K线形态
        if indicators_1h.get('pattern') and indicators_1h['pattern'] != '无明显形态':
            market_analysis += f"K线形态: {indicators_1h['pattern']}\n"
        
        # 添加15分钟K线详情
        market_analysis += f"\n[中观趋势 - 15分钟K线 (过去{DATA_CONFIG['candles_15m_limit']*15//60}小时)]\n"
        if len(candles_15m) >= DATA_CONFIG['display_candles_15m']:
            latest = candles_15m[-1]
            prev = candles_15m[-2]
            
            change_pct = ((latest['close'] - prev['close']) / prev['close']) * 100
            if latest['close'] > prev['close']:
                description = f"价格从 ${prev['close']:.2f} 上涨至 ${latest['close']:.2f} (+{change_pct:.2f}%)"
            else:
                description = f"价格从 ${prev['close']:.2f} 下跌至 ${latest['close']:.2f} ({change_pct:.2f}%)"
            
            market_analysis += f"最新变化: {description}\n"
            
            # 计算近期成交量变化
            recent_volumes = [c['volume'] for c in candles_15m[-10:]]
            avg_volume = sum(recent_volumes) / len(recent_volumes)
            latest_volume = candles_15m[-1]['volume']
            volume_change = "放量" if latest_volume > avg_volume * 1.2 else "缩量" if latest_volume < avg_volume * 0.8 else "平量"
            market_analysis += f"成交量状态: {volume_change} (当前: {latest_volume:.2f}, 平均: {avg_volume:.2f})\n"
            
            market_analysis += f"最近{DATA_CONFIG['display_candles_15m']}根15分钟K线 (T=当前, T-1=上一根):\n"
            market_analysis += self.format_candles_for_display(candles_15m, DATA_CONFIG['display_candles_15m'])
            market_analysis += "\n"
        
        # 添加1分钟K线详情
        market_analysis += f"\n[微观动量 - 1分钟K线 (过去{DATA_CONFIG['candles_1m_limit']}分钟)]\n"
        if len(candles_1m) >= DATA_CONFIG['display_candles_1m']:
            # 分析最近几分钟的价格动量
            recent_closes = [c['close'] for c in candles_1m[-10:]]
            momentum = "上涨" if recent_closes[-1] > recent_closes[0] else "下跌"
            momentum_strength = abs(recent_closes[-1] - recent_closes[0]) / recent_closes[0] * 100
            
            market_analysis += f"近期动量: {momentum}, 变化幅度: {momentum_strength:.2f}%\n"
            
            # ADX for 1m
            if indicators_1m.get('adx'):
                adx_1m = indicators_1m['adx']
                adx_status = "趋势强劲" if adx_1m > 25 else "趋势较弱或盘整"
                market_analysis += f"ADX(14): {adx_1m:.1f} ({adx_status})\n"

        # 添加技术指标
        market_analysis += f"\n[关键指标 (15分钟周期)]\n"
        
        # 均线系统
        if indicators_15m.get('ema_12') and indicators_15m.get('ema_26'):
            ema_str_15m = []
            for p in ema_periods:
                if indicators_15m.get(f'ema_{p}'):
                    ema_str_15m.append(f"EMA-{p}: ${indicators_15m[f'ema_{p}']:.2f}")
            market_analysis += ", ".join(ema_str_15m) + "\n"
            # 判断短期趋势
            ema_trend = "短期上升" if indicators_15m['ema_12'] > indicators_15m['ema_26'] else "短期下降"
            market_analysis += f"EMA(12/26): ${indicators_15m['ema_12']:.2f} / ${indicators_15m['ema_26']:.2f} ({ema_trend})\n"
        
        # RSI
        if indicators_15m.get('rsi_14'):
            rsi = indicators_15m['rsi_14']
            if rsi > 70:
                rsi_status = "超买(>70), 可能回调"
            elif rsi < 30:
                rsi_status = "超卖(<30), 可能反弹"
            elif rsi > 60:
                rsi_status = "偏强(60-70)"
            elif rsi < 40:
                rsi_status = "偏弱(30-40)"
            else:
                rsi_status = "中性(40-60)"
            market_analysis += f"RSI(14): {rsi:.1f} ({rsi_status})\n"
        
        # MACD
        if indicators_15m.get('macd_histogram'):
            macd_line = indicators_15m.get('macd_line', 0)
            macd_signal = indicators_15m.get('macd_signal', 0)
            macd_hist = indicators_15m['macd_histogram']
            
            if macd_line > macd_signal and macd_hist > 0:
                macd_status = "金叉且柱状图为正, 强势看涨"
            elif macd_line < macd_signal and macd_hist < 0:
                macd_status = "死叉且柱状图为负, 强势看跌"
            elif macd_hist > 0:
                macd_status = "柱状图为正, 倾向看涨"
            else:
                macd_status = "柱状图为负, 倾向看跌"
            
            market_analysis += f"MACD: 线={macd_line:.2f}, 信号={macd_signal:.2f}, 柱={macd_hist:.2f} ({macd_status})\n"
        
        # 布林带
        if indicators_15m.get('bb_upper'):
            bb_upper = indicators_15m['bb_upper']
            bb_middle = indicators_15m['bb_middle']
            bb_lower = indicators_15m['bb_lower']
            bb_width = bb_upper - bb_lower
            
            if current_price >= bb_upper:
                bb_position = "价格突破上轨, 强势但可能过热"
            elif current_price <= bb_lower:
                bb_position = "价格跌破下轨, 弱势但可能超跌"
            elif current_price > bb_middle:
                distance = (current_price - bb_middle) / (bb_upper - bb_middle) * 100
                bb_position = f"价格在中轨上方 ({distance:.0f}%接近上轨)"
            else:
                distance = (bb_middle - current_price) / (bb_middle - bb_lower) * 100
                bb_position = f"价格在中轨下方 ({distance:.0f}%接近下轨)"
            
            market_analysis += f"布林带: 上=${bb_upper:.2f}, 中=${bb_middle:.2f}, 下=${bb_lower:.2f} ({bb_position})\n"
            market_analysis += f"带宽: ${bb_width:.2f} (波动性{'扩大' if bb_width > current_price * 0.03 else '收窄'})\n"
        
        # ATR
        if indicators_15m.get('atr_14'):
            atr = indicators_15m['atr_14']
            atr_pct = (atr / current_price) * 100
            if atr_pct > 2:
                volatility = "高波动"
            elif atr_pct > 1:
                volatility = "中等波动"
            else:
                volatility = "低波动"
            market_analysis += f"ATR(14): ${atr:.2f} ({atr_pct:.2f}%, {volatility})\n"
            
        # ADX
        if indicators_15m.get('adx'):
            adx_15m = indicators_15m['adx']
            adx_status = "趋势强劲(>25)" if adx_15m > 25 else "趋势较弱或盘整"
            market_analysis += f"ADX(14): {adx_15m:.1f} ({adx_status}), +DI: {indicators_15m.get('plus_di', 0):.1f}, -DI: {indicators_15m.get('minus_di', 0):.1f}\n"

        # Stochastic Oscillator
        if indicators_15m.get('stoch_k'):
            stoch_k = indicators_15m['stoch_k']
            stoch_d = indicators_15m['stoch_d']
            stoch_status = "超买(>80)" if stoch_k > 80 else "超卖(<20)" if stoch_k < 20 else "中性"
            market_analysis += f"随机指标(Stoch): %K={stoch_k:.1f}, %D={stoch_d:.1f} ({stoch_status})\n"

        # K线形态
        if indicators_15m.get('pattern') and indicators_15m['pattern'] != '无明显形态':
            market_analysis += f"K线形态: {indicators_15m['pattern']}\n"
        
        # 添加1分钟K线详情
        market_analysis += f"\n[微观动量 - 1分钟K线 (过去{DATA_CONFIG['candles_1m_limit']}分钟)]\n"
        if len(candles_1m) >= DATA_CONFIG['display_candles_1m']:
            market_analysis += f"最近{DATA_CONFIG['display_candles_1m']}根1分钟K线:\n"
            market_analysis += self.format_candles_for_display(candles_1m, DATA_CONFIG['display_candles_1m'])
            market_analysis += "\n"

        # 添加1分钟指标
        market_analysis += f"\n[关键指标 (1分钟周期)]\n"
        
        # 均线系统
        ema_str_1m = []
        for p in ema_periods:
            if indicators_1m.get(f'ema_{p}'):
                ema_str_1m.append(f"EMA-{p}: ${indicators_1m[f'ema_{p}']:.2f}")
        market_analysis += ", ".join(ema_str_1m) + "\n"
        
        # RSI
        if indicators_1m.get('rsi_14'):
            rsi = indicators_1m['rsi_14']
            rsi_status = "超买(>70)" if rsi > 70 else "超卖(<30)" if rsi < 30 else "中性"
            market_analysis += f"RSI(14): {rsi:.1f} ({rsi_status})\n"
        
        # MACD
        if indicators_1m.get('macd_histogram'):
            macd_line = indicators_1m.get('macd_line', 0)
            macd_signal = indicators_1m.get('macd_signal', 0)
            macd_hist = indicators_1m['macd_histogram']
            macd_status = "金叉看涨" if macd_line > macd_signal else "死叉看跌"
            market_analysis += f"MACD: {macd_status}, 柱={macd_hist:.2f}\n"
        
        # 布林带
        if indicators_1m.get('bb_upper'):
            bb_width = indicators_1m.get('bb_width', 0)
            bb_position = "上轨附近" if current_price > indicators_1m['bb_upper'] else "下轨附近" if current_price < indicators_1m['bb_lower'] else "中轨附近"
            market_analysis += f"布林带: 上=${indicators_1m['bb_upper']:.2f}, 中=${indicators_1m['bb_middle']:.2f}, 下=${indicators_1m['bb_lower']:.2f} (位置: {bb_position}, 带宽: {bb_width:.2%})\n"
        
        # ADX
        if indicators_1m.get('adx'):
            adx_1m = indicators_1m['adx']
            adx_status = "趋势强劲(>25)" if adx_1m > 25 else "趋势较弱或盘整"
            market_analysis += f"ADX(14): {adx_1m:.1f} ({adx_status}), +DI: {indicators_1m.get('plus_di', 0):.1f}, -DI: {indicators_1m.get('minus_di', 0):.1f}\n"

        # Stochastic Oscillator
        if indicators_1m.get('stoch_k'):
            stoch_k = indicators_1m['stoch_k']
            stoch_d = indicators_1m['stoch_d']
            stoch_status = "超买(>80)" if stoch_k > 80 else "超卖(<20)" if stoch_k < 20 else "中性"
            market_analysis += f"随机指标(Stoch): %K={stoch_k:.1f}, %D={stoch_d:.1f} ({stoch_status})\n"

        # K线形态
        if indicators_1m.get('pattern') and indicators_1m['pattern'] != '无明显形态':
            market_analysis += f"K线形态: {indicators_1m['pattern']}\n"

        # 添加市场深度与情绪
        market_analysis += f"\n[市场深度与情绪]\n"
        if orderbook:
            market_analysis += f"L2订单簿 (前3档):\n"
            market_analysis += self.format_orderbook(orderbook, 3)
            market_analysis += f"\n  分析: {sentiment.get('orderbook_pressure', '无')}\n"
            
            if sentiment.get('spread'):
                market_analysis += f"Bid-Ask Spread: ${sentiment['spread']:.2f} ({sentiment.get('liquidity', '流动性未知')})\n"
        
        # 添加合约特有数据
        if funding_rate and 'funding_rate' in funding_rate:
            rate_pct = funding_rate['funding_rate'] * 100
            market_analysis += f"资金费率 (Funding Rate): {rate_pct:+.4f}% ({sentiment.get('funding_sentiment', '')})\n"
        
        if open_interest and 'open_interest' in open_interest:
            market_analysis += f"持仓量 (Open Interest): {open_interest['open_interest']:.0f} 张\n"
        
        # 添加最近成交分析
        if recent_trades:
            buy_volume = sum([t['size'] for t in recent_trades if t['side'] == 'buy'])
            sell_volume = sum([t['size'] for t in recent_trades if t['side'] == 'sell'])
            total_volume = buy_volume + sell_volume
            
            if total_volume > 0:
                buy_ratio = (buy_volume / total_volume) * 100
                sell_ratio = (sell_volume / total_volume) * 100

                
                if buy_volume > sell_volume * 1.5:
                    trade_pressure = "主动买入占绝对优势"
                elif buy_volume > sell_volume * 1.2:
                    trade_pressure = "主动买入占优"
                elif sell_volume > buy_volume * 1.5:
                    trade_pressure = "主动卖出占绝对优势"
                elif sell_volume > buy_volume * 1.2:
                    trade_pressure = "主动卖出占优"
                else:
                    trade_pressure = "买卖相对平衡"
                
                market_analysis += f"\n最近成交分析(过去{len(recent_trades)}笔):\n"
                market_analysis += f"  主动买入: {buy_volume:.4f} ({buy_ratio:.1f}%)\n"
                market_analysis += f"  主动卖出: {sell_volume:.4f} ({sell_ratio:.1f}%)\n"
                market_analysis += f"  市场压力: {trade_pressure}\n"
        
        # 根据参数决定是否包含头部
        if include_header:
            system_prompt = get_system_prompt()
            return f"{system_prompt}\n\n{market_analysis}"
        else:
            return market_analysis.strip()
    
    def save_prompt_to_file(self, prompt: str, filename: str = None):
        """
        保存提示词到文件
        :param prompt: 提示词内容
        :param filename: 文件名,默认使用时间戳
        """
        if filename is None:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"llm_prompt_{timestamp}.txt"
        
        with open(filename, 'w', encoding='utf-8') as f:
            f.write(prompt)
        
        print(f"\n提示词已保存到: {filename}")
