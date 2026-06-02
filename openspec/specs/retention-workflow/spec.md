## Purpose

引入 LangGraph 状态机管理复杂业务流程。以携号转网挽留为场景，构建一个包含多步骤、有条件分支、人工审核介入（Human-in-the-loop）的生产级工作流。这是从简单 Agent 到可控工作流的关键升级。

## Requirements

### Requirement: 携号转网意图识别
系统 SHALL 在对话中识别用户的携号转网意图，启动挽留流程。

#### Scenario: 识别转网意图
- GIVEN 用户正在与客服 Agent 对话
- WHEN 用户表达"我要转网"、"携号转网"、"转到其他运营商"等意图
- THEN 系统确认用户意图
- AND 启动挽留工作流，记录转网原因分类

### Requirement: 挽留工作流
系统 SHALL 执行多步骤挽留流程，包含原因分析、个性化方案生成、人工审核节点。

#### Scenario: 完整挽留流程
- GIVEN 已确认用户转网意图
- WHEN 挽留工作流启动
- THEN 工作流按以下状态流转：
  1. `collect_reason` — 收集转网原因（价格/信号/服务/携号不便）
  2. `analyze_customer` — 查询客户画像：在网时长、月消费、历史投诉
  3. `generate_retention_offer` — 基于原因和画像生成挽留方案
  4. `human_review` — **人工审核节点**（Human-in-the-loop），等待人工确认方案
  5. `present_offer` — 向用户展示挽留方案
  6. `handle_decision` — 用户接受→执行方案；拒绝→启动转网流程
- AND 每个节点记录状态、输入输出到审计日志

#### Scenario: 挽留方案生成逻辑
- GIVEN 用户转网原因为"资费太贵"
- WHEN 进入 `generate_retention_offer` 节点
- THEN 系统查询用户当前套餐，对比可用优惠套餐
- AND 生成包含以下要素的挽留方案：
  - 当前套餐与推荐套餐的价格对比
  - 专属优惠（如月费 8 折、赠送流量包）
  - 在网时长权益损失提醒
- AND 方案结构化存储供人工审核

### Requirement: 人工审核节点
系统 SHALL 在关键决策点支持人工审核介入（Human-in-the-loop）。

#### Scenario: 人工审核挽留方案
- GIVEN 挽留方案已生成
- WHEN 工作流进入 `human_review` 节点
- THEN 系统暂停等待人工审核结果
- AND 审核页面展示：客户信息、转网原因、生成的方案
- AND 人工审核员可以：批准/驳回/修改方案
- AND 审核结果返回后工作流继续执行

### Requirement: 挽留结果记录
系统 SHALL 记录挽留流程的完整过程和结果。

#### Scenario: 记录挽留结果
- GIVEN 挽留流程结束（用户接受或拒绝）
- WHEN 流程到达终止节点
- THEN 保存完整的挽留记录：客户ID、原因、方案、审核人、结果、时间线
- AND 更新客户状态和 churn_risk_score

## Design

### LangGraph 状态图

```
                    ┌──────────────┐
                    │ collect_reason│
                    └──────┬───────┘
                           │
                    ┌──────▼───────┐
                    │ analyze_cust │
                    └──────┬───────┘
                           │
                    ┌──────▼──────────┐
                    │gen_retention_offer│
                    └──────┬──────────┘
                           │
                    ┌──────▼──────┐
                    │ human_review │◄── Human-in-the-loop
                    └──────┬──────┘
                           │
                    ┌──────▼──────┐
                    │ present_offer│
                    └──────┬──────┘
                           │
                ┌──────────┴──────────┐
                ▼                     ▼
        ┌──────────────┐    ┌──────────────────┐
        │ accept: apply │    │ reject: init_transfer│
        └──────┬───────┘    └────────┬─────────┘
               │                     │
               └─────────┬───────────┘
                         ▼
                  ┌──────────────┐
                  │   end_node   │
                  └──────────────┘
```

### 状态定义

```python
class RetentionState(TypedDict):
    customer_id: str
    reason: str                    # 转网原因
    reason_category: str           # price/signal/service/other
    customer_profile: dict         # 客户画像
    retention_offer: dict          # 挽留方案
    offer_status: str              # pending/approved/rejected
    human_review_comment: str
    final_decision: str            # accept/reject
    audit_log: List[dict]          # 完整审计轨迹
```

### 关键技术决策

- 使用 LangGraph 的 `StateGraph` 构建状态机
- `human_review` 节点使用 `interrupt_before` 实现暂停
- 每个节点是纯函数，输入=状态，输出=更新后的状态
- 审计日志不可篡改（append-only list）
