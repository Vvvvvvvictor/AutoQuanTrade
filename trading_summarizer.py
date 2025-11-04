"""
交易经验总结器
每3小时总结交易经验,优化提示词
"""
import json
from datetime import datetime, timedelta
from typing import List, Dict
from llm_decision_engine import LLMDecisionEngine
from prompt_template import get_system_prompt, update_prompt_with_experience


class TradingSummarizer:
    """交易经验总结器"""
    
    def __init__(self, llm_engine: LLMDecisionEngine, 
                 trade_log_file: str = "virtual_trades.txt",
                 summary_file: str = "trading_summary.txt",
                 prompt_template_file: str = "prompt_template.json"):
        """
        初始化总结器
        :param llm_engine: LLM决策引擎
        :param trade_log_file: 交易记录文件
        :param summary_file: 总结输出文件
        :param prompt_template_file: 提示词模板文件
        """
        self.llm_engine = llm_engine
        self.trade_log_file = trade_log_file
        self.summary_file = summary_file
        self.prompt_template_file = prompt_template_file
        
        # 加载或创建提示词模板
        self.prompt_template = self._load_prompt_template()
    
    def _load_prompt_template(self) -> Dict:
        """加载提示词模板"""
        try:
            with open(self.prompt_template_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except FileNotFoundError:
            # 创建默认模板
            default_template = {
                "version": "1.0",
                "last_update": datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                "注意事项": [
                    "综合考虑多时间周期(1分钟、15分钟、1小时)的技术指标",
                    "关注趋势强度、支撑阻力位、成交量变化",
                    "评估风险收益比,只在高概率机会时交易",
                    "单次交易风险控制在总资金的2-5%",
                    "考虑当前持仓情况,避免过度集中"
                ],
                "交易策略": [
                    "趋势跟随:当多个时间周期趋势一致时,跟随主趋势",
                    "反转捕捉:RSI超买/超卖配合价格形态,捕捉反转机会",
                    "突破交易:关键支撑/阻力位突破,配合成交量确认",
                    "风险管理:严格止损,保护本金"
                ],
                "经验总结": []
            }
            
            self._save_prompt_template(default_template)
            return default_template
    
    def _save_prompt_template(self, template: Dict):
        """保存提示词模板"""
        with open(self.prompt_template_file, 'w', encoding='utf-8') as f:
            json.dump(template, f, ensure_ascii=False, indent=2)
        
        print(f"💾 提示词模板已保存: {self.prompt_template_file}")
    
    def load_recent_trades(self, hours: int = 3) -> List[Dict]:
        """
        加载最近N小时的交易记录
        :param hours: 小时数
        :return: 交易记录列表
        """
        cutoff_time = datetime.now() - timedelta(hours=hours)
        recent_trades = []
        
        try:
            with open(self.trade_log_file, 'r', encoding='utf-8') as f:
                for line in f:
                    if line.strip() and not line.startswith('#'):
                        try:
                            trade = json.loads(line)
                            trade_time = datetime.strptime(trade['timestamp'], '%Y-%m-%d %H:%M:%S')
                            
                            if trade_time >= cutoff_time:
                                recent_trades.append(trade)
                        except:
                            continue
        except FileNotFoundError:
            print(f"⚠️  未找到交易记录文件: {self.trade_log_file}")
        
        return recent_trades
    
    def generate_summary(self, trades: List[Dict]) -> Dict:
        """
        生成交易总结
        :param trades: 交易记录列表
        :return: 总结统计
        """
        if not trades:
            return {
                'total_trades': 0,
                'message': '最近无交易记录'
            }
        
        # 统计数据
        buy_count = sum(1 for t in trades if t.get('action') == 'buy')
        sell_count = sum(1 for t in trades if t.get('action') == 'sell')
        
        # 按交易对分组
        pair_trades = {}
        for trade in trades:
            instId = trade.get('instId')
            if instId not in pair_trades:
                pair_trades[instId] = {'buy': [], 'sell': []}
            
            action = trade.get('action')
            pair_trades[instId][action].append(trade)
        
        # 计算每个交易对的盈亏
        pair_performance = {}
        for instId, actions in pair_trades.items():
            buys = actions['buy']
            sells = actions['sell']
            
            # 简单匹配买卖,计算盈亏
            total_pnl = 0
            for sell in sells:
                sell_price = sell.get('price', 0)
                sell_amount = sell.get('amount', 0)
                
                # 找到对应的买入(简化处理,使用平均买入价)
                if buys:
                    avg_buy_price = sum(b.get('price', 0) for b in buys) / len(buys)
                    pnl = sell_amount * (sell_price - avg_buy_price)
                    total_pnl += pnl
            
            pair_performance[instId] = {
                'buy_count': len(buys),
                'sell_count': len(sells),
                'pnl': total_pnl
            }
        
        summary = {
            'period': f'最近3小时',
            'total_trades': len(trades),
            'buy_count': buy_count,
            'sell_count': sell_count,
            'pairs_traded': len(pair_trades),
            'pair_performance': pair_performance,
            'trades': trades
        }
        
        return summary
    
    def ask_llm_for_insights(self, summary: Dict) -> str:
        """
        向LLM请求交易经验总结
        :param summary: 交易总结统计
        :return: LLM返回的经验总结
        """
        # 构建提示词
        prompt = f"""
作为交易分析专家,请分析以下3小时的交易记录,总结经验教训:

【交易统计】
- 总交易次数: {summary['total_trades']}
- 买入次数: {summary['buy_count']}
- 卖出次数: {summary['sell_count']}
- 涉及交易对: {summary['pairs_traded']} 个

【各交易对表现】
{json.dumps(summary['pair_performance'], ensure_ascii=False, indent=2)}

【详细交易记录】
{json.dumps(summary['trades'][-10:], ensure_ascii=False, indent=2)}

请用1-3句话总结:
1. 哪些策略有效?
2. 哪些需要改进?
3. 对未来交易的建议?

只返回简洁的总结,不超过150字。
"""
        
        try:
            print(f"\n🤖 正在请求LLM总结交易经验...")
            
            if self.llm_engine.provider == 'openai':
                insights = self.llm_engine._call_openai(prompt)
            elif self.llm_engine.provider == 'anthropic':
                insights = self.llm_engine._call_anthropic(prompt)
            elif self.llm_engine.provider == 'ollama':
                insights = self.llm_engine._call_ollama(prompt)
            else:
                insights = "无法生成总结"
            
            return insights.strip()
            
        except Exception as e:
            print(f"❌ LLM总结失败: {e}")
            return "总结生成失败"
    
    def update_prompt_template(self, insights: str):
        """
        更新提示词模板
        :param insights: LLM总结的经验
        """
        # 添加到经验总结列表
        timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        
        self.prompt_template['经验总结'].append({
            'timestamp': timestamp,
            'insights': insights
        })
        
        # 只保留最近10条经验
        if len(self.prompt_template['经验总结']) > 10:
            self.prompt_template['经验总结'] = self.prompt_template['经验总结'][-10:]
        
        # 更新版本和时间
        version_parts = self.prompt_template['version'].split('.')
        minor_version = int(version_parts[1]) + 1
        self.prompt_template['version'] = f"{version_parts[0]}.{minor_version}"
        self.prompt_template['last_update'] = timestamp
        
        # 保存
        self._save_prompt_template(self.prompt_template)
    
    def run_summary_cycle(self):
        """
        运行一次总结周期
        """
        print(f"\n{'='*80}")
        print(f"开始3小时交易总结...")
        print(f"{'='*80}")
        
        # 1. 加载最近3小时交易
        trades = self.load_recent_trades(hours=3)
        print(f"📊 加载了 {len(trades)} 条交易记录")
        
        if not trades:
            print("⚠️  无交易记录,跳过总结")
            return
        
        # 2. 生成统计总结
        summary = self.generate_summary(trades)
        
        # 3. 向LLM请求经验总结
        insights = self.ask_llm_for_insights(summary)
        
        print(f"\n💡 LLM经验总结:")
        print(f"   {insights}")
        
        # 4. 更新提示词模板
        self.update_prompt_template(insights)
        
        # 5. 保存总结报告
        report = {
            'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'summary': summary,
            'insights': insights
        }
        
        with open(self.summary_file, 'a', encoding='utf-8') as f:
            f.write(json.dumps(report, ensure_ascii=False) + '\n')
        
        print(f"\n✅ 总结完成! 提示词模板已更新到版本 {self.prompt_template['version']}")
        print(f"{'='*80}\n")
    
    def get_current_prompt_template(self) -> str:
        """
        获取当前提示词模板(用于LLM调用)
        从prompt_template.py获取基础提示词,并添加历史经验
        :return: 完整的提示词字符串
        """
        # 构建历史经验字符串
        experience_text = ""
        if self.prompt_template.get('经验总结'):
            experience_parts = []
            for exp in self.prompt_template['经验总结'][-5:]:  # 最多5条
                experience_parts.append(f"[{exp['timestamp']}] {exp['insights']}")
            experience_text = "\n".join(experience_parts)
        
        # 使用prompt_template.py中的基础提示词,并添加经验
        if experience_text:
            return update_prompt_with_experience("multi_pair", experience_text)
        else:
            return get_system_prompt()
    
    def _parse_trade_log(self, trade_log_file: str):
        """
        解析交易日志文件
        :param trade_log_file: 交易日志文件路径
        :return: 解析后的交易记录列表
        """
        trades = []
        try:
            with open(trade_log_file, 'r', encoding='utf-8') as f:
                for line in f:
                    if not line.strip():
                        continue
                    try:
                        trade = json.loads(line)
                        # API模式下，pnl可能不存在或为'N/A'，我们只关心决策本身
                        if 'pnl' in trade and isinstance(trade['pnl'], (int, float)):
                            trades.append(
                                f"时间: {trade['timestamp']}, "
                                f"交易对: {trade['instId']}, "
                                f"操作: {trade['action']}, "
                                f"数量: {trade['amount']:.4f}, "
                                f"价格: ${trade['price']:.2f}, "
                                f"盈亏: ${trade['pnl']:.2f}, "
                                f"理由: {trade.get('reasoning', 'N/A')}"
                            )
                        else:
                             trades.append(
                                f"时间: {trade['timestamp']}, "
                                f"交易对: {trade['instId']}, "
                                f"操作: {trade['action']}, "
                                f"数量: {trade.get('amount', 'N/A')}, "
                                f"价格: ${trade.get('price', 'N/A'):.2f}, "
                                f"模式: {trade.get('mode', 'N/A')}, "
                                f"理由: {trade.get('reasoning', 'N/A')}"
                            )
                    except json.JSONDecodeError:
                        print(f"⚠️  跳过格式错误的行: {line.strip()}")
                        continue
        except FileNotFoundError:
            print(f"⚠️  交易日志文件未找到: {trade_log_file}")
            return "交易日志文件未找到。"
        except Exception as e:
            print(f"❌ 读取或解析交易日志时出错: {e}")
            return f"读取交易日志时出错: {e}"

        if not trades:
            return "没有新的交易记录可供总结。"
