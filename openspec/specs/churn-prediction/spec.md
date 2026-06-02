## Purpose

构建多智能体协作系统（Multi-Agent），实现客户流失预警和主动干预。多个专业 Agent 分工协作：数据分析 Agent 检测流失信号，策略 Agent 制定挽留方案，审核 Agent 交叉验证方案合理性。

## Requirements

### Requirement: 流失风险分析
系统 SHALL 由数据分析 Agent 检测客户流失风险信号，输出风险评分。

#### Scenario: 检测流失信号
- GIVEN 系统中存在客户行为数据
- WHEN 数据分析 Agent 执行分析
- THEN 检测以下流失信号类别：
  - 用量下降：近 30 天用量较前 30 天下降 30%+
  - 服务质变：近 7 天有故障投诉工单
  - 缴费摩擦：近 3 期账单有逾期记录
  - 联系频密：近 30 天客服联系 3 次+
  - 合约到期：合约在 60 天内到期
- AND 输出每个信号的风险权重和综合评分

#### Scenario: 生成客户风险画像
- GIVEN 已检测到流失信号
- WHEN 数据分析 Agent 完成分析
- THEN 输出结构化客户画像：基础信息、消费趋势、服务体验、风险评分
- AND 风险等级标注（high/medium/low）

### Requirement: 挽留策略生成
系统 SHALL 由策略 Agent 基于风险画像生成个性化挽留方案。

#### Scenario: 生成挽留方案
- GIVEN 数据分析 Agent 已输出客户风险画像
- WHEN 策略 Agent 收到画像数据
- THEN 根据风险原因匹配挽留策略：
  - 价格敏感 → 折扣方案/降级套餐推荐
  - 服务体验差 → 补偿方案（赠流量/减免月费）
  - 合约到期 → 续约优惠/升级方案
- AND 输出方案的预期效果评分

### Requirement: 方案交叉验证
系统 SHALL 由审核 Agent 对挽留方案进行可行性审核，与策略 Agent 进行多轮"对抗辩论"。

#### Scenario: 审核 Agent 质疑方案
- GIVEN 策略 Agent 生成挽留方案
- WHEN 审核 Agent 审查方案
- THEN 审核 Agent 从以下角度质疑：
  - 成本角度："这个折扣力度是否超出预算？"
  - 效果角度："该客户历史投诉 5 次，折扣能否真正挽留？"
  - 合规角度："该方案是否符合赠送规则？"
- AND 策略 Agent 回应质疑并调整方案
- AND 最多 3 轮辩论后达成一致或升级给人工资审

### Requirement: 主动触达流程
系统 SHALL 基于分析结果生成主动客服触达工单。

#### Scenario: 生成主动关怀工单
- GIVEN 客户流失风险评分为 high
- WHEN 多 Agent 协作确认挽留方案
- THEN 创建主动关怀工单：客户风险摘要 + 推荐方案 + 建议沟通话术
- AND 工单推送到客服系统分配专人跟进

## Design

### Multi-Agent 架构

```
                     ┌─────────────────────────┐
                     │    Supervisor Agent      │
                     │  (任务分发 + 结果汇总)    │
                     └────┬──────┬──────┬──────┘
                          │      │      │
              ┌───────────┘      │      └───────────┐
              ▼                  ▼                  ▼
    ┌────────────────┐ ┌──────────────┐ ┌────────────────┐
    │  Data Analyst  │ │   Strategy   │ │   Auditor     │
    │  数据分析 Agent │ │  策略 Agent   │ │  审核 Agent    │
    ├────────────────┤ ├──────────────┤ ├────────────────┤
    │ - 行为分析     │ │ - 方案生成   │ │ - 可行性检查   │
    │ - 风险评分     │ │ - 策略匹配   │ │ - 成本核算     │
    │ - 画像构建     │ │ - 效果预估   │ │ - 对抗质疑     │
    └────────────────┘ └──────────────┘ └────────────────┘
                          │         ▲
                          │  辩论   │
                          └─────────┘
```

### Agent 通信协议

```python
class AgentMessage(TypedDict):
    sender: str                # "analyst" / "strategy" / "auditor"
    receiver: str              # "supervisor" / agent name
    message_type: str          # "analysis_result" / "proposal" / "review" / "rebuttal"
    payload: dict              # 消息体
    confidence: float          # 置信度 0-1
    timestamp: str
```

### 关键技术决策

- Supervisor Agent 负责任务分发和最终结果汇总
- Agent 间通过结构化消息通信（不是自然语言乱聊）
- 辩论机制：最多 3 轮，防止无限循环
- 辩论记录写入审计日志，供事后分析
- 每个 Agent 有独立的 system prompt 和工具集
- 使用 LangGraph 的 `Send` API 实现并行 Agent 执行
