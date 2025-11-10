"""
交易精度管理模块
通过OKX API获取并管理交易对的价格精度和数量精度
确保所有交易符合交易所规则
"""
from typing import Dict, Optional
import json
import os
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_DOWN


class TradingPrecision:
    """交易精度管理器"""
    
    def __init__(self, collector=None, cache_file: str = 'cache/trading_precision.json', cache_hours: int = 24):
        """
        初始化精度管理器
        :param collector: MarketDataCollector实例
        :param cache_file: 精度缓存文件路径
        :param cache_hours: 缓存有效期（小时）
        """
        self.collector = collector
        self.cache_file = cache_file
        self.cache_hours = cache_hours
        self.precision_data = {}  # {instId: {'tickSz': float, 'lotSz': float, 'minSz': float}}
        
        # 加载缓存
        self._load_cache()
    
    def _load_cache(self):
        """从缓存文件加载精度数据"""
        if os.path.exists(self.cache_file):
            try:
                with open(self.cache_file, 'r', encoding='utf-8') as f:
                    cache_data = json.load(f)
                
                # 检查缓存是否过期
                cache_time = datetime.fromisoformat(cache_data.get('timestamp', '2000-01-01'))
                if datetime.now() - cache_time < timedelta(hours=self.cache_hours):
                    self.precision_data = cache_data.get('data', {})
                    print(f"✅ 已加载 {len(self.precision_data)} 个交易对的精度缓存")
                else:
                    print(f"⚠️  精度缓存已过期，将重新获取")
            except Exception as e:
                print(f"⚠️  加载精度缓存失败: {e}")
    
    def _save_cache(self):
        """保存精度数据到缓存文件"""
        try:
            # 确保cache目录存在
            os.makedirs(os.path.dirname(self.cache_file), exist_ok=True)
            
            cache_data = {
                'timestamp': datetime.now().isoformat(),
                'data': self.precision_data
            }
            
            with open(self.cache_file, 'w', encoding='utf-8') as f:
                json.dump(cache_data, f, ensure_ascii=False, indent=2)
            
            print(f"✅ 精度数据已缓存到 {self.cache_file}")
        except Exception as e:
            print(f"⚠️  保存精度缓存失败: {e}")
    
    def fetch_instrument_info(self, instId: str) -> Optional[Dict]:
        """
        通过API获取交易对的精度信息
        :param instId: 交易对ID (如 BTC-USDT 或 BTC-USDT-SWAP)
        :return: 精度信息字典
        """
        if not self.collector:
            print("⚠️  未提供MarketDataCollector实例，无法获取精度信息")
            return None
        
        try:
            # 根据instId判断产品类型
            # SWAP合约以-SWAP结尾，现货不带-SWAP
            if instId.endswith('-SWAP'):
                inst_type = 'SWAP'
            else:
                inst_type = 'SPOT'
            
            # 使用OKX API获取instruments信息
            result = self.collector.public_api.get_instruments(
                instType=inst_type,
                instId=instId
            )
            
            if result.get('code') == '0' and result.get('data'):
                instrument = result['data'][0]
                
                precision_info = {
                    'instType': inst_type,  # 记录产品类型
                    'tickSz': float(instrument.get('tickSz', '0.01')),  # 价格最小变动单位
                    'lotSz': float(instrument.get('lotSz', '0.00001')),  # 数量最小变动单位
                    'minSz': float(instrument.get('minSz', '0.001')),  # 最小下单数量
                    'ctVal': instrument.get('ctVal', '1') if instrument.get('ctVal') else '1',  # 合约面值（现货为1）
                    'ctValCcy': instrument.get('ctValCcy', ''),  # 合约面值币种
                }
                
                print(f"✅ {instId} ({inst_type}) 精度信息: tickSz={precision_info['tickSz']}, "
                      f"lotSz={precision_info['lotSz']}, minSz={precision_info['minSz']}")
                
                return precision_info
            else:
                print(f"⚠️  获取{instId}精度信息失败: {result}")
                return None
                
        except Exception as e:
            print(f"❌ 获取{instId}精度信息出错: {e}")
            return None
    
    def get_precision(self, instId: str) -> Dict:
        """
        获取交易对精度（优先使用缓存）
        :param instId: 交易对ID
        :return: 精度信息字典
        """
        # 检查缓存
        if instId in self.precision_data:
            return self.precision_data[instId]
        
        # 从API获取
        precision_info = self.fetch_instrument_info(instId)
        
        if precision_info:
            self.precision_data[instId] = precision_info
            self._save_cache()
            return precision_info
        else:
            # 返回默认精度
            print(f"⚠️  使用{instId}的默认精度")
            default_precision = {
                'tickSz': 0.01,
                'lotSz': 0.00001,
                'minSz': 0.001
            }
            return default_precision
    
    def format_price(self, instId: str, price: float) -> float:
        """
        根据交易对精度格式化价格
        :param instId: 交易对ID
        :param price: 原始价格
        :return: 格式化后的价格
        """
        precision = self.get_precision(instId)
        tick_size = precision['tickSz']
        
        # 使用Decimal避免浮点数精度问题
        price_decimal = Decimal(str(price))
        tick_decimal = Decimal(str(tick_size))
        
        # 将价格调整为tickSz的整数倍
        multiplier = (price_decimal / tick_decimal).quantize(Decimal('1'), rounding=ROUND_DOWN)
        formatted_price = float(multiplier * tick_decimal)
        
        return formatted_price
    
    def format_size(self, instId: str, size: float) -> float:
        """
        根据交易对精度格式化数量
        :param instId: 交易对ID
        :param size: 原始数量
        :return: 格式化后的数量
        """
        precision = self.get_precision(instId)
        lot_size = precision['lotSz']
        min_size = precision['minSz']
        
        # 使用Decimal避免浮点数精度问题
        size_decimal = Decimal(str(size))
        lot_decimal = Decimal(str(lot_size))
        min_decimal = Decimal(str(min_size))
        
        # 将数量调整为lotSz的整数倍
        multiplier = (size_decimal / lot_decimal).quantize(Decimal('1'), rounding=ROUND_DOWN)
        formatted_size = float(multiplier * lot_decimal)
        
        # 确保不小于最小数量
        if formatted_size < min_size:
            formatted_size = min_size
        
        return formatted_size
    
    def validate_order(self, instId: str, size: float, price: float) -> tuple:
        """
        验证订单参数是否符合交易规则
        :param instId: 交易对ID
        :param size: 交易数量
        :param price: 交易价格
        :return: (是否有效, 错误信息)
        """
        precision = self.get_precision(instId)
        
        # 检查数量是否符合精度
        lot_size = precision['lotSz']
        min_size = precision['minSz']
        
        if size < min_size:
            return False, f"数量{size}小于最小值{min_size}"
        
        # 检查数量是否为lotSz的整数倍（使用更宽松的容差）
        # 计算应该是lotSz的多少倍
        multiplier = round(size / lot_size)
        expected_size = multiplier * lot_size
        tolerance = lot_size * 0.1  # 10%容差
        
        if abs(size - expected_size) > tolerance:
            return False, f"数量{size}不符合精度要求(lotSz={lot_size})"
        
        # 检查价格是否符合精度（使用更宽松的容差）
        tick_size = precision['tickSz']
        price_multiplier = round(price / tick_size)
        expected_price = price_multiplier * tick_size
        price_tolerance = tick_size * 0.1  # 10%容差
        
        if abs(price - expected_price) > price_tolerance:
            return False, f"价格{price}不符合精度要求(tickSz={tick_size})"
        
        # 检查最小交易金额（通常为10 USDT）
        min_notional = 10.0
        total_value = size * price
        if total_value < min_notional:
            return False, f"交易金额${total_value:.2f}小于最小值${min_notional}"
        
        return True, "OK"
    
    def calculate_size_from_usdt(self, instId: str, usdt_amount: float, price: float) -> float:
        """
        根据USDT金额计算币数量（考虑精度）
        :param instId: 交易对ID
        :param usdt_amount: USDT金额
        :param price: 当前价格
        :return: 格式化后的币数量
        """
        # 计算原始数量
        raw_size = usdt_amount / price
        
        # 格式化数量
        formatted_size = self.format_size(instId, raw_size)
        
        return formatted_size
    
    def get_min_trade_usdt(self, instId: str, current_price: float = None) -> float:
        """
        获取最小交易金额（USDT）
        :param instId: 交易对ID
        :param current_price: 当前价格（用于更精确计算）
        :return: 最小交易金额
        """
        precision = self.get_precision(instId)
        min_size = precision['minSz']
        
        # 最小交易金额一般为10 USDT
        min_notional = 10.0
        
        # 如果提供了价格，确保最小数量对应的金额不小于最小交易金额
        if current_price:
            min_value_from_size = min_size * current_price
            return max(min_notional, min_value_from_size)
        
        return min_notional
    
    def batch_fetch_precision(self, instId_list: list):
        """
        批量获取多个交易对的精度信息
        :param instId_list: 交易对列表
        """
        print(f"\n{'='*80}")
        print(f"开始获取 {len(instId_list)} 个交易对的精度信息...")
        print(f"{'='*80}")
        
        success_count = 0
        for instId in instId_list:
            if instId not in self.precision_data:
                precision_info = self.fetch_instrument_info(instId)
                if precision_info:
                    self.precision_data[instId] = precision_info
                    success_count += 1
            else:
                print(f"✅ {instId} 已有缓存")
                success_count += 1
        
        # 保存缓存
        if success_count > 0:
            self._save_cache()
        
        print(f"\n{'='*80}")
        print(f"✅ 精度信息获取完成! 成功: {success_count}/{len(instId_list)}")
        print(f"{'='*80}\n")
    
    def print_precision_table(self, instId_list: list = None):
        """
        打印精度信息表格
        :param instId_list: 交易对列表（None则打印全部）
        """
        if instId_list is None:
            instId_list = list(self.precision_data.keys())
        
        print(f"\n{'='*80}")
        print(f"{'交易对':<20} {'价格精度(tickSz)':<20} {'数量精度(lotSz)':<20} {'最小数量(minSz)':<20}")
        print(f"{'='*80}")
        
        for instId in instId_list:
            if instId in self.precision_data:
                info = self.precision_data[instId]
                print(f"{instId:<20} {info['tickSz']:<20} {info['lotSz']:<20} {info['minSz']:<20}")
        
        print(f"{'='*80}\n")


