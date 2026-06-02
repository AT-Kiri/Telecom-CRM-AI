## Purpose

用户可以通过自然语言查询电信套餐信息。系统需要理解用户的查询意图，从知识库中检索相关套餐信息，并给出准确的回答。这是整个项目的基础能力，覆盖 RAG 管线的完整搭建。

## Requirements

### Requirement: 套餐知识库构建
系统 SHALL 从结构化套餐数据构建向量知识库，支持语义检索。

#### Scenario: 构建套餐知识库
- GIVEN 系统中存在 5 个以上电信套餐数据
- WHEN 执行知识库构建脚本
- THEN 向量库中包含所有套餐的 embedding
- AND 每个套餐文档包含：名称、月费、流量、通话分钟、副卡、优惠活动等字段

### Requirement: 套餐查询问答
系统 SHALL 接受自然语言查询，返回相关的套餐推荐和解释。

#### Scenario: 按需求推荐套餐
- GIVEN 一个已构建的套餐知识库
- WHEN 用户询问"流量多的套餐有什么"
- THEN 系统返回 TOP-3 高流量套餐的名称、月费和流量额度
- AND 回答中包含数据来源引用

#### Scenario: 套餐对比
- GIVEN 一个已构建的套餐知识库
- WHEN 用户询问"套餐A和套餐B哪个更适合我"
- THEN 系统对比两个套餐的关键差异（价格、流量、通话）
- AND 给出基于用户描述需求的选择建议

#### Scenario: 模糊查询
- GIVEN 一个已构建的套餐知识库
- WHEN 用户询问"有没有便宜的套餐"
- THEN 系统理解"便宜"为低月费或高性价比
- AND 返回 3 个最低月费套餐并说明各自特点

### Requirement: 查询无结果处理
系统 SHALL 在无法找到相关信息时明确告知用户，而不是编造答案。

#### Scenario: 知识库无匹配
- GIVEN 一个已构建的套餐知识库
- WHEN 用户询问套餐知识库范围外的问题（如"股票推荐"）
- THEN 系统回复"我无法回答这个问题，请咨询电信套餐相关问题"
- AND 给出可查询的问题示例引导

## Design

### RAG 管线架构

```
用户查询 → Query Rewrite → 向量检索 → 重排序 → LLM 生成 → 回答
```

### 文档结构（每个套餐一条记录）

```json
{
  "id": "plan_001",
  "name": "5G 畅享套餐 99元",
  "type": "prepaid",
  "monthly_fee": 99,
  "data_limit_gb": 30,
  "call_minutes": 500,
  "extra_features": ["副卡2张免费", "视频会员任选"],
  "promotion": "首年8折",
  "suitable_for": "中等流量用户，适合日常刷视频、社交"
}
```

### 关键技术决策

- 使用 ChromaDB 本地向量库，降低起步门槛
- 采用 `text-embedding-3-small` 做 embedding
- 检索策略：先 top-K=5 检索，再 LLM 重排序到 top-3
- Query Rewrite 将口语化查询转为检索友好的表述
