"""
API交易管理器 - 永续合约版
- 通过OKX API与模拟盘交互，执行交易。
- 从API获取账户余额、持仓等信息。
- 使用双向持仓模式 (long_short_mode)
"""
import json
import time
from datetime import datetime
from typing import Dict, List, Optional
import os
from OKX_action import OKXTrader
from config import OKX_CONFIG

class ApiTrader:
    """API交易管理器 - 永续合约"""
    
    def __init__(self, log_file: str = "api_trades_swap.txt", use_demo: bool = True):
        """
        初始化
        :param log_file: 交易记录文件
        :param use_demo: 是否使用模拟盘 (True=模拟盘, False=实盘)
        """
        self.log_file = log_file
        self.trade_history = []
        
        # 初始化OKX Trader
        # flag='1' 代表使用模拟盘, flag='0' 代表实盘
        self.okx_trader = OKXTrader(
            api_key=OKX_CONFIG['api_key'],
            api_secret_key=OKX_CONFIG['api_secret_key'],
            passphrase=OKX_CONFIG['passphrase'],
            flag='1' if use_demo else '0'
        )
        
        # 设置持仓模式为双向持仓
        print("📋 初始化持仓模式...")
        self.okx_trader.set_position_mode(posMode='long_short_mode')
            
        self._load_history()
        print(f"✅ ApiTrader 初始化完成 ({'模拟盘' if use_demo else '实盘'})")

    def _log_trade(self, trade_record: Dict):
        """记录交易到文件"""
        with open(self.log_file, 'a', encoding='utf-8') as f:
            f.write(json.dumps(trade_record, ensure_ascii=False) + '\n')

    def _load_history(self):
        """加载历史交易记录"""
        if not os.path.exists(self.log_file):
            return
        try:
            with open(self.log_file, 'r', encoding='utf-8') as f:
                for line in f:
                    if line.strip():
                        trade = json.loads(line)
                        self.trade_history.append(trade)
            print(f"✅ 已加载 {len(self.trade_history)} 条历史API交易记录")
        except Exception as e:
            print(f"⚠️  加载API历史记录失败: {e}")

    def get_positions(self, instId: Optional[str] = None) -> List[Dict]:
        """
        获取当前所有持仓
        :param instId: 可选，指定产品ID
        :return: 持仓列表
        """
        result = self.okx_trader.get_positions(instType='SWAP', instId=instId)
        if result and result.get('code') == '0':
            positions = result.get('data', [])
            # 过滤掉持仓为0的记录
            return [pos for pos in positions if float(pos.get('pos', 0)) != 0]
        return []

    def get_position(self, instId: str, posSide: str) -> Optional[Dict]:
        """
        获取指定产品和方向的持仓
        :param instId: 产品ID，如 'BTC-USDT-SWAP'
        :param posSide: 持仓方向，'long' 或 'short'
        :return: 持仓信息字典，如果不存在返回None
        """
        positions = self.get_positions(instId=instId)
        for pos in positions:
            if pos['instId'] == instId and pos['posSide'] == posSide:
                return pos
        return None

    def get_balance(self) -> float:
        """获取USDT可用余额"""
        result = self.okx_trader.get_account_balance(ccy='USDT')
        if result and result.get('code') == '0':
            details = result['data'][0].get('details', [])
            if details:
                return float(details[0].get('availBal', 0))
        return 0.0

    def get_total_equity(self) -> float:
        """获取总权益 (USDT)"""
        result = self.okx_trader.get_account_balance(ccy='USDT')
        if result and result.get('code') == '0':
            if result['data']:
                return float(result['data'][0].get('totalEq', 0))
        return 0.0

    def get_unrealized_pnl(self) -> Dict[str, Dict]:
        """
        获取所有持仓的未实现盈亏 (直接从API获取)
        :return: 字典，key为"instId-posSide"，value为持仓详细信息
        """
        positions = self.get_positions()
        pnl_data = {}
        for pos in positions:
            key = f"{pos['instId']}-{pos['posSide']}"
            pnl_data[key] = {
                'instId': pos['instId'],
                'posSide': pos['posSide'],
                'unrealized_pnl': float(pos.get('upl') or 0),
                'unrealized_pnl_percent': (float(pos.get('uplRatio') or 0)) * 100,
                'current_price': float(pos.get('last') or 0),
                'avg_price': float(pos.get('avgPx') or 0),
                'amount': float(pos.get('pos') or 0),
                'leverage': int(float(pos.get('lever') or 1)),
                'margin': float(pos.get('imr') or 0)  # 初始保证金
            }
        return pnl_data
    
    def print_account_status(self):
        """打印账户状态"""
        print("\n" + "=" * 80)
        print("📊 账户状态")
        print("=" * 80)
        
        # 余额
        balance = self.get_balance()
        equity = self.get_total_equity()
        print(f"可用余额: ${balance:.2f} USDT")
        print(f"总权益:   ${equity:.2f} USDT")
        
        # 持仓
        positions = self.get_positions()
        print(f"\n当前持仓数: {len(positions)}")
        if positions:
            for pos in positions:
                avg_px = float(pos.get('avgPx', 0))
                upl = float(pos.get('upl', 0))
                upl_ratio = float(pos.get('uplRatio', 0)) * 100
                pos_size = float(pos.get('pos', 0))
                lever = pos.get('lever', '1')
                print(f"  - {pos['instId']} {pos['posSide'].upper()}: "
                      f"{pos_size} 张 @ ${avg_px:.2f} | "
                      f"杠杆: {lever}x | "
                      f"未实现盈亏: ${upl:.2f} ({upl_ratio:.2f}%)")
        print("=" * 80)

    def execute_trade(self, instId: str, action: str, leverage: str = '10',
                      amount_usdt: Optional[float] = None, size: Optional[str] = None,
                      reasoning: str = "", timestamp: datetime = None) -> dict:
        """
        执行永续合约交易
        :param instId: 合约ID，如 'BTC-USDT-SWAP'
        :param action: 'long' (开多), 'short' (开空), 'close_long' (平多), 'close_short' (平空)
        :param leverage: 杠杆倍数，字符串格式，默认'10'
        :param amount_usdt: (开仓用) 交易的USDT金额
        :param size: (平仓用) 交易数量（张数），字符串格式. 对于平仓,可以是'all'
        :param reasoning: 交易理由
        :param timestamp: 交易时间点 (用于记录)
        :return: 交易结果字典
        """
        trade_timestamp = timestamp.strftime('%Y-%m-%d %H:%M:%S') if timestamp else datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        
        print(f"\n{'='*80}")
        print(f"🚀 准备执行交易: {action.upper()} {instId} @ {leverage}x")
        if amount_usdt:
            print(f"   金额: {amount_usdt} USDT")
        if size:
            print(f"   数量: {size} 张")
        print(f"{'='*80}")
        
        if action in ['long', 'short']:
            if not amount_usdt:
                return {'status': 'error', 'message': '开仓操作必须提供 amount_usdt'}
            return self._open_position(trade_timestamp, instId, action, amount_usdt, leverage, reasoning)
        elif action in ['close_long', 'close_short']:
            if not size:
                return {'status': 'error', 'message': '平仓操作必须提供 size'}
            return self._close_position(trade_timestamp, instId, action, size, reasoning)
        else:
            error_msg = f'未知操作: {action}'
            print(f"❌ {error_msg}")
            return {'status': 'error', 'message': error_msg}

    def _open_position(self, timestamp: str, instId: str, action: str, amount_usdt: float, 
                       leverage: str, reasoning: str) -> dict:
        """
        处理开仓逻辑 (下单前获取最新价格并计算张数)
        :param timestamp: 时间戳字符串
        :param instId: 产品ID
        :param action: 'long' 或 'short'
        :param amount_usdt: 开仓的USDT金额
        :param leverage: 杠杆倍数
        :param reasoning: 交易理由
        :return: 交易结果
        """
        posSide = 'long' if action == 'long' else 'short'
        side = 'buy' if action == 'long' else 'sell'

        # 1. 下单前获取最新的价格和交易规则
        print("   Fetching latest ticker and rules before placing order...")
        ticker = self.okx_trader.get_ticker(instId)
        if not ticker or 'markPx' not in ticker:
            return {'status': 'error', 'message': f'无法在下单前获取最新的标记价格 for {instId}'}
        
        latest_price = float(ticker['markPx'])
        print(f"   最新标记价格: ${latest_price:.4f}")

        # 从config获取交易规则 (假设已通过其他方式加载到config.py)
        from config import TRADING_RULES
        rules = TRADING_RULES.get(instId)
        if not rules:
            return {'status': 'error', 'message': f'无法获取 {instId} 的交易规则'}
        
        ct_val = float(rules.get('ctVal', 1.0))
        min_sz = float(rules.get('minSz', 1.0))
        lot_sz = float(rules.get('lotSz', 1.0))

        # 2. 根据最新价格重新计算下单张数
        # 张数 = (投入的USDT金额) / (每张合约的价值)
        # 每张合约的价值 (USDT) = 合约面值(币) * 币的价格(USDT)
        if latest_price * ct_val == 0:
            return {'status': 'error', 'message': '计算合约价值时发生除零错误'}
            
        calculated_size = amount_usdt / (latest_price * ct_val)
        
        # 3. 调整张数以满足最小下单量和数量精度 (lotSz)
        if calculated_size < min_sz:
            print(f"⚠️  计算出的张数 {calculated_size:.4f} 小于最小下单量 {min_sz}。无法开仓。")
            return {'status': 'error', 'message': f'下单数量过小，小于最小下单量 {min_sz} 张'}

        # 向下取整到 lotSz 的倍数
        # 例如 lotSz=0.01, calculated_size=1.236 -> 1.23
        # 例如 lotSz=1, calculated_size=1.9 -> 1.0
        size_adjusted = (calculated_size // lot_sz) * lot_sz
        final_size_str = f"{size_adjusted:.8f}".rstrip('0').rstrip('.') # 转换为字符串并去除多余的0

        if float(final_size_str) < min_sz:
            print(f"⚠️  调整精度后的张数 {final_size_str} 小于最小下单量 {min_sz}。无法开仓。")
            return {'status': 'error', 'message': f'调整精度后下单数量过小，小于最小下单量 {min_sz} 张'}

        print(f"   计算张数: {calculated_size:.4f} -> 调整后: {final_size_str} 张")

        # 检查是否已有同方向持仓
        existing_pos = self.get_position(instId, posSide)
        if existing_pos:
            pos_size = float(existing_pos.get('pos', 0))
            print(f"⚠️  已存在 {posSide} 持仓: {pos_size} 张，将增加持仓")
        
        print(f"📋 开仓参数:")
        print(f"   产品: {instId}")
        print(f"   方向: {posSide.upper()} (side={side})")
        print(f"   数量: {final_size_str} 张 (基于 ${amount_usdt:.2f} USDT 和最新价格)")
        print(f"   杠杆: {leverage}x")
        print(f"   理由: {reasoning}")
        
        # 调用OKX API下单
        result = self.okx_trader.place_futures_order(
            instId=instId,
            tdMode='isolated',  # 逐仓模式
            side=side,          # 买入开多 / 卖出开空
            ordType='market',   # 市价单
            sz=final_size_str,  # 张数
            lever=leverage,     # 杠杆
            posSide=posSide     # 双向持仓模式 - 持仓方向
        )
        
        if result and result.get('code') == '0':
            order_id = result['data'][0].get('ordId')
            client_order_id = result['data'][0].get('clOrdId')
            
            trade_record = {
                'timestamp': timestamp,
                'instId': instId,
                'action': action,
                'posSide': posSide,
                'side': side,
                'size': final_size_str,
                'amount_usdt': amount_usdt,
                'price_at_order': latest_price,
                'leverage': leverage,
                'reasoning': reasoning,
                'orderId': order_id,
                'clOrdId': client_order_id,
                'status': 'opened'
            }
            
            self.trade_history.append(trade_record)
            self._log_trade(trade_record)
            
            print(f"✅ 开仓成功!")
            print(f"   订单ID: {order_id}")
            
            # 等待订单成交
            print("   ⏳ 等待2秒让订单成交...")
            time.sleep(2)
            
            # 显示最新持仓
            updated_pos = self.get_position(instId, posSide)
            if updated_pos:
                pos_size = float(updated_pos.get('pos', 0))
                avg_px = float(updated_pos.get('avgPx', 0))
                print(f"   持仓已更新: {pos_size} 张 @ ${avg_px:.4f}")
            
            return {
                'status': 'success',
                'message': '开仓成功',
                'trade_record': trade_record,
                'order_id': order_id
            }
        else:
            error_msg = result.get('msg', '未知错误') if result else '无API返回'
            print(f"❌ 开仓失败: {error_msg}")
            if result and result.get('data'):
                print(f"   详细信息: {result['data']}")
            return {
                'status': 'error',
                'message': f"开仓失败: {error_msg}",
                'raw_result': result
            }

    def _close_position(self, timestamp: str, instId: str, action: str, size: str, 
                        reasoning: str) -> dict:
        """
        处理平仓逻辑
        :param timestamp: 时间戳字符串
        :param instId: 产品ID
        :param action: 'close_long' 或 'close_short'
        :param size: 平仓数量（张数），如果为'all'则平掉所有持仓
        :param reasoning: 交易理由
        :return: 交易结果
        """
        # 确定平仓方向
        posSide = 'long' if action == 'close_long' else 'short'
        side = 'sell' if action == 'close_long' else 'buy'
        
        # 检查是否存在持仓
        existing_pos = self.get_position(instId, posSide)
        
        if not existing_pos:
            error_msg = f'不存在 {posSide} 持仓，无法平仓'
            print(f"❌ {error_msg}")
            return {'status': 'error', 'message': error_msg}
        
        current_pos_size = float(existing_pos.get('pos', 0))
        avg_px = float(existing_pos.get('avgPx', 0))
        upl = float(existing_pos.get('upl', 0))
        
        print(f"📋 当前持仓:")
        print(f"   {instId} {posSide.upper()}: {current_pos_size} 张")
        print(f"   均价: ${avg_px:.4f}")
        print(f"   未实现盈亏: ${upl:.2f}")
        
        # 确定平仓数量
        if size.lower() == 'all' or float(size) >= current_pos_size:
            close_size = str(int(current_pos_size)) if current_pos_size.is_integer() else str(current_pos_size)
            print(f"   平仓数量: {close_size} 张 (全部)")
        else:
            close_size = size
            print(f"   平仓数量: {close_size} 张 (部分)")
        
        # 获取最新价格用于记录
        ticker = self.okx_trader.get_ticker(instId)
        latest_price = float(ticker['markPx']) if ticker and 'markPx' in ticker else None
        if latest_price:
            print(f"   平仓时最新标记价格: ${latest_price:.4f}")

        print(f"\n📋 平仓参数:")
        print(f"   产品: {instId}")
        print(f"   方向: {posSide.upper()} (side={side})")
        print(f"   数量: {close_size} 张")
        print(f"   理由: {reasoning}")
        
        # 调用OKX API下单
        result = self.okx_trader.place_futures_order(
            instId=instId,
            tdMode='isolated',  # 逐仓模式
            side=side,          # 卖出平多 / 买入平空
            ordType='market',   # 市价单
            sz=close_size,      # 张数
            posSide=posSide     # 双向持仓模式 - 持仓方向
        )
        
        if result and result.get('code') == '0':
            order_id = result['data'][0].get('ordId')
            client_order_id = result['data'][0].get('clOrdId')
            
            trade_record = {
                'timestamp': timestamp,
                'instId': instId,
                'action': action,
                'posSide': posSide,
                'side': side,
                'size': close_size,
                'avg_px_before': avg_px,
                'upl_before': upl,
                'price_at_order': latest_price,
                'reasoning': reasoning,
                'orderId': order_id,
                'clOrdId': client_order_id,
                'status': 'closed'
            }
            
            self.trade_history.append(trade_record)
            self._log_trade(trade_record)
            
            print(f"✅ 平仓成功!")
            print(f"   订单ID: {order_id}")
            
            # 等待订单成交
            print("   ⏳ 等待2秒让订单成交...")
            time.sleep(2)
            
            # 显示最新持仓
            updated_pos = self.get_position(instId, posSide)
            if updated_pos:
                remaining_size = float(updated_pos.get('pos', 0))
                print(f"   剩余持仓: {remaining_size} 张")
            else:
                print(f"   ✅ 持仓已完全平仓")
            
            return {
                'status': 'success',
                'message': '平仓成功',
                'trade_record': trade_record,
                'order_id': order_id
            }
        else:
            error_msg = result.get('msg', '未知错误') if result else '无API返回'
            print(f"❌ 平仓失败: {error_msg}")
            if result and result.get('data'):
                print(f"   详细信息: {result['data']}")
            return {
                'status': 'error',
                'message': f"平仓失败: {error_msg}",
                'raw_result': result
            }

    def get_performance_summary(self) -> dict:
        """
        获取绩效摘要 (基于API数据和交易记录)
        :return: 绩效摘要字典
        """
        total_equity = self.get_total_equity()
        available_balance = self.get_balance()
        positions = self.get_positions()
        
        # 计算未实现盈亏总和
        total_unrealized_pnl = sum(float(pos.get('upl', 0)) for pos in positions)
        
        # 统计交易次数
        open_trades = [t for t in self.trade_history if t.get('status') == 'opened']
        close_trades = [t for t in self.trade_history if t.get('status') == 'closed']
        
        summary = {
            'total_trades': len(self.trade_history),
            'open_trades': len(open_trades),
            'close_trades': len(close_trades),
            'current_total_equity': total_equity,
            'available_balance': available_balance,
            'active_positions': len(positions),
            'total_unrealized_pnl': total_unrealized_pnl
        }
        
        return summary
    
    def print_performance_summary(self):
        """打印绩效摘要"""
        summary = self.get_performance_summary()
        
        print("\n" + "=" * 80)
        print("📈 绩效摘要")
        print("=" * 80)
        print(f"总交易次数:     {summary['total_trades']}")
        print(f"  - 开仓次数:   {summary['open_trades']}")
        print(f"  - 平仓次数:   {summary['close_trades']}")
        print(f"当前活跃持仓:   {summary['active_positions']}")
        print(f"总权益:         ${summary['current_total_equity']:.2f} USDT")
        print(f"可用余额:       ${summary['available_balance']:.2f} USDT")
        print(f"未实现盈亏总和: ${summary['total_unrealized_pnl']:.2f} USDT")
        print("=" * 80)