# 全局精度管理器实例（延迟初始化）
_precision_manager = None


def get_precision_manager(collector=None):
    """
    获取全局精度管理器实例
    :param collector: MarketDataCollector实例
    :return: TradingPrecision实例
    """
    global _precision_manager
    if _precision_manager is None:
        _precision_manager = TradingPrecision(collector)
    return _precision_manager


def format_price(instId: str, price: float, collector=None) -> float:
    """
    格式化价格（快捷函数）
    :param instId: 交易对ID
    :param price: 原始价格
    :param collector: MarketDataCollector实例
    :return: 格式化后的价格
    """
    manager = get_precision_manager(collector)
    return manager.format_price(instId, price)


def format_size(instId: str, size: float, collector=None) -> float:
    """
    格式化数量（快捷函数）
    :param instId: 交易对ID
    :param size: 原始数量
    :param collector: MarketDataCollector实例
    :return: 格式化后的数量
    """
    manager = get_precision_manager(collector)
    return manager.format_size(instId, size)


def validate_order(instId: str, size: float, price: float, collector=None) -> tuple:
    """
    验证订单（快捷函数）
    :param instId: 交易对ID
    :param size: 交易数量
    :param price: 交易价格
    :param collector: MarketDataCollector实例
    :return: (是否有效, 错误信息)
    """
    manager = get_precision_manager(collector)
    return manager.validate_order(instId, size, price)


