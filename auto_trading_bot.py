"""
自动交易主控程序 - 永续合约版
- 每10分钟采集数据,调用LLM,执行交易决策
- 每10次交易后总结经验,优化提示词
"""
import time
import json
from datetime import datetime
from typing import Dict, List
from llm_decision_engine import LLMDecisionEngine
from virtual_trader import VirtualTrader
from trading_summarizer import TradingSummarizer
from config import LLM_CONFIG, OKX_CONFIG, WATCH_LIST
from market_data_collector import MarketDataCollector
from trading_precision import get_precision_manager


class AutoTradingBot:
    """自动交易机器人 - 永续合约版"""
    
    def __init__(self, is_virtual: bool = True, initial_balance: float = 1000.0):
        """
        初始化
        :param is_virtual: True=虚拟交易, False=实盘
        :param initial_balance: 初始资金(虚拟模式)
        """
        self.is_virtual = is_virtual
        
        print(f"\n{'='*80}")
        print(f"🚀 初始化永续合约交易机器人...")
        print(f"   模式: {'🎮 虚拟交易' if is_virtual else '💰 实盘交易'}")
        print(f"{'='*80}\n")
        
        self.collector = MarketDataCollector(**OKX_CONFIG)
        
        print("📊 预加载交易对精度信息...")
        self.precision_manager = get_precision_manager(self.collector)
        self.precision_manager.batch_fetch_precision(WATCH_LIST)
        
        self.llm_engine = LLMDecisionEngine(**LLM_CONFIG)
        self.trader = VirtualTrader(
            initial_balance=initial_balance,
            collector=self.collector,
            log_file="virtual_trades_swap.txt"
        )
        self.summarizer = TradingSummarizer(self.llm_engine)
        
        self.trades_since_last_summary = 0
        
        print("✅ 所有模块初始化完成!\n")

    def _collect_market_data(self) -> Dict:
        """收集市场数据"""
        all_pairs_data = []
        current_positions = self.trader.get_positions()
        
        # 从持仓和关注列表中获取所有需要查询的instId
        inst_ids_in_positions = {pos['instId'] for pos in current_positions}
        inst_ids_to_fetch = set(WATCH_LIST) | inst_ids_in_positions

        for instId in inst_ids_to_fetch:
            try:
                pair_data = self.collector.get_data_for_llm(instId)
                all_pairs_data.append(pair_data)
            except Exception as e:
                print(f"  - ❌ 采集 {instId} 数据失败: {e}")
                all_pairs_data.append({"instId": instId, "status": "error", "message": str(e)})

        # 获取最新的持仓和盈亏
        current_prices = {
            pair['instId']: pair['current_price'] 
            for pair in all_pairs_data if pair.get('status') == 'success'
        }
        positions_with_pnl = self.trader.get_unrealized_pnl(current_prices)

        return {
            "timestamp": datetime.now().isoformat(),
            "trading_pairs": all_pairs_data,
            "open_positions": list(positions_with_pnl.values()),
            "available_balance_usdt": self.trader.get_balance(),
            "total_equity_usdt": self.trader.get_total_equity(current_prices)
        }

    def run_trading_cycle(self):
        """运行一次交易周期"""
        print(f"\n{'='*80}")
        print(f"⏰ 开始新一轮交易周期: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"{'='*80}")
        
        try:
            # 1. 采集数据
            print(f"\n📊 步骤1: 采集市场数据...")
            market_data = self._collect_market_data()
            
            # 动态添加提示词
            enhanced_instruction = self.summarizer.get_current_prompt_template()
            market_data['system_instruction'] = enhanced_instruction
            
            # 保存数据快照
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            data_file = f"cache/market_data_swap_{timestamp}.json"
            with open(data_file, 'w', encoding='utf-8') as f:
                json.dump(market_data, f, ensure_ascii=False, indent=4)
            print(f"   市场数据已保存至 {data_file}")

            # 2. 调用LLM
            print(f"\n🤖 步骤2: 调用LLM分析...")
            decisions = self.llm_engine.call_llm(market_data)
            
            if not decisions:
                print("⚠️  LLM未返回任何交易决策")
                return
            
            print(f"\n✅ LLM返回 {len(decisions)} 个交易决策:")
            for i, d in enumerate(decisions, 1):
                print(f"   {i}. {d['instId']}: {d['decision'].upper()} "
                      f"(杠杆: {d.get('leverage', 'N/A')}, 保证金比例: {d.get('margin_ratio', 'N/A')})")
            
            # 3. 执行决策
            print(f"\n💹 步骤3: 执行交易决策...")
            self.execute_decisions(decisions, market_data)
            
            # 4. 显示账户状态
            self.show_account_status(market_data)
            
            print(f"\n{'='*80}\n✅ 交易周期完成!\n{'='*80}\n")
            
        except Exception as e:
            print(f"\n❌ 交易周期出错: {e}")
            import traceback
            traceback.print_exc()
    
    def execute_decisions(self, decisions: list, market_data: Dict):
        """执行LLM的交易决策"""
        for decision in decisions:
            try:
                instId = decision['instId']
                action = decision['decision']
                
                if action == 'hold':
                    continue
                
                current_price = self._get_current_price(instId, market_data)
                if current_price is None:
                    print(f"⚠️  {instId} 无法获取当前价格,跳过")
                    continue
                
                # 开仓逻辑
                if action in ['long', 'short']:
                    margin_ratio = decision.get('margin_ratio', 0)
                    leverage = decision.get('leverage', 1)
                    reasoning = decision.get('reasoning', '')
                    
                    if margin_ratio <= 0 or leverage < 1:
                        continue
                        
                    # 根据保证金比例计算投入的USDT
                    amount_usdt = self.trader.get_balance() * margin_ratio
                    
                    result = self.trader.execute_trade(
                        instId=instId, action=action, amount_usdt=amount_usdt,
                        leverage=leverage, current_price=current_price, reasoning=reasoning
                    )
                
                # 平仓逻辑
                elif action in ['close_long', 'close_short']:
                    reasoning = decision.get('reasoning', '')
                    # 默认全平
                    close_ratio = decision.get('close_ratio', 1.0)
                    
                    pos_key = f"{instId}-{'long' if action == 'close_long' else 'short'}"
                    target_pos = next((p for p in self.trader.get_positions() if f"{p['instId']}-{p['posSide']}" == pos_key), None)

                    if not target_pos:
                        print(f"⚠️  找不到要平仓的仓位: {pos_key}")
                        continue
                    
                    # 要平仓的价值 = 仓位数量 * 当前价格 * 平仓比例
                    amount_usdt_to_close = target_pos['amount'] * current_price * close_ratio
                    
                    result = self.trader.execute_trade(
                        instId=instId, action=action, amount_usdt=amount_usdt_to_close,
                        leverage=0, current_price=current_price, reasoning=reasoning
                    )
                else:
                    continue

                if result.get('status') == 'success':
                    print(f"✅ 交易成功!")
                    self.trades_since_last_summary += 1
                else:
                    print(f"❌ 交易失败: {result.get('message', '')}")
                
            except Exception as e:
                print(f"❌ 执行决策失败: {e}")
                continue
    
    def _get_current_price(self, instId: str, market_data: Dict) -> float:
        """从市场数据中获取当前价格"""
        for pair in market_data.get('trading_pairs', []):
            if pair.get('instId') == instId and pair.get('status') == 'success':
                return pair.get('current_price')
        return None
    
    def show_account_status(self, market_data: Dict):
        """显示账户状态"""
        print(f"\n{'='*80}\n📊 账户状态\n{'='*80}")
        
        balance = self.trader.get_balance()
        current_prices = {p['instId']: p['current_price'] for p in market_data.get('trading_pairs', []) if p.get('status') == 'success'}
        total_equity = self.trader.get_total_equity(current_prices)
        
        print(f"💵 可用余额: ${balance:.2f} USDT")
        print(f"💰 总权益: ${total_equity:.2f} USDT")
        print(f"📈 初始资金: ${self.trader.initial_balance:.2f} USDT")
        print(f"💹 总盈亏: ${total_equity - self.trader.initial_balance:+.2f} USDT ({(total_equity / self.trader.initial_balance - 1) * 100:+.2f}%)")
        
        positions = self.trader.get_positions()
        if positions:
            print(f"\n📦 当前持仓 ({len(positions)} 个):")
            pnl_data = self.trader.get_unrealized_pnl(current_prices)
            for key, pos_pnl in pnl_data.items():
                print(f"\n  - {pos_pnl['instId']} ({pos_pnl['posSide'].upper()})")
                print(f"    数量: {pos_pnl['amount']:.4f}")
                print(f"    均价: ${pos_pnl['avg_price']:.2f}")
                print(f"    当前价: ${pos_pnl['current_price']:.2f}")
                print(f"    保证金: ${pos_pnl['margin']:.2f} (杠杆: {pos_pnl['leverage']}x)")
                print(f"    未实现盈亏: ${pos_pnl['unrealized_pnl']:+.2f} ({pos_pnl['unrealized_pnl_percent']:+.2f}%)")
        else:
            print("\n📦 当前无持仓")
        
        print(f"{'='*80}\n")
    
    def check_and_run_summary(self):
        """检查是否需要运行总结（每10次交易）"""
        if self.trades_since_last_summary >= 10:
            print(f"\n{'🔔 触发交易总结 (已完成' + str(self.trades_since_last_summary) + '次交易)':^80}")
            self.summarizer.run_summary_cycle()
            self.trades_since_last_summary = 0
    
    def run_forever(self, interval_minutes: int = 10):
        """持续运行"""
        print(f"\n{'='*80}")
        print(f"🤖 永续合约交易机器人启动! 交易间隔: {interval_minutes} 分钟")
        print(f"{'='*80}\n")
        
        try:
            cycle_count = 0
            while True:
                cycle_count += 1
                print(f"\n{'='*80}\n🔄 第 {cycle_count} 轮\n{'='*80}")
                self.run_trading_cycle()
                self.check_and_run_summary()
                print(f"\n⏰ 等待 {interval_minutes} 分钟后开始下一轮...")
                time.sleep(interval_minutes * 60)
        except KeyboardInterrupt:
            print(f"\n\n{'='*80}\n⚠️  收到中断信号,停止机器人...\n{'='*80}")
            # 显示最终状态
            print("\n📊 最终统计:")
            perf = self.trader.get_performance_summary()
            print(f"   总交易次数: {perf['total_trades']}")
            print(f"   最终可用余额: ${perf['current_balance']:.2f}")
            print(f"   已实现总盈亏: ${perf['total_realized_pnl']:.2f}")
            print(f"\n✅ 机器人已安全停止\n")

if __name__ == '__main__':
    import argparse
    
    parser = argparse.ArgumentParser(description='永续合约自动交易机器人')
    parser.add_argument('--mode', choices=['virtual', 'real'], default='virtual', help='交易模式')
    parser.add_argument('--balance', type=float, default=1000.0, help='初始资金(仅虚拟模式)')
    parser.add_argument('--interval', type=int, default=10, help='交易周期间隔(分钟)')
    
    args = parser.parse_args()
    
    bot = AutoTradingBot(
        is_virtual=(args.mode == 'virtual'),
        initial_balance=args.balance
    )
    bot.run_forever(interval_minutes=args.interval)
