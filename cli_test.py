#!/usr/bin/env python
"""交互式 CLI 测试工具

支持 Phase 1（套餐查询 RAG）和 Phase 2（账单缴费助手）。
输入问题按回车，输入 q/quit 退出，输入 .phase 切换模式。
"""

import os
import warnings
from typing import Optional

warnings.filterwarnings("ignore", category=DeprecationWarning)
os.environ["PYTHONWARNINGS"] = "ignore"
os.environ["LANGCHAIN_TRACING_V2"] = "false"


def run_default():
    from src.unified_agent import UnifiedAgent

    agent = UnifiedAgent()
    print("  统一入口模式，可问：")
    print("    - 有什么流量多的套餐？")
    print("    - 帮我查一下手机号13822049594的信息")
    print("    - 家里上不了网")
    print("    - 我要携号转网")
    print("    - 分析客户 cust_003 的流失风险")
    print()

    def answer(q: str) -> str:
        result = agent.chat(q)
        route_name = agent.last_route_name
        return f"[{route_name}]\n{result}"

    return answer


def run_phase1():
    from src.rag_engine.qa_chain import QAChain

    qa = QAChain()
    print("  试试问这些问题：")
    print("    - 有什么流量多的套餐？")
    print("    - 最便宜的套餐是什么？")
    print("    - 5G畅享套餐99元和159元哪个适合我？")
    print("    - 我看小说多，推荐什么")
    print("    - 今天股市怎么样？（测试无关问题拦截）")
    print()

    def answer(q: str) -> str:
        return qa.answer(q)

    return answer


def run_phase2():
    from src.tools.billing_agent import BillingAgent

    agent = BillingAgent()
    print("  试试问这些问题：")
    print("    - 我的手机号是13822049594，帮我查一下信息")
    print("    - 我这个月话费多少？手机号13853565825")
    print("    - 查一下cust_001过去3个月的账单")
    print("    - 帮我写一首诗（测试无关问题拦截）")
    print()

    def answer(q: str) -> str:
        return agent.chat(q)

    return answer


def run_phase3():
    from src.agents.diagnosis_agent import DiagnosisAgent

    agent = DiagnosisAgent()
    print("  试试问这些问题：")
    print("    - 家里上不了网")
    print("    - 亮红灯")
    print("    - 重启了还是不行")
    print("    - 信号很差，经常掉线")
    print()

    def answer(q: str) -> str:
        return agent.chat(q)

    return answer


def run_phase4():
    from src.workflows.retention_agent import RetentionWorkflow

    agent = RetentionWorkflow()
    print("  试试问这些问题：")
    print("    - 我要携号转网")
    print("    - 套餐太贵了")
    print("    - 可以接受（接受方案）/ 不要了（拒绝方案）")
    print()

    def answer(q: str) -> str:
        return agent.chat(q)

    return answer


def run_phase5():
    from src.multi_agent.churn_agents import ChurnAgent

    agent = ChurnAgent()
    print("  试试：")
    print("    - 分析客户 cust_003 的流失风险")
    print("    - 分析客户 cust_002 的流失风险")
    print()

    def answer(q: str) -> str:
        # 提取客户ID
        import re
        m = re.search(r"cust_\w+", q)
        if m:
            return agent.analyze(m.group(0).lower())
        return "请提供客户ID，例如：分析客户 cust_003 的流失风险"

    return answer


PHASES = {
    "0": {"name": "统一入口（自动路由）", "init": run_default},
    "1": {"name": "套餐查询 RAG", "init": run_phase1},
    "2": {"name": "账单缴费助手", "init": run_phase2},
    "3": {"name": "故障诊断 Agent", "init": run_phase3},
    "4": {"name": "携号转网挽留", "init": run_phase4},
    "5": {"name": "流失预警分析", "init": run_phase5},
}


def main():
    import sys
    import time

    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore

    phase_id = "0"  # 默认统一入口
    answer_fn: Optional = None

    print("=" * 56)
    print("  电信 CRM 智能助手")
    print("=" * 56)
    print("  命令：")
    print("    .phase0  — 统一入口（默认，自动路由）")
    print("    .phase1  — 套餐查询 RAG")
    print("    .phase2  — 账单缴费")
    print("    .phase3  — 故障诊断")
    print("    .phase4  — 携号转网挽留")
    print("    .phase5  — 流失预警分析")
    print("    .help    — 显示当前模式提示")
    print("    q/quit   — 退出")
    print()

    while True:
        if answer_fn is None:
            phase_name = PHASES[phase_id]["name"]
            print(f">>> 当前模式：{phase_name}（正在初始化...）", end=" ", flush=True)
            start = time.time()
            try:
                answer_fn = PHASES[phase_id]["init"]()
                elapsed = time.time() - start
                print(f"✓ {elapsed:.1f}s")
            except Exception as e:
                print(f"✗ 初始化失败：{e}")
                answer_fn = None
                phase_id = {"0": "1", "1": "2", "2": "3", "3": "4", "4": "5", "5": "0"}.get(phase_id, "0")
                continue

        try:
            question = input("🙋 你: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if not question:
            continue
        if question.lower() in ("q", "quit", "exit"):
            break

        # 模式切换
        if question.startswith("."):
            cmd = question[1:]
            if cmd == "phase0":
                phase_id = "0"
                answer_fn = None
                print("→ 切换到统一入口模式\n")
                continue
            elif cmd == "phase1":
                phase_id = "1"
                answer_fn = None
                print("→ 切换到套餐查询模式\n")
                continue
            elif cmd == "phase2":
                phase_id = "2"
                answer_fn = None
                print("→ 切换到账单缴费模式\n")
                continue
            elif cmd == "phase3":
                phase_id = "3"
                answer_fn = None
                print("→ 切换到故障诊断模式\n")
                continue
            elif cmd == "phase4":
                phase_id = "4"
                answer_fn = None
                print("→ 切换到携号转网挽留模式\n")
                continue
            elif cmd == "phase5":
                phase_id = "5"
                answer_fn = None
                print("→ 切换到流失预警分析模式\n")
                continue
            elif cmd == "help":
                phase_name = PHASES[phase_id]["name"]
                print(f"当前模式：{phase_name}")
                # 重新打印该模式的提示问题
                PHASES[phase_id]["init"]()
                continue
            else:
                print(f"未知命令：{question}，输入 .help 查看可用命令")
                continue

        phase_name = PHASES[phase_id]["name"]
        print(f"🤖 [{phase_name}] ", end="", flush=True)
        start = time.time()
        try:
            answer = answer_fn(question)
            elapsed = time.time() - start
            print(answer)
            print(f"\n[耗时 {elapsed:.1f}s]\n")
        except Exception as e:
            print(f"出错了：{e}\n")


if __name__ == "__main__":
    main()