def calculate_size_from_usdt(instId: str, usdt_amount: float, price: float, collector=None) -> float:
    """
    根据USDT金额计算币数量（快捷函数）
    :param instId: 交易对ID
    :param usdt_amount: USDT金额
    :param price: 当前价格
    :param collector: MarketDataCollector实例
    :return: 格式化后的币数量
    """
    manager = get_precision_manager(collector)
    return manager.calculate_size_from_usdt(instId, usdt_amount, price)


def get_min_trade_usdt(instId: str, current_price: float = None, collector=None) -> float:
    """
    获取最小交易金额（快捷函数）
    :param instId: 交易对ID
    :param current_price: 当前价格
    :param collector: MarketDataCollector实例
    :return: 最小交易金额
    """
    manager = get_precision_manager(collector)
    return manager.get_min_trade_usdt(instId, current_price)


if __name__ == '__main__':
    # 测试精度管理器
    from market_data_collector import MarketDataCollector
    from config import OKX_CONFIG, WATCH_LIST
    
    # 初始化采集器
    collector = MarketDataCollector(**OKX_CONFIG)
    
    # 创建精度管理器
    precision_mgr = TradingPrecision(collector)
    
    # 批量获取精度信息
    precision_mgr.batch_fetch_precision(WATCH_LIST)
    
    # 打印精度表格
    precision_mgr.print_precision_table(WATCH_LIST)
    
    # 测试格式化功能
    test_instId = 'BTC-USDT'
    test_price = 67234.5678
    test_size = 0.0012345
    
    print(f"\n{'='*80}")
    print(f"测试 {test_instId} 的格式化功能")
    print(f"{'='*80}")
    print(f"原始价格: ${test_price}")
    print(f"格式化价格: ${precision_mgr.format_price(test_instId, test_price)}")
    print(f"\n原始数量: {test_size}")
    print(f"格式化数量: {precision_mgr.format_size(test_instId, test_size)}")
    
    # 测试验证功能
    formatted_price = precision_mgr.format_price(test_instId, test_price)
    formatted_size = precision_mgr.format_size(test_instId, test_size)
    is_valid, msg = precision_mgr.validate_order(test_instId, formatted_size, formatted_price)
    print(f"\n订单验证: {'✅ 通过' if is_valid else '❌ 失败'} - {msg}")
    
    # 测试USDT金额计算
    usdt_amount = 100
    size_from_usdt = precision_mgr.calculate_size_from_usdt(test_instId, usdt_amount, formatted_price)
    print(f"\n${usdt_amount} USDT @ ${formatted_price} = {size_from_usdt} BTC")
    
    print(f"{'='*80}\n")
