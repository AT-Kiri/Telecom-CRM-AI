# AI 工作流说明书

## 开发模式

本项目遵循 OpenSpec 规范驱动开发（SDD）工作流：

1. **读 spec → 理解需求** — 每个能力有独立 spec.md，先读再动手
2. **逐 Phase 推进** — 从 Phase 1 开始，确认通过后再进入下一 Phase
3. **测试验证需求** — 每个 Scenario 对应一个测试用例，通过即满足需求
4. **变更走提案** — 如需修改已有能力，在 changes/ 下创建变更提案

## Phase 工作流程

```
spec.md（需求） → AI 理解 → 实现 → 测试验证 → 通过 → 下一 Phase
```

## 对 AI 助手的要求

1. **只实现当前 Phase 的需求**，不要超前实现后续 Phase 的功能
2. **测试优先** — 每个 Scenario 先写测试，再写实现
3. **数据模拟先行** — Phase 1 开始前先运行 seed_data.py 生成测试数据
4. **读取 project.md** 了解项目上下文后再开始编码
5. 代码风格：Type Hints + Google-style docstrings + pytest
