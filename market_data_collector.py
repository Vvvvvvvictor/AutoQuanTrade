"""
市场数据收集器
用于从OKX获取多时间框架的K线数据、市场深度和其他市场信息
支持现货(SPOT)和永续合约(SWAP)
"""
import okx.MarketData as MarketData
import okx.PublicData as PublicData
from datetime import datetime, timedelta
from typing import List, Dict, Optional
import time
from technical_indicators import TechnicalIndicators
from config import DATA_CONFIG, INDICATOR_CONFIG


class MarketDataCollector:
    """市场数据收集器"""
    
    def __init__(self, api_key: str, api_secret_key: str, passphrase: str, flag: str = '0'):
        """
        初始化数据收集器
        :param api_key: API Key
        :param api_secret_key: API Secret Key
        :param passphrase: API Passphrase
        :param flag: '0'代表真实交易, '1'代表模拟盘
        """
        self.api_key = api_key
        self.api_secret_key = api_secret_key
        self.passphrase = passphrase
        self.flag = flag
        
        # 初始化API客户端
        self.market_api = MarketData.MarketAPI(api_key, api_secret_key, passphrase, False, flag)
        self.public_api = PublicData.PublicAPI(api_key, api_secret_key, passphrase, False, flag)
    
    def get_candles(self, instId: str, bar: str, limit: int = 100, before: str = None, after: str = None) -> List[Dict]:
        """
        获取K线数据
        :param instId: 产品ID, e.g., 'BTC-USDT' or 'BTC-USDT-SWAP'
        :param bar: K线周期 '1m', '15m', '1H', '4H', '1D'
        :param limit: 数据条数,最多100
        :param before: 请求此时间戳之前的数据(毫秒)
        :param after: 请求此时间戳之后的数据(毫秒)
        :return: K线数据列表
        """
        # 标准化bar格式
        bar_mapping = {
            '1m': '1m', '3m': '3m', '5m': '5m', '10m': '15m', '15m': '15m', 
            '30m': '30m', '1h': '1H', '1H': '1H', '4h': '4H', '4H': '4H', 
            '1d': '1D', '1D': '1D'
        }
        bar = bar_mapping.get(bar.lower(), bar)
        
        try:
            # 对于合约K线，OKX API需要使用 'get-mark-price-candles'
            # 对于现货K线，使用 'get-candles'
            # 但实测 'get_candlesticks' 接口对现货和合约都有效
            result = self.market_api.get_candlesticks(
                instId=instId,
                bar=bar,
                limit=str(limit),
                before=before,
                after=after
            )
            
            if result['code'] != '0':
                print(f"获取K线数据失败 ({instId}, {bar}): {result['msg']}")
                return []
            
            # 转换数据格式
            candles = []
            for item in result['data']:
                candle = {
                    'timestamp': int(item[0]),
                    'datetime': datetime.fromtimestamp(int(item[0])/1000).strftime('%Y-%m-%d %H:%M:%S'),
                    'open': float(item[1]),
                    'high': float(item[2]),
                    'low': float(item[3]),
                    'close': float(item[4]),
                    'volume': float(item[5]),  # 交易量(币)
                    'volume_usdt': float(item[7]) # 交易量(USDT)
                }
                candles.append(candle)
            
            # OKX返回的数据是从新到旧,需要反转
            candles.reverse()
            return candles
            
        except Exception as e:
            print(f"获取K线数据异常 ({instId}, {bar}): {e}")
            return []
    
    def get_candles_batch(self, instId: str, bar: str, total_limit: int, end_ts: str = None) -> List[Dict]:
        """
        批量获取K线数据（用于获取超过100根的历史数据）
        :param end_ts: 如果提供，则获取该时间点之前的历史数据
        """
        all_candles = []
        batch_size = 100
        
        # 将ISO 8601格式的end_ts转换为毫秒时间戳
        before_ts = None
        if end_ts:
            dt_obj = datetime.fromisoformat(end_ts.replace('Z', '+00:00'))
            before_ts = str(int(dt_obj.timestamp() * 1000))

        retries = 3
        for _ in range(retries):
            try:
                while len(all_candles) < total_limit:
                    remaining = total_limit - len(all_candles)
                    current_limit = min(batch_size, remaining)
                    
                    # 使用 before 参数来获取历史数据
                    candles = self.get_candles(instId, bar, limit=current_limit, before=before_ts)
                    
                    if not candles:
                        break
                    
                    # 避免重复添加
                    new_candles = [c for c in candles if c['timestamp'] not in {ac['timestamp'] for ac in all_candles}]
                    if not new_candles:
                        break

                    all_candles.extend(new_candles)
                    
                    if len(candles) < current_limit:
                        break
                    
                    # 更新 before_ts 为获取到的最旧的一根K线的时间戳
                    before_ts = str(candles[-1]['timestamp'])
                    time.sleep(0.2) # 避免API限流
                
                print(f"   - {bar} K线: 需要{total_limit}根, 实际获取{len(all_candles)}根")
                return sorted(all_candles, key=lambda x: x['timestamp'])

            except Exception as e:
                print(f"   - 批量获取K线失败 ({instId}, {bar}), 正在重试... Error: {e}")
                time.sleep(1)
        
        print(f"   - 批量获取K线失败 ({instId}, {bar})，已达最大重试次数")
        return []

    def get_ticker(self, instId: str) -> Optional[Dict]:
        """
        获取实时行情数据
        """
        try:
            result = self.market_api.get_ticker(instId=instId)
            
            if result['code'] != '0' or not result['data']:
                print(f"获取行情失败 ({instId}): {result['msg']}")
                return None
            
            ticker_data = result['data'][0]
            return {
                'instId': ticker_data['instId'],
                'last': float(ticker_data['last']),
                'bid': float(ticker_data['bidPx']),
                'ask': float(ticker_data['askPx']),
                'high_24h': float(ticker_data.get('high24h', ticker_data['last'])),
                'low_24h': float(ticker_data.get('low24h', ticker_data['last'])),
                'volume_24h': float(ticker_data['vol24h']),
                'timestamp': int(ticker_data['ts'])
            }
            
        except Exception as e:
            print(f"获取行情异常 ({instId}): {e}")
            return None
    
    def get_orderbook(self, instId: str, depth: int = 10) -> Optional[Dict]:
        """
        获取订单簿(市场深度)
        """
        try:
            result = self.market_api.get_orderbook(instId=instId, sz=str(depth))
            
            if result['code'] != '0' or not result['data']:
                print(f"获取订单簿失败 ({instId}): {result['msg']}")
                return None
            
            book_data = result['data'][0]
            return {
                'timestamp': int(book_data['ts']),
                'bids': [[float(bid[0]), float(bid[1])] for bid in book_data['bids']],
                'asks': [[float(ask[0]), float(ask[1])] for ask in book_data['asks']]
            }
            
        except Exception as e:
            print(f"获取订单簿异常 ({instId}): {e}")
            return None
    
    def get_recent_trades(self, instId: str, limit: int = 100) -> List[Dict]:
        """
        获取最近成交记录
        """
        try:
            result = self.market_api.get_trades(instId=instId, limit=str(limit))
            
            if result['code'] != '0':
                print(f"获取成交记录失败 ({instId}): {result['msg']}")
                return []
            
            return [{
                'timestamp': int(trade['ts']),
                'price': float(trade['px']),
                'size': float(trade['sz']),
                'side': trade['side'],
            } for trade in result['data']]
            
        except Exception as e:
            print(f"获取成交记录异常 ({instId}): {e}")
            return []
    
    def get_funding_rate(self, instId: str) -> Optional[Dict]:
        """
        获取资金费率(仅适用于永续合约)
        """
        if 'SWAP' not in instId:
            return None
        try:
            result = self.public_api.get_funding_rate(instId=instId)
            
            if result['code'] != '0' or not result['data']:
                print(f"获取资金费率失败 ({instId}): {result['msg']}")
                return None
            
            funding_data = result['data'][0]
            
            def safe_float(value, default=0.0):
                return float(value) if value else default
            
            return {
                'funding_rate': safe_float(funding_data.get('fundingRate')),
                'next_funding_rate': safe_float(funding_data.get('nextFundingRate')),
                'funding_time': int(funding_data.get('fundingTime', 0)),
            }
            
        except Exception as e:
            print(f"获取资金费率异常 ({instId}): {e}")
            return None
    
    def get_open_interest(self, instId: str) -> Optional[Dict]:
        """
        获取持仓总量(仅适用于合约)
        """
        if 'SWAP' not in instId:
            return None
        try:
            result = self.public_api.get_open_interest(instType='SWAP', instId=instId)
            
            if result['code'] != '0' or not result['data']:
                print(f"获取持仓量失败 ({instId}): {result['msg']}")
                return None
            
            oi_data = result['data'][0]
            return {
                'open_interest_coin': float(oi_data['oiCcy']),
                'timestamp': int(oi_data['ts'])
            }
            
        except Exception as e:
            print(f"获取持仓量异常 ({instId}): {e}")
            return None

    def get_data_for_llm(self, instId: str, end_ts: str = None) -> Dict:
        """
        为LLM准备单个交易对的完整市场数据
        :param instId: 产品ID
        :param end_ts: 历史时间点 (ISO 8601格式)，如果提供，则获取历史数据
        """
        print(f"  - 正在采集 {instId} 的完整市场数据...")
        is_swap = 'SWAP' in instId
        
        # 1. 获取各周期K线
        # 注意：对于历史回测，OKX API的K线限制可能导致无法获取非常久远的数据
        candles_1h = self.get_candles_batch(instId, '1H', DATA_CONFIG['candles_1h_total'], end_ts=end_ts)
        candles_15m = self.get_candles_batch(instId, '15m', DATA_CONFIG['candles_15m_total'], end_ts=end_ts)
        candles_1m = self.get_candles_batch(instId, '1m', DATA_CONFIG['candles_1m_total'], end_ts=end_ts)
        
        if not candles_1h or not candles_15m or not candles_1m:
            return {"instId": instId, "status": "error", "message": "无法获取完整的K线数据"}

        # 2. 计算技术指标
        indicators_1h = self.calculate_indicators_for_candles(candles_1h)
        indicators_15m = self.calculate_indicators_for_candles(candles_15m)
        indicators_1m = self.calculate_indicators_for_candles(candles_1m)

        # 3. 获取"当前"数据
        # 如果是历史回测，"当前"数据是K线的最后一根
        # 如果是实时，"当前"数据来自ticker
        if end_ts:
            current_price = candles_1m[-1]['close']
            # 历史回测模式下，无法获取实时的订单簿和近期成交
            orderbook = None
            recent_trades = None
        else:
            ticker = self.get_ticker(instId)
            if not ticker:
                return {"instId": instId, "status": "error", "message": "无法获取实时行情"}
            current_price = ticker['last']
            orderbook = self.get_orderbook(instId, DATA_CONFIG['orderbook_depth'])
            recent_trades = self.get_recent_trades(instId, DATA_CONFIG['recent_trades_limit'])

        # 4. 获取合约特有数据
        funding_rate = self.get_funding_rate(instId) if is_swap else None
        open_interest = self.get_open_interest(instId) if is_swap else None

        # 5. 组装数据
        data = {
            "instId": instId,
            "status": "success",
            "instrument_type": "SWAP" if is_swap else "SPOT",
            "current_price": current_price,
            "timestamp": datetime.now().isoformat(),
            "market_data": {
                "1H": self._format_candle_data_for_llm(candles_1h, indicators_1h, DATA_CONFIG['display_candles_1h']),
                "15M": self._format_candle_data_for_llm(candles_15m, indicators_15m, DATA_CONFIG['display_candles_15m']),
                "1M": self._format_candle_data_for_llm(candles_1m, indicators_1m, DATA_CONFIG['display_candles_1m']),
            },
            "realtime_data": {
                "orderbook": orderbook,
                "recent_trades": recent_trades,
            }
        }
        
        if is_swap:
            data['contract_data'] = {
                "funding_rate": funding_rate,
                "open_interest": open_interest,
            }
            
        return data

    def _format_candle_data_for_llm(self, candles: List[Dict], indicators: Dict, display_limit: int) -> Dict:
        """格式化K线和指标数据以便LLM使用"""
        if not candles:
            return {}
            
        # 只选择最近的K线用于显示
        display_candles = candles[-display_limit:]
        
        # 提取最新的指标值
        latest_indicators = {}
        for key, value_list in indicators.items():
            if isinstance(value_list, list) and value_list:
                latest_indicators[key] = value_list[-1]
            elif isinstance(value_list, (int, float)):
                latest_indicators[key] = value_list
            # 对于 'pattern' 这种字符串类型，直接赋值
            elif isinstance(value_list, str):
                latest_indicators[key] = value_list
        
        return {
            "candles": display_candles,
            "indicators": latest_indicators,
            "pattern": indicators.get('pattern', 'N/A')
        }

    def calculate_indicators_for_candles(self, candles: List[Dict]) -> Dict:
        """
        为给定的K线数据计算技术指标
        """
        if not candles or len(candles) < max(INDICATOR_CONFIG.get('ema_periods', [200])):
            print(f"   - K线数量不足 ({len(candles)}), 无法计算所有指标")
            return {}
        
        closes = [c['close'] for c in candles]
        highs = [c['high'] for c in candles]
        lows = [c['low'] for c in candles]
        
        indicators = {}
        
        try:
            for period in INDICATOR_CONFIG.get('ema_periods', [12, 26, 50, 200]):
                if len(closes) >= period:
                    indicators[f'ema_{period}'] = TechnicalIndicators.calculate_ema(closes, period)
            
            if len(closes) >= INDICATOR_CONFIG.get('rsi_period', 14):
                indicators['rsi_14'] = TechnicalIndicators.calculate_rsi(closes, INDICATOR_CONFIG.get('rsi_period', 14))
            
            if len(closes) >= INDICATOR_CONFIG.get('macd_slow', 26):
                macd_line, signal_line, hist = TechnicalIndicators.calculate_macd(
                    closes, INDICATOR_CONFIG.get('macd_fast', 12), INDICATOR_CONFIG.get('macd_slow', 26), INDICATOR_CONFIG.get('macd_signal', 9)
                )
                indicators['macd_line'] = macd_line
                indicators['macd_histogram'] = hist

            if len(closes) >= INDICATOR_CONFIG.get('bb_period', 20):
                upper, middle, lower = TechnicalIndicators.calculate_bollinger_bands(
                    closes, INDICATOR_CONFIG.get('bb_period', 20), INDICATOR_CONFIG.get('bb_std', 2)
                )
                indicators['bb_upper'] = upper
                indicators['bb_middle'] = middle
                indicators['bb_lower'] = lower

            if len(highs) >= INDICATOR_CONFIG.get('atr_period', 14):
                indicators['atr_14'] = TechnicalIndicators.calculate_atr(
                    highs, lows, closes, INDICATOR_CONFIG.get('atr_period', 14)
                )
            
            if len(highs) >= INDICATOR_CONFIG.get('adx_period', 14) * 2: # ADX需要更长的数据
                 adx, _, _ = TechnicalIndicators.calculate_adx(
                    highs, lows, closes, INDICATOR_CONFIG.get('adx_period', 14)
                )
                 indicators['adx'] = adx

            indicators['pattern'] = TechnicalIndicators.detect_pattern(candles[-10:])
        
        except Exception as e:
            print(f"   - 计算指标时出错: {e}")

        return indicators
