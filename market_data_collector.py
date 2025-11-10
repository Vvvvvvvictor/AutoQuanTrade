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
from concurrent.futures import ThreadPoolExecutor, as_completed
from technical_indicators import TechnicalIndicators
from config import DATA_CONFIG, INDICATOR_CONFIG


class MarketDataCollector:
    """市场数据收集器"""
    
    def __init__(self, api_key: str, api_secret_key: str, passphrase: str, flag: str = '0', verbose: bool = False):
        """
        初始化数据收集器
        :param api_key: API Key
        :param api_secret_key: API Secret Key
        :param passphrase: API Passphrase
        :param flag: '0'代表真实交易, '1'代表模拟盘
        :param verbose: 是否输出详细日志
        """
        self.api_key = api_key
        self.api_secret_key = api_secret_key
        self.passphrase = passphrase
        self.flag = flag
        self.verbose = verbose
        
        # 初始化API客户端
        self.market_api = MarketData.MarketAPI(api_key, api_secret_key, passphrase, False, flag)
        self.public_api = PublicData.PublicAPI(api_key, api_secret_key, passphrase, False, flag)
        
        # 线程池用于并行请求
        self.executor = ThreadPoolExecutor(max_workers=20)
    
    def _log(self, message: str):
        """内部日志方法，仅在 verbose 模式下输出"""
        if self.verbose:
            print(message)
    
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
                self._log(f"获取K线数据失败 ({instId}, {bar}): {result['msg']}")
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
            self._log(f"获取K线数据异常 ({instId}, {bar}): {e}")
            return []
    
    def get_candles_batch(self, instId: str, bar: str, total_limit: int, end_ts: str = None) -> List[Dict]:
        """
        批量获取K线数据（用于获取超过100根的历史数据）
        :param instId: 产品ID
        :param bar: K线周期
        :param total_limit: 需要的总K线数量
        :param end_ts: 如果提供，则获取该时间点之前的历史数据（ISO 8601格式）
        """
        all_candles = []
        batch_size = DATA_CONFIG.get('candles_1m_limit', 100)
        
        # 如果指定了end_ts，转换为毫秒时间戳并用作before
        initial_before = None
        if end_ts:
            dt_obj = datetime.fromisoformat(end_ts.replace('Z', '+00:00'))
            initial_before = str(int(dt_obj.timestamp() * 1000))

        attempt_count = 0
        max_attempts = max(5, (total_limit // batch_size) + 2)
        
        # 第一次请求：获取最新的（或before指定时间点之前的）数据
        try:
            candles = self.get_candles(instId, bar, limit=min(batch_size, total_limit), before=initial_before)
            if candles:
                all_candles.extend(candles)
                attempt_count = 1
        except Exception as e:
            self._log(f"  批量获取: 第1次请求失败: {e}")
            return []
        
        # 后续请求：使用after参数获取更早的历史数据
        while len(all_candles) < total_limit and attempt_count < max_attempts:
            attempt_count += 1
            try:
                remaining = total_limit - len(all_candles)
                current_limit = min(batch_size, remaining)
                
                # 使用当前最旧K线的timestamp作为after参数
                # after表示"获取此时间戳之后（不包含）的数据"，但配合limit会返回更早的数据
                # 实际上OKX的after是"分页ID"的概念
                oldest_ts = str(all_candles[0]['timestamp'])
                
                candles = self.get_candles(instId, bar, limit=current_limit, after=oldest_ts)
                
                if not candles:
                    break
                
                # 避免重复添加
                existing_timestamps = {ac['timestamp'] for ac in all_candles}
                new_candles = [c for c in candles if c['timestamp'] not in existing_timestamps]
                
                if not new_candles:
                    break

                all_candles.extend(new_candles)
                
                if len(candles) < current_limit:
                    break
                
                time.sleep(0.2) # 避免API限流
                
            except Exception as e:
                self._log(f"  批量获取异常 (尝试 {attempt_count}/{max_attempts}): {e}")
                time.sleep(0.5)
        
        # 按时间排序并返回
        result = sorted(all_candles, key=lambda x: x['timestamp'])
        return result

    def get_ticker(self, instId: str) -> Optional[Dict]:
        """
        获取实时行情数据, 优先使用标记价格
        """
        try:
            # 对于永续合约，标记价格更适合作为决策依据
            if 'SWAP' in instId:
                result = self.public_api.get_mark_price(instType='SWAP', instId=instId)
                if result['code'] == '0' and result['data']:
                    ticker_data = result['data'][0]
                    return {
                        'instId': ticker_data['instId'],
                        'last': float(ticker_data['markPx']), # 使用标记价格
                        'bid': float(ticker_data['markPx']), # 模拟bid/ask
                        'ask': float(ticker_data['markPx']),
                        'high_24h': float(ticker_data.get('high24h', ticker_data['markPx'])),
                        'low_24h': float(ticker_data.get('low24h', ticker_data['markPx'])),
                        'volume_24h': 0, # 标记价格接口不返回成交量
                        'timestamp': int(ticker_data['ts'])
                    }
            
            # 对于现货或标记价格获取失败时，回退到ticker接口
            result = self.market_api.get_ticker(instId=instId)
            
            if result['code'] != '0' or not result['data']:
                self._log(f"获取行情失败 ({instId}): {result['msg']}")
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
            self._log(f"获取行情异常 ({instId}): {e}")
            return None
    
    def get_orderbook(self, instId: str, depth: int = 10) -> Optional[Dict]:
        """
        获取订单簿(市场深度)
        """
        try:
            result = self.market_api.get_orderbook(instId=instId, sz=str(depth))
            
            if result['code'] != '0' or not result['data']:
                self._log(f"获取订单簿失败 ({instId}): {result['msg']}")
                return None
            
            book_data = result['data'][0]
            return {
                'timestamp': int(book_data['ts']),
                'bids': [[float(bid[0]), float(bid[1])] for bid in book_data['bids']],
                'asks': [[float(ask[0]), float(ask[1])] for ask in book_data['asks']]
            }
            
        except Exception as e:
            self._log(f"获取订单簿异常 ({instId}): {e}")
            return None
    
    def get_recent_trades(self, instId: str, limit: int = 100) -> List[Dict]:
        """
        获取最近成交记录
        """
        try:
            result = self.market_api.get_trades(instId=instId, limit=str(limit))
            
            if result['code'] != '0':
                self._log(f"获取成交记录失败 ({instId}): {result['msg']}")
                return []
            
            return [{
                'timestamp': int(trade['ts']),
                'price': float(trade['px']),
                'size': float(trade['sz']),
                'side': trade['side'],
            } for trade in result['data']]
            
        except Exception as e:
            self._log(f"获取成交记录异常 ({instId}): {e}")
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
                self._log(f"获取资金费率失败 ({instId}): {result['msg']}")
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
            self._log(f"获取资金费率异常 ({instId}): {e}")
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
                self._log(f"获取持仓量失败 ({instId}): {result['msg']}")
                return None
            
            oi_data = result['data'][0]
            return {
                'open_interest_coin': float(oi_data['oiCcy']),
                'timestamp': int(oi_data['ts'])
            }
            
        except Exception as e:
            self._log(f"获取持仓量异常 ({instId}): {e}")
            return None

    def get_data_for_llm(self, instId: str, end_ts: str = None) -> Dict:
        """
        为LLM准备单个交易对的完整市场数据（使用并行加速）
        :param instId: 产品ID
        :param end_ts: 历史时间点 (ISO 8601格式)，如果提供，则获取历史数据
        """
        is_swap = 'SWAP' in instId
        
        # 使用线程池并行获取各个周期的K线数据
        futures = {}
        futures['30m'] = self.executor.submit(
            self.get_candles_batch, instId, '30m', DATA_CONFIG.get('candles_30m_total', 200), end_ts
        )
        futures['5m'] = self.executor.submit(
            self.get_candles_batch, instId, '5m', DATA_CONFIG.get('candles_5m_total', 200), end_ts
        )
        futures['1m'] = self.executor.submit(
            self.get_candles_batch, instId, '1m', DATA_CONFIG['candles_1m_total'], end_ts
        )
        
        # 并行获取实时数据（如果不是历史回测）
        if not end_ts:
            futures['ticker'] = self.executor.submit(self.get_ticker, instId)
            futures['orderbook'] = self.executor.submit(
                self.get_orderbook, instId, DATA_CONFIG['orderbook_depth']
            )
            futures['recent_trades'] = self.executor.submit(
                self.get_recent_trades, instId, DATA_CONFIG['recent_trades_limit']
            )
            
            # 合约特有数据
            if is_swap:
                futures['funding_rate'] = self.executor.submit(self.get_funding_rate, instId)
                futures['open_interest'] = self.executor.submit(self.get_open_interest, instId)
        
        # 等待K线数据完成
        candles_30m = futures['30m'].result()
        candles_5m = futures['5m'].result()
        candles_1m = futures['1m'].result()
        
        if not candles_30m or not candles_5m or not candles_1m:
            return {"instId": instId, "status": "error", "message": "无法获取完整的K线数据"}

        # 并行计算技术指标
        indicator_futures = {
            '30m': self.executor.submit(self.calculate_indicators_for_candles, candles_30m),
            '5m': self.executor.submit(self.calculate_indicators_for_candles, candles_5m),
            '1m': self.executor.submit(self.calculate_indicators_for_candles, candles_1m)
        }
        
        indicators_30m = indicator_futures['30m'].result()
        indicators_5m = indicator_futures['5m'].result()
        indicators_1m = indicator_futures['1m'].result()

        # 获取"当前"数据
        if end_ts:
            current_price = candles_1m[-1]['close']
            orderbook = None
            recent_trades = None
            funding_rate = None if not is_swap else None
            open_interest = None if not is_swap else None
        else:
            ticker = futures['ticker'].result()
            if not ticker:
                return {"instId": instId, "status": "error", "message": "无法获取实时行情"}
            current_price = ticker['last']
            orderbook = futures['orderbook'].result()
            recent_trades = futures['recent_trades'].result()
            
            if is_swap:
                funding_rate = futures['funding_rate'].result()
                open_interest = futures['open_interest'].result()
            else:
                funding_rate = None
                open_interest = None

        # 5. 组装数据
        data = {
            "instId": instId,
            "status": "success",
            "instrument_type": "SWAP" if is_swap else "SPOT",
            "current_price": current_price,
            "timestamp": datetime.now().isoformat(),
            "market_data": {
                "30m": {
                    "candles": candles_30m[-DATA_CONFIG.get('display_candles_30m', 20):],
                    "indicators": indicators_30m,  # 保留完整的指标数据（包括历史序列）
                    "pattern": indicators_30m.get('pattern', 'N/A')
                },
                "5m": {
                    "candles": candles_5m[-DATA_CONFIG.get('display_candles_5m', 20):],
                    "indicators": indicators_5m,  # 保留完整的指标数据（包括历史序列）
                    "pattern": indicators_5m.get('pattern', 'N/A')
                },
                "1m": {
                    "candles": candles_1m[-DATA_CONFIG['display_candles_1m']:],
                    "indicators": indicators_1m,  # 保留完整的指标数据（包括历史序列）
                    "pattern": indicators_1m.get('pattern', 'N/A')
                },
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
    
    def get_multiple_data_for_llm(self, inst_ids: List[str]) -> List[Dict]:
        """
        并行获取多个交易对的市场数据
        :param inst_ids: 交易对ID列表
        :return: 数据列表
        """
        start_time = time.time()
        
        # 并行获取所有数据
        futures = {}
        for inst_id in inst_ids:
            futures[inst_id] = self.executor.submit(
                self.get_data_for_llm,
                inst_id,
                None
            )
        
        # 收集结果
        results = []
        for inst_id in inst_ids:
            try:
                data = futures[inst_id].result()
                results.append(data)
            except Exception as e:
                self._log(f"  ❌ {inst_id} 采集失败: {e}")
                results.append({
                    "instId": inst_id,
                    "status": "error",
                    "message": str(e)
                })
        
        elapsed = time.time() - start_time
        success_count = sum(1 for r in results if r.get('status') == 'success')
        print(f"  ✅ 批量采集完成: {success_count}/{len(inst_ids)} 成功, 总耗时 {elapsed:.2f}秒")
        
        return results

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
        为给定的K线数据计算技术指标（增强版 - 包含更多指标和历史变化）
        """
        if not candles or len(candles) < max(INDICATOR_CONFIG.get('ema_periods', [200])):
            return {}
        
        closes = [c['close'] for c in candles]
        highs = [c['high'] for c in candles]
        lows = [c['low'] for c in candles]
        opens = [c['open'] for c in candles]
        volumes = [c['volume'] for c in candles]
        
        indicators = {}
        
        try:
            # 1. EMA - 多周期
            for period in INDICATOR_CONFIG.get('ema_periods', [7, 12, 26, 50, 100, 200]):
                if len(closes) >= period:
                    indicators[f'ema_{period}'] = TechnicalIndicators.calculate_ema(closes, period)
            
            # 2. RSI - 多周期
            for period in INDICATOR_CONFIG.get('rsi_periods', [6, 14, 24]):
                if len(closes) >= period + 1:
                    rsi_list = []
                    for i in range(len(closes)):
                        if i >= period:
                            rsi = TechnicalIndicators.calculate_rsi(closes[:i+1], period)
                            rsi_list.append(rsi if rsi is not None else 0)
                    if rsi_list:
                        indicators[f'rsi_{period}'] = rsi_list
            
            # 3. MACD
            if len(closes) >= INDICATOR_CONFIG.get('macd_slow', 26) + INDICATOR_CONFIG.get('macd_signal', 9):
                macd_line, signal_line, hist = TechnicalIndicators.calculate_macd(
                    closes, 
                    INDICATOR_CONFIG.get('macd_fast', 12), 
                    INDICATOR_CONFIG.get('macd_slow', 26), 
                    INDICATOR_CONFIG.get('macd_signal', 9)
                )
                indicators['macd_line'] = macd_line
                indicators['macd_signal'] = signal_line
                indicators['macd_histogram'] = hist

            # 4. 布林带
            if len(closes) >= INDICATOR_CONFIG.get('bb_period', 20):
                upper, middle, lower = TechnicalIndicators.calculate_bollinger_bands(
                    closes, 
                    INDICATOR_CONFIG.get('bb_period', 20), 
                    INDICATOR_CONFIG.get('bb_std', 2)
                )
                indicators['bb_upper'] = upper
                indicators['bb_middle'] = middle
                indicators['bb_lower'] = lower
                indicators['bb_width'] = TechnicalIndicators.calculate_bollinger_band_width(upper, lower, middle)

            # 5. ATR
            if len(highs) >= INDICATOR_CONFIG.get('atr_period', 14) + 1:
                indicators['atr_14'] = TechnicalIndicators.calculate_atr(
                    highs, lows, closes, INDICATOR_CONFIG.get('atr_period', 14)
                )
            
            # 6. ADX/DMI
            if len(highs) >= INDICATOR_CONFIG.get('adx_period', 14) * 2:
                adx_list, plus_di_list, minus_di_list = TechnicalIndicators.calculate_dmi(
                    highs, lows, closes, INDICATOR_CONFIG.get('adx_period', 14)
                )
                if adx_list:
                    indicators['adx'] = adx_list
                    indicators['plus_di'] = plus_di_list
                    indicators['minus_di'] = minus_di_list

            # 7. Stochastic
            if len(highs) >= INDICATOR_CONFIG.get('stoch_k_period', 14) + INDICATOR_CONFIG.get('stoch_d_period', 3) + INDICATOR_CONFIG.get('stoch_slowing_period', 3):
                stoch_k, stoch_d = TechnicalIndicators.calculate_stochastic(
                    highs, lows, closes, 
                    INDICATOR_CONFIG.get('stoch_k_period', 14), 
                    INDICATOR_CONFIG.get('stoch_d_period', 3),
                    INDICATOR_CONFIG.get('stoch_slowing_period', 3)
                )
                indicators['stoch_k'] = stoch_k
                indicators['stoch_d'] = stoch_d
            
            # 8. WR - 多周期
            for period in INDICATOR_CONFIG.get('wr_periods', [6, 14]):
                if len(closes) >= period:
                    wr = TechnicalIndicators.calculate_wr(highs, lows, closes, period)
                    if wr:
                        indicators[f'wr_{period}'] = wr
            
            # 9. CCI - 多周期
            for period in INDICATOR_CONFIG.get('cci_periods', [14, 20]):
                if len(closes) >= period:
                    cci = TechnicalIndicators.calculate_cci(highs, lows, closes, period)
                    if cci:
                        indicators[f'cci_{period}'] = cci
            
            # 10. OBV
            if len(closes) >= 2:
                obv = TechnicalIndicators.calculate_obv(closes, volumes)
                if obv:
                    indicators['obv'] = obv
            
            # 11. MFI
            if len(closes) >= INDICATOR_CONFIG.get('mfi_period', 14) + 1:
                mfi = TechnicalIndicators.calculate_mfi(
                    highs, lows, closes, volumes, 
                    INDICATOR_CONFIG.get('mfi_period', 14)
                )
                if mfi:
                    indicators['mfi'] = mfi
            
            # 12. ROC - 多周期
            for period in INDICATOR_CONFIG.get('roc_periods', [12, 25]):
                if len(closes) >= period + 1:
                    roc = TechnicalIndicators.calculate_roc(closes, period)
                    if roc:
                        indicators[f'roc_{period}'] = roc
            
            # 13. TRIX
            if len(closes) >= INDICATOR_CONFIG.get('trix_period', 15) * 3:
                trix = TechnicalIndicators.calculate_trix(closes, INDICATOR_CONFIG.get('trix_period', 15))
                if trix:
                    indicators['trix'] = trix
            
            # 14. BRAR
            if len(closes) >= INDICATOR_CONFIG.get('brar_period', 26) + 1:
                br, ar = TechnicalIndicators.calculate_brar(
                    opens, highs, lows, closes, 
                    INDICATOR_CONFIG.get('brar_period', 26)
                )
                if br and ar:
                    indicators['br'] = br
                    indicators['ar'] = ar
            
            # 15. KDJ
            kdj_n = INDICATOR_CONFIG.get('kdj_n', 9)
            kdj_m1 = INDICATOR_CONFIG.get('kdj_m1', 3)
            kdj_m2 = INDICATOR_CONFIG.get('kdj_m2', 3)
            if len(closes) >= kdj_n + kdj_m1 + kdj_m2:
                k, d, j = TechnicalIndicators.calculate_kdj(
                    highs, lows, closes, kdj_n, kdj_m1, kdj_m2
                )
                if k and d and j:
                    indicators['kdj_k'] = k
                    indicators['kdj_d'] = d
                    indicators['kdj_j'] = j
            
            # 16. VWAP
            if len(closes) >= 1:
                vwap = TechnicalIndicators.calculate_vwap(highs, lows, closes, volumes)
                if vwap:
                    indicators['vwap'] = vwap
            
            # 17. 枢轴点（基于最近一根K线）
            if len(candles) >= 2:
                prev_candle = candles[-2]
                pivot_points = TechnicalIndicators.calculate_pivot_points(
                    prev_candle['high'], 
                    prev_candle['low'], 
                    prev_candle['close']
                )
                indicators['pivot_points'] = pivot_points
            
            # 18. K线形态
            indicators['pattern'] = TechnicalIndicators.detect_pattern(candles[-10:])
        
        except Exception as e:
            self._log(f"计算指标时出错: {e}")

        return indicators
