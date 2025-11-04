"""
配置文件模板
存储API密钥和系统配置
"""

# OKX API配置
# 请在此处填入你的API信息
OKX_CONFIG = {
    'api_key': 'YOUR_API_KEY_HERE',
    'api_secret_key': 'YOUR_API_SECRET_KEY_HERE',
    'passphrase': 'YOUR_PASSPHRASE_HERE',
    'flag': '1',  # '1' = 模拟盘, '0' = 实盘
}

# LLM API配置
LLM_CONFIG = {
    'provider': 'openai',  # 'openai', 'anthropic', 'ollama'
    'api_key': 'YOUR_LLM_API_KEY_HERE',  # 填入你的LLM API Key
    'api_base': 'https://api.deepseek.com',  # API基础URL
    'model': 'deepseek-reasoner',  # 'gpt-4', 'gpt-3.5-turbo', 'claude-3-opus-20240229', 'llama3.1:70b'
    'temperature': 1.0,  # 降低随机性,提高一致性
    'max_tokens': 40000,  # 增加到40000以支持更详细的分析和输出
}

SUMMARY_PERIOD = 12  # 每N次LLM调用做一次阶段性总结

# 交易配置
TRADING_CONFIG = {
    'default_risk_amount': None,  # 不限制，由LLM自由决定
    'max_position_size': None,  # 不限制，由LLM自由决定
    'stop_loss_pct': 0.02,  # 止损百分比(2%)
    'take_profit_pct': 0.04,  # 止盈百分比(4%)
    'max_daily_trades': None,  # 不限制交易次数，由LLM自由决定
}

# 数据配置
DATA_CONFIG = {
    # OKX API单次最多返回100根，所以需要多次请求来获取足够的数据
    'candles_1h_limit': 100,  # 1小时K线: 最多100根（单次请求限制）
    'candles_1h_total': 60,  # 1小时K线总共需要: 250根 = 约10天（用于计算EMA200，需要至少200根）
    'candles_15m_limit': 100,  # 15分钟K线: 最多100根（单次请求限制）
    'candles_15m_total': 100,  # 15分钟K线总共需要: 100根 = 25小时
    'candles_1m_limit': 120,  # 1分钟K线: 最多100根（单次请求限制）
    'candles_1m_total': 120,  # 1分钟K线总共需要: 120根 = 2小时
    
    # 订单簿深度
    'orderbook_depth': 10,
    
    # 最近成交数量
    'recent_trades_limit': 100,
    
    # 技术指标显示数量
    'display_candles_1h': 12,  # 显示最近12根1小时K线
    'display_candles_15m': 24,  # 显示最近24根15分钟K线
    'display_candles_1m': 30,  # 显示最近30根1分钟K线
}

# 技术指标配置
INDICATOR_CONFIG = {
    # EMA周期
    'ema_periods': [12, 26, 50],
    
    # RSI周期
    'rsi_period': 14,
    
    # MACD参数
    'macd_fast': 12,
    'macd_slow': 26,
    'macd_signal': 9,
    
    # 布林带参数
    'bb_period': 20,
    'bb_std': 2.0,
    
    # ATR周期
    'atr_period': 14,
    
    # 成交量分布区间数
    'volume_profile_bins': 10,
}

# 监控的交易对
WATCH_LIST = [
    'BTC-USDT-SWAP',
    'ETH-USDT-SWAP',
    'SOL-USDT-SWAP',
    'BNB-USDT-SWAP', 
    'DOGE-USDT-SWAP', 
    'XRP-USDT-SWAP', 
    'BCH-USDT-SWAP'
]

# 交易规则配置（从OKX获取，包含最小下单量和精度）
TRADING_RULES = {
    'BTC-USDT-SWAP': {
        'baseCcy': '',  # 基础货币
        'quoteCcy': '',  # 计价货币
        'minSz': 0.01,  # 最小下单数量(张)
        'lotSz': 0.01,  # 下单数量精度(张)
        'tickSz': 0.1,  # 价格精度
        'ctVal': 0.01,  # 1张合约代表的币数量
        'ctValCcy': 'BTC',  # 合约面值计价货币
        'ctMult': 1.0,  # 合约乘数
    },
    'ETH-USDT-SWAP': {
        'baseCcy': '',  # 基础货币
        'quoteCcy': '',  # 计价货币
        'minSz': 0.01,  # 最小下单数量(张)
        'lotSz': 0.01,  # 下单数量精度(张)
        'tickSz': 0.01,  # 价格精度
        'ctVal': 0.1,  # 1张合约代表的币数量
        'ctValCcy': 'ETH',  # 合约面值计价货币
        'ctMult': 1.0,  # 合约乘数
    },
    'SOL-USDT-SWAP': {
        'baseCcy': '',  # 基础货币
        'quoteCcy': '',  # 计价货币
        'minSz': 0.01,  # 最小下单数量(张)
        'lotSz': 0.01,  # 下单数量精度(张)
        'tickSz': 0.01,  # 价格精度
        'ctVal': 1.0,  # 1张合约代表的币数量
        'ctValCcy': 'SOL',  # 合约面值计价货币
        'ctMult': 1.0,  # 合约乘数
    },
    'BNB-USDT-SWAP': {
        'baseCcy': '',  # 基础货币
        'quoteCcy': '',  # 计价货币
        'minSz': 1.0,  # 最小下单数量(张)
        'lotSz': 1.0,  # 下单数量精度(张)
        'tickSz': 0.1,  # 价格精度
        'ctVal': 0.01,  # 1张合约代表的币数量
        'ctValCcy': 'BNB',  # 合约面值计价货币
        'ctMult': 1.0,  # 合约乘数
    },
    'DOGE-USDT-SWAP': {
        'baseCcy': '',  # 基础货币
        'quoteCcy': '',  # 计价货币
        'minSz': 0.01,  # 最小下单数量(张)
        'lotSz': 0.01,  # 下单数量精度(张)
        'tickSz': 5e-05,  # 价格精度
        'ctVal': 1000.0,  # 1张合约代表的币数量
        'ctValCcy': 'DOGE',  # 合约面值计价货币
        'ctMult': 1.0,  # 合约乘数
    },
    'XRP-USDT-SWAP': {
        'baseCcy': '',  # 基础货币
        'quoteCcy': '',  # 计价货币
        'minSz': 0.01,  # 最小下单数量(张)
        'lotSz': 0.01,  # 下单数量精度(张)
        'tickSz': 0.0001,  # 价格精度
        'ctVal': 100.0,  # 1张合约代表的币数量
        'ctValCcy': 'XRP',  # 合约面值计价货币
        'ctMult': 1.0,  # 合约乘数
    },
    'BCH-USDT-SWAP': {
        'baseCcy': '',  # 基础货币
        'quoteCcy': '',  # 计价货币
        'minSz': 0.1,  # 最小下单数量(张)
        'lotSz': 0.1,  # 下单数量精度(张)
        'tickSz': 0.1,  # 价格精度
        'ctVal': 0.1,  # 1张合约代表的币数量
        'ctValCcy': 'BCH',  # 合约面值计价货币
        'ctMult': 1.0,  # 合约乘数
    },
}

# 日志配置
LOG_CONFIG = {
    'log_level': 'INFO',
    'log_file': 'trading_bot.log',
    'save_prompts': True,  # 是否保存生成的提示词
    'prompt_dir': 'prompts',  # 提示词保存目录
}
