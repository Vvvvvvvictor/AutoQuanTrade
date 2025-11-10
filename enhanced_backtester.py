"""
增强版实时交易系统
从llm_prompt_generator获取实时市场数据，调用LLM分析并返回交易决策，
执行开仓、平仓和持仓操作，每3小时自动评估盈利情况和交易表现，
总结最大化风险-收益比的策略，动态更新prompt_template以优化后续决策。
"""
import json
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional
import traceback
import os

from market_data_collector import MarketDataCollector
from llm_prompt_generator import LLMPromptGenerator
from llm_decision_engine import LLMDecisionEngine
from api_trader import ApiTrader
from prompt_template import get_system_prompt
from config import WATCH_LIST, OKX_CONFIG, LLM_CONFIG


class EnhancedTradingSystem:
    """增强版实时交易系统"""

    def __init__(self,
                 trading_pairs: List[str] = None,
                 log_file: str = "api_trader_live_log.txt",
                 summary_file: str = "strategy_summary_live.txt",
                 evaluation_interval_hours: int = 3,
                 decision_interval_minutes: int = 15,
                 use_demo: bool = True,
                 verbose: bool = False):
        """初始化交易系统"""
        self.trading_pairs = trading_pairs or [p for p in WATCH_LIST if 'SWAP' in p]
        self.log_file = log_file
        self.summary_file = summary_file
        self.evaluation_interval = timedelta(hours=evaluation_interval_hours)
        self.decision_interval = timedelta(minutes=decision_interval_minutes)
        self.use_demo = use_demo
        self.verbose = verbose

        print(f"\n{'='*80}")
        print(f"🚀 初始化增强版实时交易系统")
        print(f"   交易模式: {'模拟盘' if use_demo else '实盘'}")
        print(f"   交易对: {', '.join(self.trading_pairs)}")
        print(f"   决策间隔: {decision_interval_minutes} 分钟")
        print(f"   策略评估间隔: {evaluation_interval_hours} 小时")
        print(f"{'='*80}\n")

        self.data_collector = MarketDataCollector(**OKX_CONFIG, verbose=verbose)
        self.prompt_generator = LLMPromptGenerator(self.data_collector)
        self.llm_engine = LLMDecisionEngine(**LLM_CONFIG)
        self.api_trader = ApiTrader(log_file=self.log_file, use_demo=use_demo)

        self.start_time = datetime.now()
        self.last_evaluation_time = datetime.now()
        self.initial_equity = self.api_trader.get_total_equity()
        self.decision_count = 0
        self.experience_history = []
        
        print(f"✅ 系统初始化完成")
        print(f"   初始总权益: ${self.initial_equity:.2f} USDT\n")

    def collect_market_data(self) -> Dict:
        """收集所有交易对的实时市场数据（完整版，包含格式化的市场分析）"""
        print(f"\n{'─'*80}")
        print(f"📊 采集实时市场数据...")
        print(f"{'─'*80}")
        
        # 使用并行方法批量获取所有交易对的数据
        all_pairs_data = self.data_collector.get_multiple_data_for_llm(self.trading_pairs)
        
        # 为每个交易对生成格式化的市场分析文本（使用已获取的数据）
        market_analysis_texts = []
        for pair_data in all_pairs_data:
            instId = pair_data.get('instId')
            if pair_data.get('status') == 'success':
                # 使用 prompt_generator 的格式化方法，但传入已获取的数据
                try:
                    analysis_text = self.prompt_generator.format_market_analysis_from_data(pair_data)
                    market_analysis_texts.append(analysis_text)
                except Exception as e:
                    print(f"  ⚠️  {instId} 格式化失败: {e}")
                    market_analysis_texts.append(f"{instId}: 数据格式化失败 - {e}")
            else:
                market_analysis_texts.append(f"{instId}: 数据采集失败")

        balance = self.api_trader.get_balance()
        equity = self.api_trader.get_total_equity()
        positions = self.api_trader.get_unrealized_pnl()

        return {
            "timestamp": datetime.now().isoformat(),
            "trading_pairs": all_pairs_data,
            "market_analysis_texts": market_analysis_texts,  # 新增：格式化的分析文本
            "open_positions": list(positions.values()),
            "available_balance_usdt": balance,
            "total_equity_usdt": equity
        }

    def generate_prompt(self, market_data: Dict) -> str:
        """生成包含历史经验的完整Prompt"""
        base_prompt = get_system_prompt()
        
        # 添加历史策略经验
        if self.experience_history:
            exp_text = "\n\n【历史策略经验】\n"
            for i, exp in enumerate(self.experience_history[-3:], 1):
                exp_text += f"{i}. [{exp['timestamp']}] {exp['summary']}\n"
            base_prompt += exp_text

        timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        balance = market_data.get('available_balance_usdt', 0)
        equity = market_data.get('total_equity_usdt', 0)
        positions = market_data.get('open_positions', [])
        
        # 格式化持仓信息
        position_summary = self._format_positions(positions)
        
        # 使用已经在 collect_market_data 中生成的市场分析文本
        market_analysis_texts = market_data.get('market_analysis_texts', [])
        market_analysis = "\n\n".join(market_analysis_texts) if market_analysis_texts else "暂无市场数据"
        
        # 构建完整的prompt
        prompt = f"""{base_prompt}

【当前时间】{timestamp}

【账户状态】
可用余额: ${balance:.2f} USDT
总权益: ${equity:.2f} USDT
盈亏: ${equity - self.initial_equity:+.2f} USDT

【当前持仓】
{position_summary}

【实时市场数据与技术分析】
{market_analysis}

请综合以上所有信息，返回JSON格式的交易决策数组。
注意：你的可用余额只有 ${balance:.2f} USDT，请确保所有交易的 amount_usdt 之和不超过此金额。
"""
        return prompt
    
    def _format_positions(self, positions: List[Dict]) -> str:
        """格式化持仓信息"""
        if not positions:
            return "当前无持仓"
        
        lines = []
        total_value = 0
        total_unrealized_pnl = 0
        
        for pos in positions:
            instId = pos.get('instId', 'UNKNOWN')
            amount = pos.get('amount', 0)
            avg_price = pos.get('avg_price', 0)
            current_price = pos.get('current_price', avg_price)
            position_value = pos.get('position_value', current_price * amount)
            unrealized_pnl = pos.get('unrealized_pnl', 0)
            unrealized_pnl_percent = pos.get('unrealized_pnl_percent', 0)
            
            posSide = pos.get('posSide', 'N/A') # long 或 short
            
            unit = "张" if 'SWAP' in instId else "个"
            
            total_value += position_value
            total_unrealized_pnl += unrealized_pnl
            
            lines.append(
                f"  {instId} ({posSide.upper()}): {amount:.4f} {unit} | "
                f"成本: ${avg_price:.4f} | 当前: ${current_price:.4f} | "
                f"市值: ${position_value:.2f} | "
                f"盈亏: ${unrealized_pnl:+.2f} ({unrealized_pnl_percent:+.2f}%)"
            )
        
        lines.append(f"\n【持仓汇总】")
        lines.append(f"持仓总市值: ${total_value:.2f} USDT")
        lines.append(f"未实现盈亏: ${total_unrealized_pnl:+.2f} USDT")
        
        return "\n".join(lines)

    def call_llm(self, prompt: str, market_data: Dict) -> List[Dict]:
        """调用LLM获取交易决策"""
        print("\n🤖 调用LLM分析并获取交易决策...")
        try:
            # 构建用于LLM的市场数据字典
            llm_market_data = {
                'prompt_header': prompt,  # 使用生成的完整prompt作为header
                'market_analysis': '',  # 市场分析已经包含在prompt中
                'timestamp': market_data.get('timestamp'),
                'balance': market_data.get('available_balance_usdt', 0),
                'current_positions': market_data.get('open_positions', [])
            }
            
            # 使用 call_llm 方法
            decisions = self.llm_engine.call_llm(llm_market_data)
            
            print(f"✅ LLM返回 {len(decisions)} 个交易决策")
            
            # 打印决策摘要
            for i, decision in enumerate(decisions, 1):
                action = decision.get('decision', 'unknown')
                instId = decision.get('instId', 'unknown')
                confidence = decision.get('confidence', 0)
                amount = decision.get('amount_usdt', 0)
                print(f"  {i}. {instId}: {action.upper()} (置信度: {confidence:.0%}, 金额: ${amount:.2f})")
            
            return decisions
            
        except Exception as e:
            print(f"❌ LLM调用失败: {e}")
            traceback.print_exc()
            return []

    def execute_decisions(self, decisions: List[Dict]):
        """执行交易决策"""
        print("\n💹 执行决策...")
        
        if not decisions:
            print("  ⚠️  无决策可执行")
            return
        
        for decision in decisions:
            instId = decision.get('instId', '')
            action = decision.get('decision', 'hold')
            reasoning = decision.get('reasoning', '')
            
            print(f"\n  {'─'*76}")
            print(f"  📌 {instId}: {action.upper()}")
            print(f"     理由: {reasoning[:80]}{'...' if len(reasoning) > 80 else ''}")
            
            # 如果是hold，跳过
            if action == 'hold':
                print(f"  ✅ 保持观望")
                continue
            
            # 处理开仓/平仓决策
            try:
                if action in ['long', 'short']:
                    # 开仓逻辑
                    amount_usdt = decision.get('amount_usdt')
                    leverage = decision.get('leverage', 10)

                    if not amount_usdt or amount_usdt <= 0:
                        print(f"  ⚠️  无效的开仓金额 ({amount_usdt})，跳过")
                        continue
                    
                    print(f"  📊 交易参数:")
                    print(f"     金额: ${amount_usdt:.2f} USDT")
                    print(f"     杠杆: {leverage}x")

                    # 执行开仓
                    result = self.api_trader.execute_trade(
                        instId=instId,
                        action=action,
                        amount_usdt=amount_usdt,
                        leverage=str(leverage),
                        reasoning=reasoning,
                        timestamp=datetime.now()
                    )
                    
                    if result.get('status') == 'success':
                        print(f"  ✅ {action.upper()} 成功!")
                    else:
                        print(f"  ❌ {action.upper()} 失败: {result.get('message', 'Unknown error')}")
                
                elif action in ['close_long', 'close_short']:
                    # 平仓逻辑
                    posSide = 'long' if action == 'close_long' else 'short'
                    existing_pos = self.api_trader.get_position(instId, posSide)
                    
                    if not existing_pos:
                        print(f"  ⚠️  没有 {posSide} 持仓可平")
                        continue
                    
                    # 默认平掉所有仓位
                    size_to_close = decision.get('size', 'all') 
                    
                    current_pos_size = existing_pos.get('pos', '0')
                    print(f"  📊 平仓参数:")
                    print(f"     持仓方向: {posSide.upper()}")
                    print(f"     当前持仓: {current_pos_size} 张")
                    print(f"     计划平仓: {size_to_close} 张")
                    
                    # 执行平仓
                    result = self.api_trader.execute_trade(
                        instId=instId,
                        action=action,
                        size=size_to_close, # 'all' 或具体张数
                        reasoning=reasoning,
                        timestamp=datetime.now()
                    )
                    
                    if result.get('status') == 'success':
                        print(f"  ✅ 平仓成功!")
                    else:
                        print(f"  ❌ 平仓失败: {result.get('message', 'Unknown error')}")
                
                else:
                    print(f"  ⚠️  未知操作: {action}")
            
            except Exception as e:
                print(f"  ❌ 执行 {action} 时出错: {e}")
                import traceback
                traceback.print_exc()

    def evaluate_strategy(self):
        """评估策略并生成经验总结"""
        print("\n📈 策略评估...")
        
        equity = self.api_trader.get_total_equity()
        pnl = equity - self.initial_equity
        roi = (pnl / self.initial_equity * 100) if self.initial_equity > 0 else 0
        
        print(f"   总盈亏: ${pnl:+.2f} ({roi:+.2f}%)")
        
        exp_record = {
            'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'summary': f"总盈亏${pnl:.2f}, ROI{roi:.2f}%"
        }
        
        self.experience_history.append(exp_record)
        
        with open(self.summary_file, 'a', encoding='utf-8') as f:
            f.write(json.dumps(exp_record, ensure_ascii=False) + '\n')
        
        self.last_evaluation_time = datetime.now()

    def show_status(self):
        """显示账户状态"""
        balance = self.api_trader.get_balance()
        equity = self.api_trader.get_total_equity()
        pnl = equity - self.initial_equity
        
        print(f"\n{'─'*80}")
        print(f"💼 账户状态")
        print(f"   余额: ${balance:.2f} | 权益: ${equity:.2f} | 盈亏: ${pnl:+.2f}")
        print(f"{'─'*80}")

    def run(self):
        """运行实时交易系统"""
        print(f"\n{'='*80}")
        print(f"🎯 启动实时交易系统")
        print(f"{'='*80}\n")
        
        try:
            while True:
                cycle_start_time = datetime.now()
                
                print(f"\n{'#'*80}")
                print(f"# 决策周期 #{self.decision_count + 1}")
                print(f"{'#'*80}")
                
                start_time = time.time()
                market_data = self.collect_market_data()
                print(f"   采集市场数据时间: {time.time() - start_time:.2f} 秒")
                prompt = self.generate_prompt(market_data)
                print(f"   生成prompt时间: {time.time() - start_time:.2f} 秒")
                decisions = self.call_llm(prompt, market_data)
                self.execute_decisions(decisions)
                self.show_status()
                
                self.decision_count += 1
                
                if (datetime.now() - self.last_evaluation_time) >= self.evaluation_interval:
                    self.evaluate_strategy()
                
                # 计算已经花费的时间，确保严格按照间隔执行
                cycle_elapsed = (datetime.now() - cycle_start_time).total_seconds()
                sleep_time = max(0, self.decision_interval.total_seconds() - cycle_elapsed)
                
                if sleep_time > 0:
                    print(f"\n⏰ 本周期用时 {cycle_elapsed:.1f}秒，等待 {sleep_time:.1f}秒 到下个周期...")
                    time.sleep(sleep_time)
                else:
                    print(f"\n⚠️  本周期用时 {cycle_elapsed:.1f}秒，已超过设定间隔 {self.decision_interval.total_seconds():.0f}秒，立即开始下个周期")
                
        except KeyboardInterrupt:
            print("\n\n⚠️  停止系统...")
            self.evaluate_strategy()
            print(f"\n🏁 运行总结")
            print(f"   决策次数: {self.decision_count}")
            final_equity = self.api_trader.get_total_equity()
            final_pnl = final_equity - self.initial_equity
            print(f"   最终盈亏: ${final_pnl:+.2f} USDT\n")


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='增强版实时交易系统')
    parser.add_argument('--demo', action='store_true', default=True)
    parser.add_argument('--real', action='store_true')
    parser.add_argument('--interval', type=int, default=10)
    parser.add_argument('--eval-hours', type=int, default=1)
    parser.add_argument('--quiet', action='store_true', help='关闭详细日志输出')
    args = parser.parse_args()
    
    use_demo = not args.real
    
    if not use_demo:
        print("\n⚠️  警告：实盘模式！")
        confirmation = input("输入 'YES' 确认: ")
        if confirmation != 'YES':
            exit(0)
    
    system = EnhancedTradingSystem(
        trading_pairs=[p for p in WATCH_LIST if 'SWAP' in p],
        log_file="api_trader_live_log.txt",
        summary_file="strategy_summary_live.txt",
        evaluation_interval_hours=args.eval_hours,
        decision_interval_minutes=args.interval,
        use_demo=use_demo,
        verbose=not args.quiet  # 通过 --quiet 参数控制
    )
    
    system.run()
