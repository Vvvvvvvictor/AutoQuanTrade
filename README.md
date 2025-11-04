# 🤖 LLM自动量化交易系统

> 基于大语言模型的加密货币智能交易系统 - 支持虚拟交易和实盘交易

[![Python](https://img.shields.io/badge/Python-3.x-blue)]()
[![Status](https://img.shields.io/badge/Status-Production_Ready-brightgreen)]()
[![License](https://img.shields.io/badge/License-MIT-green)]()

---

## 📋 系统简介

这是一个**完全自动化的LLM量化交易系统**，利用GPT-4/Claude等大语言模型分析加密货币市场，自动做出交易决策。

### ✨ 核心特性

- **� 完全自动化**: 每10分钟自动采集数据→调用LLM→执行交易
- **🎮 虚拟交易模式**: 零风险测试，不调用真实API，完全本地模拟
- **🧠 LLM智能决策**: 支持OpenAI/Anthropic/Ollama，多时间周期分析
- **� 自我优化**: 每3小时自动总结经验，持续改进策略
- **� 一键切换**: 虚拟/实盘模式无缝切换

---

## 🚀 快速开始

### 1. 安装依赖

```bash
cd AutoQuanTrade
pip install okx pandas numpy requests
```

> **✨ 新功能**: 系统已完成 Prompt Template 统一化！所有提示词现在集中在 `prompt_template.py` 中管理。详见 [PROMPT_USAGE_GUIDE.md](PROMPT_USAGE_GUIDE.md)

### 2. 配置API密钥

编辑 `config.py`，配置LLM API（**必须**）：

```python
# 配置LLM API
LLM_CONFIG = {
    'provider': 'openai',        # 或 'anthropic', 'ollama'
    'api_key': 'sk-xxxxx',       # 你的LLM API Key
    'model': 'gpt-4',            # 或 'gpt-3.5-turbo'
    'api_base': 'https://api.openai.com/v1',
}

# 配置OKX API（可选，实盘时需要）
OKX_CONFIG = {
    'api_key': 'your_okx_api_key',
    'api_secret_key': 'your_okx_secret',
    'passphrase': 'your_passphrase',
    'flag': '0',  # '0'=实盘, '1'=OKX模拟盘
}

# 监控的交易对
WATCH_LIST = [
    'BTC-USDT',
    'ETH-USDT',
    'SOL-USDT',
    # ... 可添加更多
]
```

### 3. 运行回测（推荐先测试）

```bash
# 运行24小时增强回测（包含定期总结和经验更新）
source setup.sh
python3 enhanced_backtester.py
```

### 4. 启动自动交易

```bash
# 方式1: 交互式启动（推荐）
./start_trading.sh

# 方式2: 直接启动虚拟交易
python3 auto_trading_bot.py --mode virtual --balance 10000 --interval 10

# 方式3: 切换到实盘（需配置OKX API）
python3 auto_trading_bot.py --mode real
```

---

## � 系统架构

```
AutoQuanTrade/
├── 核心模块（自动交易系统）
│   ├── virtual_trader.py          # 虚拟交易管理器
│   ├── multi_pair_collector.py    # 多交易对数据采集
│   ├── llm_decision_engine.py     # LLM决策引擎
│   ├── trading_summarizer.py      # 交易总结优化器
│   └── auto_trading_bot.py        # 主控程序（10分钟循环）
│
├── 基础模块
│   ├── market_data_collector.py   # OKX市场数据采集
│   ├── technical_indicators.py    # 技术指标计算
│   ├── llm_prompt_generator.py    # 提示词生成器
│   └── OKX_action.py              # OKX交易执行
│
├── 配置与文档
│   ├── config.py                  # 系统配置（重要）
│   ├── start_trading.sh           # 快速启动脚本
│   └── AUTO_TRADING_GUIDE.md      # 完整使用指南
```

---

## 🎯 工作流程

### 每10分钟自动执行：

```
1. 📊 采集数据
   └─ 获取WATCH_LIST所有交易对的K线、指标、订单簿

2. 💾 生成JSON
   └─ 打包市场数据 + 当前持仓 → market_data_*.json

3. 🤖 调用LLM
   └─ 发送给GPT-4分析 → 返回交易决策JSON

4. 💹 执行交易
   └─ 虚拟模式: 记录到文件
   └─ 实盘模式: 调用OKX API

5. 📈 显示状态
   └─ 打印余额、持仓、盈亏
```

### 每3小时自动执行：

```
1. 📖 加载最近3小时的交易记录
2. 🤖 让LLM总结交易经验（1-3句话）
3. 💾 更新prompt_template.json
4. ♻️  下次LLM调用会包含这些经验
```

---

## 🎮 虚拟交易 vs 实盘交易

| 特性 | 虚拟交易 | 实盘交易 |
|------|----------|----------|
| **调用API** | ❌ 不调用OKX API | ✅ 调用真实API |
| **资金风险** | ✅ 零风险 | ⚠️ 有风险 |
| **持仓记录** | 📝 文件模拟 | 💰 真实持仓 |
| **切换方式** | `--mode virtual` | `--mode real` |

> **重要**: 虚拟交易≠OKX模拟盘！虚拟交易是完全本地模拟，不会调用任何OKX API。

---

## ⚙️ 关键配置说明

### 1. LLM配置（必需）

```python
LLM_CONFIG = {
    'provider': 'openai',          # 提供商
    'api_key': 'sk-xxxxx',         # API密钥（必填）
    'model': 'gpt-4',              # 模型名称
    'api_base': 'https://api.openai.com/v1',  # API地址
}
```

**支持的提供商：**
- `openai`: GPT-4, GPT-3.5-turbo
- `anthropic`: Claude-3-opus, Claude-3-sonnet
- `ollama`: 本地模型（免费）

### 2. 交易配置

```python
TRADING_CONFIG = {
    'default_risk_amount': 50,     # 默认每笔50 USDT
    'max_position_size': 100,      # 最大仓位100 USDT
    'stop_loss_pct': 0.02,         # 止损2%
    'take_profit_pct': 0.04,       # 止盈4%
}
```

### 3. 监控交易对

```python
WATCH_LIST = [
    'BTC-USDT',    # 比特币
    'ETH-USDT',    # 以太坊
    'SOL-USDT',    # Solana
    # 添加更多...
]
```

---

## 📁 核心文件说明

### 主要程序
- **enhanced_backtester.py** - 增强版回测器（24小时回测+定期总结）⭐
- **auto_trading_bot.py** - 自动交易机器人（10分钟循环）
- **virtual_trader.py** - 虚拟/实盘交易管理器
- **prompt_template.py** - 统一提示词管理中心

### 输出文件
- **backtest_trades_enhanced.txt** - 回测交易记录
- **backtest_summary_enhanced.txt** - 回测经验总结
- **virtual_trades.txt** - 自动交易记录
- **market_data_*.json** - 市场数据快照

### 文档
- **COMPLETE_GUIDE.md** - 完整使用指南（整合所有文档）⭐
- **README.md** - 快速入门（本文件）

---

## 💡 使用示例

### 单独使用各模块

```python
# 虚拟交易管理器
from virtual_trader import VirtualTrader
trader = VirtualTrader(initial_balance=10000.0)
trader.execute_trade('BTC-USDT', 'buy', 0.001, 110000, is_virtual=True)

# 数据采集器
from multi_pair_collector import MultiPairCollector
collector = MultiPairCollector()
data = collector.collect_all_pairs_data()

# LLM决策引擎
from llm_decision_engine import LLMDecisionEngine
engine = LLMDecisionEngine(provider='openai', model='gpt-4')
decisions = engine.call_llm(market_data)
```

---

## 📚 详细文档

- **[COMPLETE_GUIDE.md](COMPLETE_GUIDE.md)** - 完整使用指南（包含所有功能说明）⭐
- **[config.py](config.py)** - 配置说明（查看注释）

> 📝 注意：所有原有的MD文档已整合到 `COMPLETE_GUIDE.md` 中，包含完整的项目结构、模块调用关系、使用场景等。

---

## ⚠️ 重要提示

### 使用前必读：

1. ✅ **先配置LLM API** - 在`config.py`中填入API Key
2. ✅ **先虚拟交易测试** - 至少运行3天观察效果
3. ✅ **小额实盘测试** - 满意后从$100开始
4. ✅ **设置止损止盈** - 保护资金安全

### API成本估算：

- OpenAI GPT-4: ~$0.06/次调用
- 10分钟间隔: 144次/天 ≈ $8.6/天
- 建议使用GPT-3.5-turbo降低成本（~$0.002/次）

### 风险控制：

- 💰 默认单笔50 USDT
- 🛡️ 自动止损/止盈
- 📊 每日最大交易次数限制
- 🔍 所有交易记录可追溯

---

## � 常见问题

**Q: 如何停止运行？**  
A: 按 `Ctrl+C`，系统会显示最终统计并安全退出

**Q: LLM调用失败？**  
A: 检查`config.py`中的`api_key`是否正确

**Q: 如何切换实盘？**  
A: 启动时加参数`--mode real`

**Q: 虚拟交易和OKX模拟盘的区别？**  
A: 虚拟交易完全本地，不调用任何API；OKX模拟盘会调用API

---

## 📈 监控命令

```bash
# 实时查看交易记录
tail -f virtual_trades.txt

# 统计交易次数
grep -c '"action": "buy"' virtual_trades.txt

# 查看最新总结
tail -1 trading_summary.txt | python3 -m json.tool

# 查看提示词版本
cat prompt_template.json
```

---

## � 支持

遇到问题？请检查：
1. `config.py` 配置是否正确
2. `virtual_trades.txt` 交易记录
3. 终端输出的错误信息
4. [AUTO_TRADING_GUIDE.md](AUTO_TRADING_GUIDE.md) 完整指南

---

**⚠️ 风险提示**: 加密货币交易存在高风险，请充分了解风险后再使用。本系统仅供学习研究，不构成投资建议。

**� License**: MIT

---

<p align="center">
  <strong>🎉 祝你交易成功!</strong><br>
  <sub>最后更新: 2025-11-02 | 版本: 2.0.0 | 状态: ✅ 生产就绪</sub>
</p>
