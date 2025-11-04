"""
LLM交易决策引擎
调用LLM API获取交易决策,并执行交易
"""
import json
import requests
from datetime import datetime
from typing import Dict, List, Optional
from config import LLM_CONFIG
from prompt_template import get_system_prompt


class LLMDecisionEngine:
    """LLM交易决策引擎"""
    
    def __init__(self, provider: str = "openai", model: str = None, api_key: str = None, 
                 api_base: str = None, temperature: float = None, max_tokens: int = None, **kwargs):
        """
        初始化决策引擎
        :param provider: LLM提供商 ('openai', 'deepseek', 'anthropic', 'ollama')
        :param model: 模型名称
        :param api_key: API密钥
        :param api_base: API基础URL
        :param temperature: 温度参数，控制随机性
        :param max_tokens: 最大token数
        :param kwargs: 其他参数（用于兼容性）
        """
        self.provider = provider or LLM_CONFIG.get('provider', 'openai')
        self.model = model or LLM_CONFIG.get('model', 'gpt-4')
        self.api_key = api_key or LLM_CONFIG.get('api_key', '')
        self.api_base = api_base or LLM_CONFIG.get('api_base', 'https://api.openai.com/v1')
        self.temperature = temperature if temperature is not None else LLM_CONFIG.get('temperature', 0.3)
        self.max_tokens = max_tokens if max_tokens is not None else LLM_CONFIG.get('max_tokens', 20000)
        
        print(f"🤖 LLM决策引擎初始化: {self.provider} / {self.model}")
        print(f"   API Base: {self.api_base}")
        print(f"   Temperature: {self.temperature}, Max Tokens: {self.max_tokens}")
    
    def call_llm(self, market_data: Dict) -> List[Dict]:
        """
        调用LLM获取交易决策
        :param market_data: 市场数据字典
        :return: 交易决策列表
        """
        # 构建提示词
        prompt = self._build_prompt(market_data)
        
        # 保存输入JSON到cache文件夹
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        cache_dir = '/afs/cern.ch/user/j/jiehan/private/AutoQuanTrade/cache'
        
        # 保存输入的提示词
        input_file = f'{cache_dir}/llm_input_{timestamp}.txt'
        try:
            with open(input_file, 'w', encoding='utf-8') as f:
                f.write(prompt)
            print(f"💾 输入已保存: {input_file}")
        except Exception as e:
            print(f"⚠️ 保存输入失败: {e}")
        
        print(f"\n🤖 正在调用 {self.provider} LLM...")
        print(f"   提示词长度: {len(prompt)} 字符")
        
        try:
            if self.provider == 'openai':
                response = self._call_openai(prompt)
            elif self.provider == 'deepseek':
                # DeepSeek使用兼容OpenAI的API
                response = self._call_openai(prompt)
            elif self.provider == 'anthropic':
                response = self._call_anthropic(prompt)
            elif self.provider == 'ollama':
                response = self._call_ollama(prompt)
            else:
                raise ValueError(f"不支持的LLM提供商: {self.provider}")
            
            # 保存LLM原始响应到cache文件夹
            output_file = f'{cache_dir}/llm_output_{timestamp}.txt'
            try:
                with open(output_file, 'w', encoding='utf-8') as f:
                    f.write(response)
                print(f"💾 输出已保存: {output_file}")
            except Exception as e:
                print(f"⚠️ 保存输出失败: {e}")
            
            # 解析响应
            decisions = self._parse_response(response)
            
            print(f"✅ LLM返回 {len(decisions)} 个交易决策")
            return decisions
            
        except Exception as e:
            print(f"❌ LLM调用失败: {e}")
            return []
    
    def call_llm_with_raw_prompt(self, market_data: Dict) -> List[Dict]:
        """
        直接使用原始文本prompt调用LLM，用于enhanced_backtester
        :param market_data: 包含 'market_analysis' 纯文本的市场数据
        :return: 交易决策列表
        """
        # 系统指令
        system_instruction = get_system_prompt()
        
        # 当前时间
        timestamp = market_data.get('timestamp', datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
        
        # 账户余额和持仓
        balance = market_data.get('balance', 0)
        positions = market_data.get('current_positions', [])
        position_summary = self._format_positions(positions, balance)
        
        # 市场分析文本 (由 enhanced_backtester 生成)
        market_analysis = market_data.get('market_analysis', '')
        
        # 检查是否有单独的prompt头
        prompt_header = market_data.get('prompt_header')

        if prompt_header:
            # 新逻辑：使用传入的header和组合的分析
            prompt = f"""
{prompt_header}

【当前时间】
{timestamp}

【账户状态】
可用余额: ${balance:.2f} USDT

【当前持仓】
{position_summary}

【市场数据和分析】
{market_analysis}

请分析以上所有信息，返回交易决策JSON数组。
注意：你的可用余额只有 ${balance:.2f} USDT，请确保这次所有交易的 amount_usdt 之和不超过此金额。
"""
        else:
            # 旧逻辑：为向后兼容而保留
            prompt = f"""
{system_instruction}

【当前时间】
{timestamp}

【账户状态】
可用余额: ${balance:.2f} USDT

【当前持仓】
{position_summary}

【市场数据和分析】
{market_analysis}

请分析以上所有信息，返回交易决策JSON数组。
注意：你的可用余额只有 ${balance:.2f} USDT，请确保这次所有交易的 amount_usdt 之和不超过此金额。
"""
        prompt = prompt.strip()
        
        # 保存输入
        cache_dir = '/afs/cern.ch/user/j/jiehan/private/AutoQuanTrade/cache'
        input_file = f'{cache_dir}/llm_input_raw_{datetime.now().strftime("%Y%m%d_%H%M%S")}.txt'
        try:
            with open(input_file, 'w', encoding='utf-8') as f:
                f.write(prompt)
            print(f"💾 原始输入已保存: {input_file}")
        except Exception as e:
            print(f"⚠️ 保存原始输入失败: {e}")
            
        print(f"\n🤖 正在使用原始prompt调用 {self.provider} LLM...")
        print(f"   提示词长度: {len(prompt)} 字符")

        try:
            if self.provider == 'openai':
                response = self._call_openai(prompt)
            elif self.provider == 'deepseek':
                response = self._call_openai(prompt)
            elif self.provider == 'anthropic':
                response = self._call_anthropic(prompt)
            elif self.provider == 'ollama':
                response = self._call_ollama(prompt)
            else:
                raise ValueError(f"不支持的LLM提供商: {self.provider}")
            
            # 保存输出
            output_file = f'{cache_dir}/llm_output_raw_{datetime.now().strftime("%Y%m%d_%H%M%S")}.txt'
            try:
                with open(output_file, 'w', encoding='utf-8') as f:
                    f.write(response)
                print(f"💾 原始输出已保存: {output_file}")
            except Exception as e:
                print(f"⚠️ 保存原始输出失败: {e}")
            
            decisions = self._parse_response(response)
            print(f"✅ LLM返回 {len(decisions)} 个交易决策")
            return decisions
            
        except Exception as e:
            print(f"❌ LLM调用失败: {e}")
            return []
    
    def _build_prompt(self, market_data: Dict) -> str:
        """
        构建LLM提示词
        :param market_data: 市场数据
        :return: 提示词字符串
        """
        # 系统指令(如果market_data中没有提供,使用默认的)
        system_instruction = market_data.get('system_instruction', '')
        if not system_instruction:
            system_instruction = get_system_prompt()
        
        # 当前时间
        timestamp = market_data.get('timestamp', datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
        
        # 账户余额信息
        balance = market_data.get('balance', 0)
        
        # 持仓信息
        positions = market_data.get('current_positions', {})
        
        # 市场数据摘要（包含详细的市场情绪分析）
        trading_pairs = market_data.get('trading_pairs', [])
        
        # 提取当前价格字典（用于计算实时市值）
        current_prices = {}
        for pair in trading_pairs:
            current_prices[pair.get('instId')] = pair.get('current_price', 0)
        
        position_summary = self._format_positions(positions, balance, current_prices)
        market_summary = self._format_market_data(trading_pairs)
        
        # 组装完整提示词
        prompt = f"""
{system_instruction}

【当前时间】
{timestamp}

【账户状态】
可用余额: ${balance:.2f} USDT

【当前持仓】
{position_summary}

【市场数据】
{market_summary}

请分析以上数据,返回交易决策JSON数组。
注意：你的可用余额只有 ${balance:.2f} USDT，请确保这次所有交易的 amount_usdt 之和不超过此金额。
"""
        return prompt.strip()
    
    def _format_positions(self, positions, balance: float = 0, current_prices: dict = None) -> str:
        """
        格式化持仓信息
        :param positions: 可以是Dict或List格式
        :param balance: 账户余额
        :param current_prices: 当前价格字典 {instId: price}，用于计算实时市值
        :return: 格式化的持仓信息字符串
        """
        if not positions:
            return "当前无持仓"
        
        if current_prices is None:
            current_prices = {}
        
        lines = []
        total_position_value = 0
        total_unrealized_pnl = 0
        total_realized_pnl = 0
        
        # 判断positions是字典还是列表
        if isinstance(positions, list):
            # 新格式：包含实时盈亏的列表
            for pos in positions:
                instId = pos.get('instId', 'UNKNOWN')
                amount = pos.get('amount', 0)
                avg_price = pos.get('avg_price', 0)
                current_price = pos.get('current_price', avg_price)
                realized_pnl = pos.get('realized_pnl', 0)
                unrealized_pnl = pos.get('unrealized_pnl', 0)
                unrealized_pnl_percent = pos.get('unrealized_pnl_percent', 0)
                position_value = pos.get('position_value', current_price * amount)
                
                # 判断是现货还是合约，显示不同单位
                unit = "张" if 'SWAP' in instId else "个"

                total_position_value += position_value
                total_unrealized_pnl += unrealized_pnl
                total_realized_pnl += realized_pnl
                
                lines.append(
                    f"  {instId}: {amount:.4f} {unit}\n"
                    f"    成本价: ${avg_price:.4f} | 当前价: ${current_price:.4f}\n"
                    f"    持仓市值: ${position_value:.2f}\n"
                    f"    未实现盈亏: ${unrealized_pnl:+.2f} ({unrealized_pnl_percent:+.2f}%)\n"
                    f"    已实现盈亏: ${realized_pnl:+.2f}"
                )
        else:
            # 旧格式：字典格式（兼容）- 使用实时价格计算市值
            for instId, pos in positions.items():
                amount = pos.get('amount', 0)
                avg_price = pos.get('avg_price', 0)
                pnl = pos.get('pnl', 0)
                
                # 使用实时价格计算市值，如果没有实时价格则使用成本价
                current_price = current_prices.get(instId, avg_price)
                position_value = amount * current_price  # 使用实时价格
                
                # 计算未实现盈亏
                unrealized_pnl = (current_price - avg_price) * amount
                
                # 判断是现货还是合约，显示不同单位
                unit = "张" if 'SWAP' in instId else "个"

                total_position_value += position_value
                total_realized_pnl += pnl
                total_unrealized_pnl += unrealized_pnl
                
                lines.append(
                    f"  {instId}: {amount:.4f} {unit} "
                    f"(成本价: ${avg_price:.4f}, 当前价: ${current_price:.4f}, "
                    f"市值: ${position_value:.2f}, "
                    f"未实现盈亏: ${unrealized_pnl:+.2f})"
                )
        
        # 汇总信息
        total_assets = balance + total_position_value
        lines.append(f"\n【持仓汇总】")
        lines.append(f"持仓总市值: ${total_position_value:.2f} USDT")
        if total_unrealized_pnl != 0:
            lines.append(f"未实现盈亏: ${total_unrealized_pnl:+.2f} USDT")
        if total_realized_pnl != 0:
            lines.append(f"已实现盈亏: ${total_realized_pnl:+.2f} USDT")
        lines.append(f"总资产: ${total_assets:.2f} USDT")
        
        return "\n".join(lines)
    
    def _format_market_data(self, trading_pairs: List[Dict]) -> str:
        """格式化市场数据摘要 - 完全参照llm_prompt_generator.py的风格"""
        lines = []
        
        for pair in trading_pairs:
            if pair.get('status') != 'success':
                continue
            
            instId = pair.get('instId')
            price = pair.get('current_price', 0)
            
            # 获取各时间周期的指标
            indicators_1m = pair.get('timeframes', {}).get('1m', {}).get('indicators', {})
            indicators_15m = pair.get('timeframes', {}).get('15m', {}).get('indicators', {})
            indicators_1h = pair.get('timeframes', {}).get('1H', {}).get('indicators', {})
            
            # 1分钟指标
            rsi_1m = indicators_1m.get('rsi_14', None)
            ema_12_1m = indicators_1m.get('ema_12', None)
            ema_26_1m = indicators_1m.get('ema_26', None)
            
            # 15分钟指标
            rsi_15m = indicators_15m.get('rsi_14', None)
            macd_line_15m = indicators_15m.get('macd_line', None)
            macd_signal_15m = indicators_15m.get('macd_signal', None)
            macd_histogram_15m = indicators_15m.get('macd_histogram', None)
            bb_upper_15m = indicators_15m.get('bb_upper', None)
            bb_middle_15m = indicators_15m.get('bb_middle', None)
            bb_lower_15m = indicators_15m.get('bb_lower', None)
            atr_15m = indicators_15m.get('atr_14', None)
            
            # 1小时指标
            rsi_1h = indicators_1h.get('rsi_14', None)
            ema_12_1h = indicators_1h.get('ema_12', None)
            ema_26_1h = indicators_1h.get('ema_26', None)
            ema_50_1h = indicators_1h.get('ema_50', None)
            ema_200_1h = indicators_1h.get('ema_200', None)
            macd_line_1h = indicators_1h.get('macd_line', None)
            macd_signal_1h = indicators_1h.get('macd_signal', None)
            macd_histogram_1h = indicators_1h.get('macd_histogram', None)
            bb_upper_1h = indicators_1h.get('bb_upper', None)
            bb_middle_1h = indicators_1h.get('bb_middle', None)
            bb_lower_1h = indicators_1h.get('bb_lower', None)
            atr_1h = indicators_1h.get('atr_14', None)
            pattern_1h = indicators_1h.get('pattern', '无明显形态')
            
            # 判断趋势（基于EMA）- 1分钟
            trend_1m = 'N/A'
            if ema_12_1m is not None and ema_26_1m is not None:
                trend_1m = '上升' if ema_12_1m > ema_26_1m else '下降'
            
            # 判断趋势 - 15分钟（短期）
            trend_15m_short = 'N/A'
            if indicators_15m.get('ema_12') and indicators_15m.get('ema_26'):
                ema_12_15m = indicators_15m['ema_12']
                ema_26_15m = indicators_15m['ema_26']
                trend_15m_short = "短期上升" if ema_12_15m > ema_26_15m else "短期下降"
            
            # 判断趋势 - 1小时（长期）
            trend_1h = 'N/A'
            if ema_50_1h is not None and ema_200_1h is not None:
                trend_1h = '上升趋势' if ema_50_1h > ema_200_1h else '下降趋势'
            elif ema_12_1h is not None and ema_26_1h is not None:
                trend_1h = "短期上升" if ema_12_1h > ema_26_1h else "短期下降"
            
            # RSI状态判断 - 15分钟
            rsi_status_15m = 'N/A'
            if rsi_15m is not None:
                if rsi_15m > 70:
                    rsi_status_15m = "超买(>70), 可能回调"
                elif rsi_15m < 30:
                    rsi_status_15m = "超卖(<30), 可能反弹"
                elif rsi_15m > 60:
                    rsi_status_15m = "偏强(60-70)"
                elif rsi_15m < 40:
                    rsi_status_15m = "偏弱(30-40)"
                else:
                    rsi_status_15m = "中性(40-60)"
            
            # RSI状态判断 - 1小时
            rsi_status_1h = 'N/A'
            if rsi_1h is not None:
                if rsi_1h > 70:
                    rsi_status_1h = "超买"
                elif rsi_1h < 30:
                    rsi_status_1h = "超卖"
                else:
                    rsi_status_1h = "中性"
            
            # MACD状态判断 - 15分钟
            macd_status_15m = 'N/A'
            if macd_line_15m is not None and macd_signal_15m is not None and macd_histogram_15m is not None:
                if macd_line_15m > macd_signal_15m and macd_histogram_15m > 0:
                    macd_status_15m = "金叉且柱状图为正, 强势看涨"
                elif macd_line_15m < macd_signal_15m and macd_histogram_15m < 0:
                    macd_status_15m = "死叉且柱状图为负, 强势看跌"
                elif macd_histogram_15m > 0:
                    macd_status_15m = "柱状图为正, 倾向看涨"
                else:
                    macd_status_15m = "柱状图为负, 倾向看跌"
            
            # MACD状态判断 - 1小时
            macd_status_1h = 'N/A'
            if macd_line_1h is not None and macd_signal_1h is not None:
                macd_status_1h = "金叉(看涨)" if macd_line_1h > macd_signal_1h else "死叉(看跌)"
            
            # 布林带位置判断 - 15分钟
            bb_position_15m = 'N/A'
            if bb_upper_15m and bb_middle_15m and bb_lower_15m:
                bb_width_15m = bb_upper_15m - bb_lower_15m
                if price >= bb_upper_15m:
                    bb_position_15m = "价格突破上轨, 强势但可能过热"
                elif price <= bb_lower_15m:
                    bb_position_15m = "价格跌破下轨, 弱势但可能超跌"
                elif price > bb_middle_15m:
                    distance = (price - bb_middle_15m) / (bb_upper_15m - bb_middle_15m) * 100
                    bb_position_15m = f"价格在中轨上方 ({distance:.0f}%接近上轨)"
                else:
                    distance = (bb_middle_15m - price) / (bb_middle_15m - bb_lower_15m) * 100
                    bb_position_15m = f"价格在中轨下方 ({distance:.0f}%接近下轨)"
            
            # 布林带位置判断 - 1小时
            bb_position_1h = 'N/A'
            if bb_upper_1h and bb_middle_1h and bb_lower_1h:
                bb_width_1h = bb_upper_1h - bb_lower_1h
                bb_pct = (price - bb_lower_1h) / bb_width_1h if bb_width_1h > 0 else 0.5
                bb_position_1h = "上轨附近" if bb_pct > 0.9 else "下轨附近" if bb_pct < 0.1 else "中轨附近"
            
            # ATR波动性判断 - 15分钟
            volatility_15m = 'N/A'
            if atr_15m:
                atr_pct = (atr_15m / price) * 100
                if atr_pct > 2:
                    volatility_15m = "高波动"
                elif atr_pct > 1:
                    volatility_15m = "中等波动"
                else:
                    volatility_15m = "低波动"
            
            # 获取市场深度和情绪数据
            orderbook = pair.get('orderbook', {})
            funding_rate = pair.get('funding_rate', {})
            open_interest = pair.get('open_interest', {})
            liquidations = pair.get('liquidations', [])
            recent_trades = pair.get('recent_trades', [])
            
            # 分析市场情绪
            sentiment = self._analyze_market_sentiment(orderbook, funding_rate, open_interest, liquidations, recent_trades)
            
            # ============ 组装输出（完全参照llm_prompt_generator.py的格式）============
            pair_summary = f"""
{instId}:
  当前价格: ${price:.2f}
  
  【1分钟周期】
    RSI(14): {f'{rsi_1m:.2f}' if rsi_1m is not None else 'N/A'}
    EMA(12): {f'{ema_12_1m:.2f}' if ema_12_1m is not None else 'N/A'}
    EMA(26): {f'{ema_26_1m:.2f}' if ema_26_1m is not None else 'N/A'}
    趋势: {trend_1m}
  
  【15分钟周期】
    RSI(14): {f'{rsi_15m:.2f}' if rsi_15m is not None else 'N/A'}{f' ({rsi_status_15m})' if rsi_status_15m != 'N/A' else ''}
    MACD线: {f'{macd_line_15m:.2f}' if macd_line_15m is not None else 'N/A'}
    MACD信号: {f'{macd_signal_15m:.2f}' if macd_signal_15m is not None else 'N/A'}
    MACD柱: {f'{macd_histogram_15m:.2f}' if macd_histogram_15m is not None else 'N/A'}{f' ({macd_status_15m})' if macd_status_15m != 'N/A' else ''}
    布林带上轨: {f'{bb_upper_15m:.2f}' if bb_upper_15m is not None else 'N/A'}
    布林带下轨: {f'{bb_lower_15m:.2f}' if bb_lower_15m is not None else 'N/A'}{f' ({bb_position_15m})' if bb_position_15m != 'N/A' and bb_middle_15m else ''}
    ATR(14): {f'{atr_15m:.2f}' if atr_15m is not None else 'N/A'}{f' ({volatility_15m})' if volatility_15m != 'N/A' else ''}
  
  【1小时周期】
    RSI(14): {f'{rsi_1h:.2f}' if rsi_1h is not None else 'N/A'}{f' ({rsi_status_1h})' if rsi_status_1h != 'N/A' else ''}
    EMA(50): {f'{ema_50_1h:.2f}' if ema_50_1h is not None else 'N/A'}
    EMA(200): {'N/A' if ema_200_1h is None else f'{ema_200_1h:.2f}'}
    ATR(14): {f'{atr_1h:.2f}' if atr_1h is not None else 'N/A'}
    趋势: {'N/A' if (ema_50_1h is None or ema_200_1h is None) else trend_1h}
    形态: {pattern_1h}
"""
            
            # 添加市场深度分析
            if sentiment.get('orderbook_pressure'):
                pair_summary += f"\n  【市场深度分析】\n"
                pair_summary += f"    订单簿压力: {sentiment['orderbook_pressure']}\n"
                pair_summary += f"    买卖价差: ${sentiment.get('spread', 0):.2f}\n"
                pair_summary += f"    流动性: {sentiment.get('liquidity', 'N/A')}\n"
            
            # 添加合约数据（资金费率、持仓量）
            has_contract_data = False
            if funding_rate and 'funding_rate' in funding_rate:
                if not has_contract_data:
                    pair_summary += f"\n  【合约市场数据】\n"
                    has_contract_data = True
                rate_pct = funding_rate.get('funding_rate', 0) * 100
                pair_summary += f"    资金费率: {rate_pct:+.4f}% ({sentiment.get('funding_sentiment', 'N/A')})\n"
            
            if open_interest and 'open_interest' in open_interest:
                if not has_contract_data:
                    pair_summary += f"\n  【合约市场数据】\n"
                    has_contract_data = True
                oi_value = open_interest.get('open_interest', 0)
                pair_summary += f"    持仓量: {oi_value:,.0f} 张\n"
            
            if sentiment.get('liquidation'):
                if not has_contract_data:
                    pair_summary += f"\n  【合约市场数据】\n"
                    has_contract_data = True
                pair_summary += f"    爆仓情况: {sentiment['liquidation']}\n"
            
            # 添加成交分析
            if sentiment.get('trade_pressure'):
                pair_summary += f"\n  【成交分析】\n"
                pair_summary += f"    买卖压力: {sentiment['trade_pressure']}\n"
                pair_summary += f"    主动买入占比: {sentiment.get('buy_ratio', 0):.1f}%\n"
                pair_summary += f"    主动卖出占比: {sentiment.get('sell_ratio', 0):.1f}%\n"
            
            lines.append(pair_summary)
        
        return "\n".join(lines)
    
    def _call_openai(self, prompt: str) -> str:
        """调用OpenAI API"""
        headers = {
            'Authorization': f'Bearer {self.api_key}',
            'Content-Type': 'application/json'
        }
        
        data = {
            'model': self.model,
            'messages': [
                {'role': 'user', 'content': prompt}
            ],
            'temperature': self.temperature,
            'max_tokens': self.max_tokens
        }
        
        try:
            response = requests.post(
                f'{self.api_base}/chat/completions',
                headers=headers,
                json=data,
                timeout=60
            )
            
            response.raise_for_status()
            result = response.json()
            
            # 调试输出
            print(f"   API响应状态: {response.status_code}")
            print(f"   响应keys: {list(result.keys())}")
            
            # 检查响应格式
            if 'choices' not in result:
                print(f"⚠️  API响应缺少'choices'字段: {result}")
                return ""
            
            if not result['choices']:
                print(f"⚠️  'choices'为空: {result}")
                return ""
            
            content = result['choices'][0]['message']['content']
            print(f"   内容长度: {len(content)} 字符")
            
            return content
            
        except Exception as e:
            print(f"❌ API调用异常: {e}")
            import traceback
            traceback.print_exc()
            return ""
    
    def _call_anthropic(self, prompt: str) -> str:
        """调用Anthropic Claude API"""
        headers = {
            'x-api-key': self.api_key,
            'Content-Type': 'application/json',
            'anthropic-version': '2023-06-01'
        }
        
        data = {
            'model': self.model,
            'messages': [
                {'role': 'user', 'content': prompt}
            ],
            'max_tokens': 2000
        }
        
        response = requests.post(
            'https://api.anthropic.com/v1/messages',
            headers=headers,
            json=data,
            timeout=60
        )
        
        response.raise_for_status()
        result = response.json()
        return result['content'][0]['text']
    
    def _call_ollama(self, prompt: str) -> str:
        """调用本地Ollama API"""
        data = {
            'model': self.model,
            'prompt': prompt,
            'stream': False
        }
        
        response = requests.post(
            f'{self.api_base}/api/generate',
            json=data,
            timeout=120
        )
        
        response.raise_for_status()
        result = response.json()
        return result['response']
    
    def _parse_response(self, response: str) -> List[Dict]:
        """
        解析LLM响应
        :param response: LLM返回的文本
        :return: 交易决策列表
        """
        try:
            # 尝试提取JSON数组
            start = response.find('[')
            end = response.rfind(']') + 1
            
            if start == -1 or end == 0:
                # 尝试单个对象
                start = response.find('{')
                end = response.rfind('}') + 1
                
                if start == -1 or end == 0:
                    print("⚠️  无法在响应中找到JSON")
                    print(f"   LLM响应前200字符: {response[:200]}")
                    return []
                
                json_str = response[start:end]
                decision = json.loads(json_str)
                return [decision]
            
            json_str = response[start:end]
            decisions = json.loads(json_str)
            
            # 验证格式
            valid_decisions = []
            for d in decisions:
                if self._validate_decision(d):
                    valid_decisions.append(d)
                else:
                    print(f"⚠️  无效的决策格式: {d}")
            
            return valid_decisions
            
        except Exception as e:
            print(f"❌ 解析LLM响应失败: {e}")
            print(f"   原始响应: {response[:500]}...")
            return []
    
    def _analyze_market_sentiment(self, orderbook: Dict, funding_rate: Dict, 
                                  open_interest: Dict, liquidations: List[Dict],
                                  recent_trades: List[Dict]) -> Dict:
        """
        分析市场情绪（参考llm_prompt_generator.py的实现）
        :return: 情绪分析结果
        """
        sentiment = {}
        
        # 订单簿压力分析
        if orderbook and 'bids' in orderbook and 'asks' in orderbook:
            bids = orderbook.get('bids', [])
            asks = orderbook.get('asks', [])
            
            if bids and asks:
                total_bid_volume = sum([float(bid[1]) for bid in bids[:10]])
                total_ask_volume = sum([float(ask[1]) for ask in asks[:10]])
                
                if total_bid_volume > total_ask_volume * 1.2:
                    sentiment['orderbook_pressure'] = "买盘明显强于卖盘"
                elif total_ask_volume > total_bid_volume * 1.2:
                    sentiment['orderbook_pressure'] = "卖盘明显强于买盘"
                else:
                    sentiment['orderbook_pressure'] = "买卖盘相对平衡"
                
                spread = float(asks[0][0]) - float(bids[0][0])
                sentiment['spread'] = spread
                
                if spread < 1:
                    sentiment['liquidity'] = "流动性极好"
                elif spread < 5:
                    sentiment['liquidity'] = "流动性良好"
                else:
                    sentiment['liquidity'] = "流动性一般"
        
        # 资金费率分析
        if funding_rate and 'funding_rate' in funding_rate:
            rate = funding_rate['funding_rate'] * 100
            if rate > 0.01:
                sentiment['funding_sentiment'] = "多头情绪积极(费率较高)"
            elif rate < -0.01:
                sentiment['funding_sentiment'] = "空头情绪占优(负费率)"
            else:
                sentiment['funding_sentiment'] = "多空相对平衡"
        
        # 爆仓数据分析
        if liquidations:
            long_liq = sum([liq.get('loss', 0) for liq in liquidations if liq.get('side') == 'buy'])
            short_liq = sum([liq.get('loss', 0) for liq in liquidations if liq.get('side') == 'sell'])
            
            if long_liq > short_liq * 1.5:
                sentiment['liquidation'] = "多头爆仓显著增加"
            elif short_liq > long_liq * 1.5:
                sentiment['liquidation'] = "空头爆仓显著增加"
            else:
                sentiment['liquidation'] = "多空爆仓相对均衡"
        
        # 成交分析
        if recent_trades:
            buy_volume = sum([float(t.get('size', 0)) for t in recent_trades if t.get('side') == 'buy'])
            sell_volume = sum([float(t.get('size', 0)) for t in recent_trades if t.get('side') == 'sell'])
            total_volume = buy_volume + sell_volume
            
            if total_volume > 0:
                buy_ratio = (buy_volume / total_volume) * 100
                sell_ratio = (sell_volume / total_volume) * 100
                
                sentiment['buy_ratio'] = buy_ratio
                sentiment['sell_ratio'] = sell_ratio
                
                if buy_volume > sell_volume * 1.5:
                    sentiment['trade_pressure'] = "主动买入占绝对优势"
                elif buy_volume > sell_volume * 1.2:
                    sentiment['trade_pressure'] = "主动买入占优"
                elif sell_volume > buy_volume * 1.5:
                    sentiment['trade_pressure'] = "主动卖出占绝对优势"
                elif sell_volume > buy_volume * 1.2:
                    sentiment['trade_pressure'] = "主动卖出占优"
                else:
                    sentiment['trade_pressure'] = "买卖相对平衡"
        
        return sentiment
    
    def _validate_decision(self, decision: Dict) -> bool:
        """验证决策格式"""
        required_fields = ['instId', 'decision', 'confidence', 'reasoning']
        
        for field in required_fields:
            if field not in decision:
                # 如果是 'hold' 决策，则 amount_usdt 不是必需的
                if decision.get('decision') == 'hold' and field == 'amount_usdt':
                    continue
                return False
        
        # 验证决策类型
        if decision['decision'] not in ['buy', 'sell', 'hold', 'long', 'short', 'close_long', 'close_short']:
            return False
        
        # 验证信心度
        if not (0 <= decision['confidence'] <= 1):
            return False
        
        # 对于非 'hold' 决策，验证 amount_usdt 或 margin_ratio
        if decision['decision'] != 'hold':
            if 'amount_usdt' not in decision and 'margin_ratio' not in decision:
                print(f"⚠️  决策 {decision['instId']} ({decision['decision']}) 缺少 'amount_usdt' 或 'margin_ratio'")
                return False
        
        return True
