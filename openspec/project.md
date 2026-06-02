# Telecom CRM AI Agent — 电信 CRM 智能助手

## 项目概述

一个基于 LangChain 技术栈的电信 CRM 智能助手学习项目，从简单的 RAG 问答逐步演进到 Multi-Agent 协作系统。覆盖电信 CRM 核心场景：套餐查询、账单缴费、故障诊断、携号转网挽留、客户流失预警。

## 技术栈

| 层 | 技术选型 |
|----|---------|
| 语言 | Python 3.12+ |
| AI 框架 | LangChain + LangGraph |
| 向量库 | ChromaDB（本地，后续可升级） |
| 知识图谱 | Neo4j（可选，Phase 4+） |
| 模型 | OpenAI API / 兼容接口 |
| 可观测性 | LangSmith |
| 数据存储 | SQLite |
| 数据模拟 | Faker + 自定义生成脚本 |

## 学习路线（5 个阶段）

| Phase | 能力 | 核心技术 | 复杂度 |
|:-----|------|---------|:------:|
| 1 | 套餐查询机器人 | RAG + 文档加载 | ⭐ |
| 2 | 账单缴费助手 | Tool Calling + Function Calling | ⭐⭐ |
| 3 | 故障诊断 Agent | Agent + 多步推理 | ⭐⭐⭐ |
| 4 | 携号转网挽留工作流 | LangGraph 状态机 + Human-in-loop | ⭐⭐⭐⭐ |
| 5 | 客户流失预警系统 | Multi-Agent 协作 | ⭐⭐⭐⭐⭐ |

## 业务数据模型

```
Customer (客户)
├── customer_id, name, phone, id_card
├── plan_id → Plan
├── status (active/inactive/transferred)
├── created_at, churn_risk_score
└── churn_risk_level (low/medium/high)

Plan (套餐)
├── plan_id, name, type (prepaid/postpaid/ broadband)
├── monthly_fee, data_limit, call_minutes
├── description, status
└── promotions → Promotion[]

Billing (账单)
├── bill_id, customer_id, plan_id
├── period_start, period_end
├── total_amount, paid_amount, status
├── due_date, paid_at
└── line_items → LineItem[]

ServiceTicket (工单)
├── ticket_id, customer_id
├── type (fault/complaint/transfer)
├── status (open/in_progress/resolved/closed)
├── description, resolution
├── created_at, resolved_at
└── diagnosis_steps → DiagnosisStep[]

Interaction (交互记录)
├── interaction_id, customer_id
├── channel (chat/phone/app)
├── intent, sentiment
├── summary
└── created_at
```

## 目录结构

```
telecom-crm-agent/
├── openspec/
│   ├── project.md           # 本文件 — 项目上下文
│   ├── AGENTS.md            # AI 工作流说明书
│   ├── config.yaml          # 项目配置
│   ├── specs/               # 能力规范
│   │   ├── package-query/   # Phase 1: 套餐查询 RAG
│   │   ├── billing-ops/     # Phase 2: 账单缴费
│   │   ├── fault-diagnosis/ # Phase 3: 故障诊断
│   │   ├── retention-workflow/ # Phase 4: 携号转网挽留
│   │   └── churn-prediction/   # Phase 5: 流失预警
│   └── changes/             # 变更提案
│       └── archive/
├── data/
│   ├── seed_data.py         # 模拟数据生成脚本
│   ├── crm.db               # SQLite 数据库
│   └── knowledge_base/      # 知识库文档（RAG 用）
├── src/
│   ├── rag_engine/          # Phase 1
│   ├── tools/               # Phase 2
│   ├── agents/              # Phase 3
│   ├── workflows/           # Phase 4
│   └── multi_agent/         # Phase 5
├── tests/
├── requirements.txt
└── README.md
```
