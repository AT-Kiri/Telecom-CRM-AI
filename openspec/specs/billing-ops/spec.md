## Purpose

在 RAG 问答基础上，增加工具调用（Tool Calling）能力，让 Agent 能查询真实账单数据并执行缴费操作。用户可以通过自然语言查账单、查缴费记录、模拟缴费。

## Requirements

### Requirement: 账单查询
系统 SHALL 支持根据用户身份查询当前账单和历史账单。

#### Scenario: 查询本期账单
- GIVEN 用户已提供客户标识（手机号或客户ID）
- WHEN 用户询问"我这个月话费多少"
- THEN 系统调用账单查询工具，返回本期账单金额、缴费截止日期
- AND 如果已逾期，提示逾期天数及滞纳金

#### Scenario: 查询历史账单
- GIVEN 用户已提供客户标识
- WHEN 用户询问"过去三个月的账单"
- THEN 系统调用账单查询工具，返回指定时间范围的账单列表
- AND 包含每月的消费总额和缴费状态

### Requirement: 账单缴费
系统 SHALL 支持通过工具调用完成缴费操作。

#### Scenario: 正常缴费
- GIVEN 用户存在未结清账单
- WHEN 用户说"帮我交话费"
- THEN 系统调用缴费工具，传入客户ID和账单ID
- AND 返回缴费成功确认信息，包含缴费金额和余额

#### Scenario: 重复缴费防护
- GIVEN 用户账单已经缴清
- WHEN 用户要求缴费
- THEN 系统调用缴费工具前先检查账单状态
- AND 告知用户"该账单已缴清，无需重复缴费"

### Requirement: 非CRM问题拒绝
系统 SHALL 明确拒绝与电信 CRM 无关的请求。

#### Scenario: 拒绝无关请求
- WHEN 用户问"帮我写一首诗"
- THEN 系统回复"我只能处理电信业务相关问题"
- AND 列出可处理的问题类型：套餐查询、账单查询、缴费

## Design

### 工具清单

| 工具名称 | 参数 | 返回值 |
|---------|------|--------|
| `query_current_bill` | customer_id | bill_id, amount, due_date, status |
| `query_bill_history` | customer_id, months | List[Bill] |
| `pay_bill` | customer_id, bill_id | success, transaction_id, paid_amount |
| `query_customer_info` | phone_or_id | customer_id, name, plan_name, status |

### Tool Calling 架构

```
用户 → LLM（识别意图）→ 选择工具 → 调用工具 → 返回结果 → LLM 组织回答 → 用户
                        ↘ 如需要额外参数 → 反问用户 ↗
```

### 关键技术决策

- 工具函数全部有输入校验和类型注解
- 缴费操作模拟实现，但保留真实接口抽象层
- 工具调用失败有明确错误消息回退
