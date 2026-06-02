"""客户流失预警 Multi-Agent 系统

三个专业 Agent 协作：
- Data Analyst：检测流失信号，生成风险画像
- Strategy：制定挽留方案
- Auditor：交叉验证方案可行性
"""

import json
import sqlite3
import uuid
import warnings
from datetime import datetime, timedelta
from typing import Any, Optional

from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI

from src.config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL, DB_PATH

warnings.filterwarnings("ignore", category=DeprecationWarning)

# ============================================================
# 工具函数（数据分析 + 建单）
# ============================================================


def _query_customer_data(customer_id: str) -> dict:
    """查询客户完整数据用于分析。"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    # 基本信息
    cust = conn.execute(
        "SELECT c.*, p.name as plan_name, p.monthly_fee, p.data_limit_gb "
        "FROM customers c LEFT JOIN plans p ON c.plan_id = p.plan_id "
        "WHERE c.customer_id = ?",
        (customer_id,),
    ).fetchone()
    if not cust:
        conn.close()
        return {"error": "客户未找到"}

    # 最近6个月账单
    bills = conn.execute(
        "SELECT total_amount, status, due_date, paid_at FROM billings "
        "WHERE customer_id = ? ORDER BY period_start DESC LIMIT 6",
        (customer_id,),
    ).fetchall()

    # 最近工单
    tickets = conn.execute(
        "SELECT type, status, created_at FROM service_tickets "
        "WHERE customer_id = ? AND created_at >= date('now', '-30 days')",
        (customer_id,),
    ).fetchall()

    # 最近30天交互
    interactions = conn.execute(
        "SELECT intent, sentiment, created_at FROM interactions "
        "WHERE customer_id = ? AND created_at >= date('now', '-30 days')",
        (customer_id,),
    ).fetchall()

    conn.close()

    return {
        "customer_id": cust["customer_id"],
        "name": cust["name"],
        "plan_name": cust["plan_name"],
        "monthly_fee": cust["monthly_fee"],
        "data_limit_gb": cust["data_limit_gb"],
        "lifetime_months": cust["lifetime_months"],
        "churn_risk_score": cust["churn_risk_score"],
        "status": cust["status"],
        "recent_bills": [
            {"amount": b["total_amount"], "status": b["status"],
             "due": b["due_date"], "paid": b["paid_at"]}
            for b in bills
        ],
        "recent_tickets": [
            {"type": t["type"], "status": t["status"], "date": t["created_at"]}
            for t in tickets
        ],
        "recent_interactions": [
            {"intent": i["intent"], "sentiment": i["sentiment"], "date": i["created_at"]}
            for i in interactions
        ],
    }


def _detect_signals(data: dict) -> list[dict]:
    """检测流失信号。"""
    signals = []
    bills = data.get("recent_bills", [])

    # 信号1：缴费摩擦
    overdue_count = sum(1 for b in bills if b["status"] == "unpaid")
    if overdue_count >= 2:
        signals.append({
            "type": "payment_friction",
            "detected": True,
            "detail": f"近6期账单中有 {overdue_count} 期未缴清",
            "weight": 0.3,
        })

    # 信号2：服务质变
    tickets = data.get("recent_tickets", [])
    fault_count = sum(1 for t in tickets if t["type"] in ("fault", "complaint"))
    if fault_count > 0:
        signals.append({
            "type": "service_issue",
            "detected": True,
            "detail": f"近30天有 {fault_count} 个故障/投诉工单",
            "weight": 0.25,
        })

    # 信号3：联系频密
    interactions = data.get("recent_interactions", [])
    contact_count = len(interactions)
    if contact_count >= 3:
        signals.append({
            "type": "frequent_contact",
            "detected": True,
            "detail": f"近30天客服联系 {contact_count} 次",
            "weight": 0.2,
        })

    # 信号4：合约到期
    lifetime = data.get("lifetime_months", 0)
    if 10 <= lifetime <= 14 or 22 <= lifetime <= 26:
        signals.append({
            "type": "contract_expiry",
            "detected": True,
            "detail": f"在网 {lifetime} 个月，可能临近合约到期",
            "weight": 0.15,
        })

    # 信号5：已有流失风险分
    risk = data.get("churn_risk_score", 0)
    if risk > 0.5:
        signals.append({
            "type": "existing_risk",
            "detected": True,
            "detail": f"已有流失风险评分 {risk}",
            "weight": 0.3,
        })

    if not signals:
        signals.append({
            "type": "no_signals",
            "detected": False,
            "detail": "未检测到明显流失信号",
            "weight": 0,
        })

    return signals


def _score_risk(signals: list[dict]) -> tuple[float, str]:
    """根据信号计算综合风险评分。"""
    total = sum(s["weight"] for s in signals if s["detected"])
    total = min(total, 1.0)
    level = "low"
    if total >= 0.5:
        level = "high"
    elif total >= 0.25:
        level = "medium"
    return round(total, 2), level


def _create_outreach_ticket(
    customer_id: str, risk_summary: str, proposal: str
) -> str:
    """创建主动关怀工单。"""
    ticket_id = f"outreach_{uuid.uuid4().hex[:8]}"
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")

    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "INSERT INTO service_tickets "
        "(ticket_id, customer_id, type, status, description, priority, created_at) "
        "VALUES (?, ?, 'outreach', 'open', ?, 'high', ?)",
        (ticket_id, customer_id, f"主动关怀：{risk_summary}\n{proposal}", now_str),
    )
    conn.commit()
    conn.close()
    return ticket_id


# ============================================================
# Agent Prompts
# ============================================================

_ANALYST_PROMPT = ChatPromptTemplate.from_messages([
    ("system",
     "你是电信CRM的数据分析师。根据客户数据输出分析结果。\n"
     "只输出以下格式：\n"
     "RISK_SCORE=风险评分(0-1)\n"
     "RISK_LEVEL=low/medium/high\n"
     "SIGNALS=信号列表（用 | 分隔）\n"
     "SUMMARY=分析摘要"),
    ("human", "客户数据：{data}"),
])

_STRATEGY_PROMPT = ChatPromptTemplate.from_messages([
    ("system",
     "你是电信CRM的挽留策略专家。根据客户风险画像生成挽留方案。\n"
     "只输出以下格式：\n"
     "ACTION=建议行动\n"
     "OFFER=挽留方案描述\n"
     "EFFECTIVENESS=预期效果评分(0-1)\n"
     "RATIONALE=理由"),
    ("human", "风险画像：{profile}"),
])

_AUDITOR_PROMPT = ChatPromptTemplate.from_messages([
    ("system",
     "你是电信CRM的审核专家，负责审查挽留方案的可行性。\n"
     "从成本、效果、合规三个角度审查。\n"
     "只输出以下格式：\n"
     "APPROVED=yes/no\n"
     "ISSUES=问题列表（用 | 分隔，无问题则填none）\n"
     "REVIEW=审核意见"),
    ("human", "方案：{proposal}\n\n风险画像：{profile}"),
])


class ChurnAgent:
    """客户流失预警 Multi-Agent 系统。

    流程：数据分析 → 策略生成 → 审核辩论 → 工单创建。
    """

    def __init__(self, llm: Optional[ChatOpenAI] = None):
        self._llm = llm or ChatOpenAI(
            model=DEEPSEEK_MODEL,
            openai_api_key=DEEPSEEK_API_KEY,
            openai_api_base=DEEPSEEK_BASE_URL,
            temperature=0,
        )
        self.reset()

    def reset(self):
        self._state = {
            "customer_id": None,
            "raw_data": None,
            "signals": [],
            "risk_score": 0,
            "risk_level": "low",
            "proposal": None,
            "debate_rounds": 0,
            "audit_approved": False,
            "audit_issues": [],
            "ticket_id": None,
        }

    def _run_analyst(self, customer_id: str) -> dict:
        """Data Analyst：分析流失风险。"""
        data = _query_customer_data(customer_id)
        if "error" in data:
            return {"error": data["error"]}

        signals = _detect_signals(data)
        score, level = _score_risk(signals)

        # 用 LLM 生成分析摘要
        r = self._llm.invoke(
            _ANALYST_PROMPT.format(
                data=json.dumps(data, ensure_ascii=False, default=str)[:1000]
            )
        )
        summary = ""
        for line in r.content.strip().split("\n"):
            if line.startswith("SUMMARY="):
                summary = line.split("=", 1)[1].strip()

        result = {
            "customer_id": customer_id,
            "name": data.get("name"),
            "plan_name": data.get("plan_name"),
            "signals": signals,
            "risk_score": score,
            "risk_level": level,
            "summary": summary,
        }
        return result

    def _run_strategy(self, profile: dict) -> dict:
        """Strategy Agent：生成挽留方案。"""
        r = self._llm.invoke(
            _STRATEGY_PROMPT.format(
                profile=json.dumps(profile, ensure_ascii=False)[:1500]
            )
        )
        result = {"action": "", "offer": "", "effectiveness": 0, "rationale": ""}
        for line in r.content.strip().split("\n"):
            if line.startswith("ACTION="):
                result["action"] = line.split("=", 1)[1].strip()
            elif line.startswith("OFFER="):
                result["offer"] = line.split("=", 1)[1].strip()
            elif line.startswith("EFFECTIVENESS="):
                try:
                    result["effectiveness"] = float(line.split("=", 1)[1].strip())
                except ValueError:
                    pass
            elif line.startswith("RATIONALE="):
                result["rationale"] = line.split("=", 1)[1].strip()
        return result

    def _run_auditor(self, proposal: dict, profile: dict) -> dict:
        """Auditor Agent：审核方案。"""
        r = self._llm.invoke(
            _AUDITOR_PROMPT.format(
                proposal=json.dumps(proposal, ensure_ascii=False)[:1000],
                profile=json.dumps(profile, ensure_ascii=False)[:1000],
            )
        )
        result = {"approved": False, "issues": [], "review": ""}
        for line in r.content.strip().split("\n"):
            if line.startswith("APPROVED="):
                result["approved"] = line.split("=", 1)[1].strip().lower() == "yes"
            elif line.startswith("ISSUES="):
                issues = line.split("=", 1)[1].strip()
                result["issues"] = (
                    [] if issues.lower() == "none" else [i.strip() for i in issues.split("|")]
                )
            elif line.startswith("REVIEW="):
                result["review"] = line.split("=", 1)[1].strip()
        return result

    def analyze(self, customer_id: str) -> str:
        """运行完整的多Agent分析流程。

        Args:
            customer_id: 客户ID。

        Returns:
            分析结果报告。
        """
        self.reset()
        self._state["customer_id"] = customer_id

        # Step 1: 数据分析
        profile = self._run_analyst(customer_id)
        if "error" in profile:
            return f"分析失败：{profile['error']}"

        self._state["signals"] = profile.get("signals", [])
        self._state["risk_score"] = profile.get("risk_score", 0)
        self._state["risk_level"] = profile.get("risk_level", "low")

        # 低风险不需要生成方案
        if profile["risk_level"] == "low":
            return (
                f"## 客户流失风险分析\n\n"
                f"客户：{profile.get('name')}（{customer_id}）\n"
                f"套餐：{profile.get('plan_name')}\n"
                f"风险等级：**低** | 评分：{profile['risk_score']}\n\n"
                f"{profile.get('summary', '未检测到明显流失信号。')}\n\n"
                f"当前无需挽留干预。"
            )

        # Step 2: 生成策略
        proposal = self._run_strategy(profile)
        self._state["proposal"] = proposal

        # Step 3: 审核辩论（最多3轮）
        debate_log = []
        for round_num in range(1, 4):
            review = self._run_auditor(proposal, profile)
            self._state["debate_rounds"] = round_num

            debate_log.append({
                "round": round_num,
                "issues": review["issues"],
                "approved": review["approved"],
            })

            if review["approved"]:
                self._state["audit_approved"] = True
                break

            # 未通过：让策略 Agent 调整方案
            self._state["audit_issues"] = review["issues"]
            adjusted = self._run_strategy({
                **profile,
                "previous_issues": review["issues"],
                "review_comment": review["review"],
            })
            proposal = adjusted
            self._state["proposal"] = adjusted

        # Step 4: 创建主动关怀工单（高风险或辩论后通过）
        if profile["risk_level"] == "high" or self._state["audit_approved"]:
            risk_summary = (
                f"流失风险({profile['risk_score']}), "
                f"{len([s for s in profile['signals'] if s.get('detected')])}项信号"
            )
            ticket_id = _create_outreach_ticket(
                customer_id=customer_id,
                risk_summary=risk_summary,
                proposal=str(proposal),
            )
            self._state["ticket_id"] = ticket_id

        # 生成报告
        report_parts = [
            f"## 客户流失风险分析报告\n",
            f"客户：{profile.get('name')}（{customer_id}）",
            f"套餐：{profile.get('plan_name')}",
            f"风险等级：**{profile['risk_level'].upper()}** | 评分：{profile['risk_score']}",
        ]

        detected = [s for s in profile["signals"] if s.get("detected")]
        if detected:
            report_parts.append("\n### 检测到的流失信号")
            for s in detected:
                report_parts.append(f"- {s['type']}（权重{s['weight']}）：{s['detail']}")

        if proposal:
            report_parts.append(f"\n### 挽留方案")
            report_parts.append(f"- 建议行动：{proposal.get('action', '')}")
            report_parts.append(f"- 方案内容：{proposal.get('offer', '')}")
            report_parts.append(f"- 预期效果：{proposal.get('effectiveness', 0)}")

        if debate_log:
            report_parts.append(f"\n### 审核辩论记录（共{len(debate_log)}轮）")
            for d in debate_log:
                status = "通过" if d["approved"] else "需调整"
                issues = "、".join(d["issues"]) if d["issues"] else "无"
                report_parts.append(f"- 第{d['round']}轮：{status}（问题：{issues}）")

        if self._state["ticket_id"]:
            report_parts.append(f"\n### 主动关怀工单已创建")
            report_parts.append(f"工单编号：{self._state['ticket_id']}")

        return "\n".join(report_parts)
