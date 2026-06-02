## Purpose

在 Tool Calling 基础上构建具备多步推理能力的 Agent，处理宽带/手机故障诊断场景。Agent 需要像一名经验丰富的客服人员一样，按照诊断流程逐步排查问题。

## Requirements

### Requirement: 宽带故障诊断
系统 SHALL 按照标准排障流程引导用户完成宽带故障诊断，自动生成工单。

#### Scenario: 宽带断网诊断 — 光猫问题
- GIVEN 用户报告宽带断网
- WHEN 用户说"家里上不了网"
- THEN 系统按以下流程排查：
  - 第一步：询问光猫指示灯状态
  - 第二步：根据指示灯状态（红灯/闪红灯/正常）给出对应处理建议
  - 第三步：如电源重启后仍未解决，创建维修工单
- AND 每个步骤记录到诊断日志

#### Scenario: 宽带断网诊断 — 账户欠费
- GIVEN 用户报告宽带断网
- WHEN 用户说"网断了，但光猫正常"
- THEN 系统调用账单查询工具检查欠费状态
- AND 如确认欠费，告知用户缴费后可自动恢复
- AND 提供缴费链接/缴费引导

### Requirement: 手机信号故障诊断
系统 SHALL 通过多步排查定位手机信号问题原因。

#### Scenario: 信号差排查
- GIVEN 用户报告手机信号问题
- WHEN 用户说"信号很差，经常掉线"
- THEN 系统询问：所在位置、持续时间、是否特定区域
- AND 检查用户套餐是否达到高速流量上限
- AND 给出对应建议（重启/换位置/查询基站维护公告/升套餐）

### Requirement: 排障失败升级
系统 SHALL 在诊断无法解决问题时自动创建工单并升级到人工。

#### Scenario: 自动创建维修工单
- GIVEN 已完成所有标准排障步骤
- WHEN 问题仍未解决
- THEN 系统创建 ServiceTicket，包含：
  - 客户信息、问题描述、已执行的诊断步骤及结果
  - 工单状态为 "open"，优先级根据问题类型自动判断
- AND 告知用户工单编号和预计响应时间

## Design

### Agent 架构

```
用户输入 → 意图识别 → 故障分类
  ├── 宽带故障 → 诊断流程 Agent（多步工具调用）
  │   ├── check_modem_status
  │   ├── check_account_status
  │   ├── check_network_outage
  │   └── create_ticket
  └── 手机故障 → 诊断流程 Agent
      ├── check_signal_area
      ├── check_data_usage
      ├── check_maintenance
      └── create_ticket
```

### 诊断决策树（宽带断网）

```
用户报告断网
├── 光猫指示灯异常？ → 重启光猫 → 恢复？→ 结束
│                                     → 未恢复 → 创建工单
├── 光猫正常 → 查询欠费 → 欠费？→ 引导缴费
│                           → 未欠费 → 查询区域故障
│                               → 区域故障？→ 告知预计修复时间
│                               → 无故障 → 创建工单
```

### 关键技术决策

- 使用 LangChain Agent（ReAct 模式）
- 每个诊断步骤是独立的 Tool，方便测试和复用
- 诊断日志记录到数据库，用于后续分析和优化
- 限制 Agent 最大迭代次数（`max_iterations=10`），防止死循环
