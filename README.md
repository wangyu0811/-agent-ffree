<div align="center">

# ♻️ 资源回收 Agent 系统

**Recycling Agent System — 依据《资源回收Agent系统设计方案》实现的可运行智能体原型**

从非结构化客户咨询，到标准化订单、智能派单、合规风控、售后闭环的全链路智能 Agent。

[![Python](https://img.shields.io/badge/Python-3.8%2B-blue?logo=python&logoColor=white)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Dependencies](https://img.shields.io/badge/Dependencies-Standard%20Library-orange)]()
[![Tests](https://img.shields.io/badge/Tests-19%2F19%20passed-brightgreen)]()
[![Web](https://img.shields.io/badge/Web-Zero%20Dependency-blueviolet)]()
[![PRs](https://img.shields.io/badge/PRs-Welcome-ff69b4.svg)]()

</div>

---

## ✨ 项目亮点

| 亮点 | 说明 |
|------|------|
| 🧠 **双引擎 NLU** | 规则引擎零依赖开箱即用；可选接入 DeepSeek / OpenAI / Ollama 大模型，失败自动回退 |
| 🚛 **智能派单** | 载重约束 + 距离 + 高峰系数综合评分，自动锁定车辆并下发司机任务 |
| 🛡️ **合规风控** | 管制物品/疑似赃物识别，前端柔和拒绝 + 后端静默留证（设备指纹/IP/日志） |
| 📋 **售后 SLA 闭环** | 三级 SLA 矩阵、超时自动升级、满意度归档、数据复盘报告 |
| ♻️ **回收机 IoT** | C 端"扫码-投递-自动称重-收益进账"全流程无人化闭环 |
| 🔌 **系统对接** | ERP / WMS / 财务 / 监管 / 企业微信模拟客户端，P0/P1 分级，可替换真实 API |
| 💾 **持久化** | SQLite 落库，订单/工单/风控/回收机全量留存 |
| 🌐 **多端接入** | CLI、Web 界面（零依赖）、FastAPI 网关，统一 API 入口 |

---

## 🏗️ 系统架构

```
                    ┌────────────── 多端接入（统一 API 网关）──────────────┐
                    │  Web 界面(web_server)  CLI │ 移动端/小程序/IoT终端     │
                    └──────────────────────┬───────────────────────────┘
                                           ▼
                    ┌────────────────  ResourceAgent 编排层 ──────────────┐
                    │  合规风控扫描 → NLU 意图识别 → 业务路由             │
                    │  （接单状态机 / 行情 / 售后工单 / 知识库 / 回收机）  │
                    └──────┬───────┬──────┬──────┬────────┬───────────────┘
                           ▼       ▼      ▼      ▼        ▼
                    state_machine nlu+llm dispatch after_sales machine
                    compliance.py         knowledge_base
                           └──────────────────┬──────────────────┘
                                              ▼
                    ┌────────── 模拟外部系统 API（可替换为真实 HTTP）──────┐
                    │  ErpClient  WmsClient  FinanceClient                │
                    │  RegulatorClient  WecomClient                       │
                    └──────────────────────┬──────────────────────────────┘
                                           ▼
                                     Storage（SQLite）
```

---

## 🚀 快速开始

> 核心运行**零第三方依赖**，仅需 Python 3.8+。

```bash
# 一键演示：业务接单 / 售后争议 / 合规风控 / 回收机 IoT 四大场景
python demo.py

# 交互式对话（模拟客户）
python -m recycling_agent.cli

# Web 界面（零依赖，浏览器打开 http://127.0.0.1:8001）
python -m recycling_agent.web_server

# 运行测试
python tests/test_agent.py        # 19/19 passed
```

**可选：启用 LLM 意图识别**（DeepSeek / OpenAI / Ollama）：

```bash
# 方式一：环境变量
export RECYCLE_LLM_API_KEY=sk-xxx

# 方式二：编辑项目根目录 llm_config.json（推荐，免命令）
```

```json
{ "api_key": "sk-xxx", "base_url": "https://api.deepseek.com/v1", "model": "deepseek-chat" }
```

---

## 🎬 核心业务场景

**场景一 · 业务接单**：客户说"有3吨废铜要卖" → NLU 提取品类/重量 → 追问地址 →
草稿确认 → ERP 信用校验 → WMS 库位 → 智能派单（锁定车辆 + ETA）→
监管实名登记上报 → 客户确认卡片 + 司机端任务下发。

**场景二 · 售后争议**（重量争议）：安抚话术 + 结构化工单 → 证据收集（照片/出库单）→
跨部门推送（企业微信）→ 补偿凭证生成 → 满意度归档。

**场景三 · 合规风控**：命中"偷来的电缆/管制刀具" → 柔和拒绝话术 + 静默留证
（指纹/IP/日志，高风险推送合规部门），订单能力冻结。

**场景四 · 回收机 IoT**：扫码 → 投递（自动称重）→ 结算 → 收益秒到账 +
防篡改电子凭证。

---

## 📸 界面预览

> 启动 Web 界面后截图，替换下方占位图即可。

```
┌────────────────────────────────────────────────┐
│  ♻️ 资源回收 Agent 系统        NLU 规则引擎    │
│  ┌─────┬─────┬─────┬─────┬──────┐              │
│  │对话 │订单 │工单 │风控 │回收机 │              │
│  └─────┴─────┴─────┴─────┴──────┘              │
│  ┌────────────────────────────┐                │
│  │ 客户 > 我这边有3吨废铜…      │                │
│  │ Agent > 收到，请提供地址…   │                │
│  └────────────────────────────┘                │
└────────────────────────────────────────────────┘
```

---

## 🧩 模块一览

| 模块 | 说明 |
|------|------|
| `agent.py` | Agent 编排层（核心）：合规 → NLU → 路由 → 系统调用 → 通知 → 落库 |
| `nlu.py` / `llm.py` | 规则 NLU 与可选 LLM 意图识别（双引擎，自动回退） |
| `state_machine.py` | 接单四步状态机 |
| `dispatch.py` | 智能派单引擎 |
| `compliance.py` | 合规风控与静默熔断 |
| `after_sales.py` | 售后 SLA 工单闭环与数据复盘 |
| `machine.py` | 回收机 IoT 自助闭环 |
| `api_clients.py` | ERP/WMS/财务/监管/企微模拟对接 |
| `web_server.py` | 零依赖 Web 服务（前端 + JSON API） |
| `static/index.html` | 前端页面（五选项卡） |

完整文件索引见 [`docs/文件结构说明.md`](docs/文件结构说明.md)，
保姆级使用教程见 [`docs/使用指南.md`](docs/使用指南.md)。

---

## 📦 API 对接清单（P0/P1）

| 对接系统 | 核心方法 | 优先级 |
|---------|---------|--------|
| 内部 ERP | `check_credit` / `create_order` / `get_settlement_rule` | P0 |
| 内部 WMS | `query_capacity` / `lock_vehicle` / `record_weighing`(防篡改磅单) | P0 |
| 财务结算 | `trigger_statement` / `request_invoice` / `create_compensation_voucher` | P1 |
| 外部监管 | `report_real_name`(实名上报) / `generate_transfer_manifest`(危废联单) | P0 |
| 企业微信 | `notify`(跨部门流转/司机任务) | P0 |

各客户端为模拟实现，真实环境替换方法体为 HTTP/gRPC 调用即可，接口签名不变。

---

## 📄 开源许可

本项目基于 [MIT License](LICENSE) 开源，可自由使用、修改、商用。
核心代码零第三方依赖，clone 即可运行。

**隐私说明**：`data/`（数据库）与 `llm_config.json`（LLM Key）已被 `.gitignore` 排除，
不会进入仓库。

> 本项目依据设计方案实现，用于学习与演示，不构成生产级系统；
> 对接真实微信/ERP/监管平台时请遵守相关平台规则与法律法规。

---

<div align="center">

**如果这个项目对你有帮助，欢迎 ⭐ Star / Fork / PR！**

</div>
