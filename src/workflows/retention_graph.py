"""携号转网挽留工作流 — LangGraph 状态机

状态流转：
collect_reason → analyze_customer → gen_offer → human_review(interrupt) → present_offer → handle_decision → end
"""

import json
import sqlite3
import warnings
from datetime import datetime
from typing import Annotated, Literal, TypedDict

import operator
from langgraph.checkpoint.memory import MemorySaver
from langgraph.constants import END
from langgraph.graph import StateGraph

from src.config import DB_PATH

warnings.filterwarnings("ignore", category=DeprecationWarning)


class RetentionState(TypedDict):
    """携号转网挽留工作流状态。"""

    step: str
    customer_id: str
    reason: str
    reason_category: Literal["price", "signal", "service", "other"]
    customer_profile: dict
    retention_offer: dict
    offer_status: Literal["pending", "approved", "rejected"]
    human_review_comment: str
    final_decision: Literal["accept", "reject", ""]
    audit_log: Annotated[list, operator.add]


def _now() -> str:
    return datetime.now().isoformat()


def _query_customer(customer_id: str) -> dict:
    """从数据库查询客户和套餐信息。"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    row = conn.execute(
        "SELECT c.*, p.name as plan_name, p.monthly_fee, "
        "p.data_limit_gb, p.call_minutes "
        "FROM customers c LEFT JOIN plans p ON c.plan_id = p.plan_id "
        "WHERE c.customer_id = ?",
        (customer_id,),
    ).fetchone()
    conn.close()

    if not row:
        return {"error": f"客户 {customer_id} 未找到"}

    # 查询近期投诉工单数
    conn2 = sqlite3.connect(DB_PATH)
    complaint_count = conn2.execute(
        "SELECT COUNT(*) FROM service_tickets "
        "WHERE customer_id = ? AND type IN ('fault', 'complaint') "
        "AND created_at >= date('now', '-6 months')",
        (customer_id,),
    ).fetchone()[0]
    conn2.close()

    return {
        "customer_id": row["customer_id"],
        "name": row["name"],
        "plan_name": row["plan_name"],
        "monthly_fee": row["monthly_fee"],
        "data_limit_gb": row["data_limit_gb"],
        "call_minutes": row["call_minutes"],
        "lifetime_months": row["lifetime_months"],
        "churn_risk_score": row["churn_risk_score"],
        "complaints_6m": complaint_count,
    }


def _generate_offer(
    reason_category: str, profile: dict
) -> dict:
    """根据转网原因和客户画像生成挽留方案。"""
    offer = {
        "current_plan": profile.get("plan_name", "未知"),
        "current_fee": profile.get("monthly_fee", 0),
        "reason_category": reason_category,
        "benefits": [],
        "monthly_savings": 0,
        "description": "",
    }

    if reason_category == "price":
        if profile.get("monthly_fee", 0) > 100:
            offer["recommended_plan"] = "降级至 5G 畅享套餐 99元"
            offer["monthly_savings"] = round(profile["monthly_fee"] - 99, 2)
            offer["benefits"] = ["月费 8 折优惠", "赠送 10GB 流量包（6个月）"]
            offer["description"] = (
                f"当前月费 {profile['monthly_fee']}元，建议降级至 99元套餐，"
                f"每月节省 {offer['monthly_savings']}元，再加赠流量包。"
            )
        else:
            offer["recommended_plan"] = "当前套餐月费 8 折"
            offer["monthly_savings"] = round(profile["monthly_fee"] * 0.2, 2)
            offer["benefits"] = [
                f"月费 8 折（每月省 {offer['monthly_savings']}元）",
                "赠送 20GB 流量包（12个月）",
            ]
            offer["description"] = (
                f"当前套餐月费享受 8 折优惠，"
                f"每月仅需 {round(profile['monthly_fee'] * 0.8, 2)}元。"
            )

    elif reason_category == "signal":
        offer["recommended_plan"] = profile.get("plan_name", "当前套餐")
        offer["benefits"] = [
            "赠送 30GB 流量包（3个月）作为补偿",
            "优先网络故障处理通道",
            "信号增强器免费试用",
        ]
        offer["description"] = (
            "针对信号问题我们深感抱歉，将为您开通优先处理通道，"
            "并赠送流量包作为补偿。"
        )

    elif reason_category == "service":
        offer["recommended_plan"] = profile.get("plan_name", "当前套餐")
        offer["benefits"] = [
            "专属客服一对一服务",
            "月费减免 20%（6个月）",
            "赠送 10GB 流量包（12个月）",
        ]
        offer["monthly_savings"] = round(profile.get("monthly_fee", 0) * 0.2, 2)
        offer["description"] = (
            "为您安排专属客服，同时享受月费减免6个月。"
        )

    else:
        offer["recommended_plan"] = profile.get("plan_name", "当前套餐")
        offer["benefits"] = [
            "赠送 20GB 流量包（6个月）",
            "在网时长权益保留",
            "积分翻倍（3个月）",
        ]
        offer["description"] = (
            f"您在网已 {profile.get('lifetime_months', 0)} 个月，"
            "流失将失去累计权益。我们为您准备了专属优惠。"
        )

    return offer


# ===== 节点函数 =====


def collect_reason(state: RetentionState) -> dict:
    """Step 1: 记录转网原因。"""
    reason = state.get("reason", "")
    category = state.get("reason_category", "other")

    audit_entry = {
        "step": "collect_reason",
        "reason": reason,
        "category": category,
        "time": _now(),
    }
    return {
        "step": "collect_reason",
        "reason": reason,
        "reason_category": category,
        "audit_log": [audit_entry],
    }


def analyze_customer(state: RetentionState) -> dict:
    """Step 2: 查询客户画像。"""
    cid = state.get("customer_id", "")
    profile = _query_customer(cid)

    audit_entry = {
        "step": "analyze_customer",
        "customer_id": cid,
        "profile_summary": {
            "plan": profile.get("plan_name"),
            "monthly_fee": profile.get("monthly_fee"),
            "lifetime": profile.get("lifetime_months"),
            "complaints_6m": profile.get("complaints_6m"),
            "churn_risk": profile.get("churn_risk_score"),
        },
        "time": _now(),
    }
    return {
        "step": "analyze_customer",
        "customer_profile": profile,
        "audit_log": [audit_entry],
    }


def generate_retention_offer(state: RetentionState) -> dict:
    """Step 3: 生成挽留方案。"""
    offer = _generate_offer(
        state.get("reason_category", "other"),
        state.get("customer_profile", {}),
    )

    audit_entry = {
        "step": "generate_retention_offer",
        "offer": offer,
        "time": _now(),
    }
    return {
        "step": "gen_offer",
        "retention_offer": offer,
        "audit_log": [audit_entry],
    }


def human_review(state: RetentionState) -> dict:
    """Step 4: 人工审核节点（中断点）。

    图编译时设 interrupt_before 在此节点暂停。
    恢复前应通过 update_state 设置 offer_status / final_decision。
    """
    audit_entry = {
        "step": "human_review",
        "status": state.get("offer_status"),
        "comment": state.get("human_review_comment"),
        "time": _now(),
    }
    return {"audit_log": [audit_entry]}


def present_offer(state: RetentionState) -> dict:
    """Step 5: 展示挽留方案给用户。"""
    audit_entry = {
        "step": "present_offer",
        "offer_status": state.get("offer_status"),
        "time": _now(),
    }
    return {
        "step": "present_offer",
        "audit_log": [audit_entry],
    }


def handle_decision(state: RetentionState) -> dict:
    """Step 6: 处理用户决定。"""
    decision = state.get("final_decision", "")

    audit_entry = {
        "step": "handle_decision",
        "decision": decision,
        "time": _now(),
    }

    result = {
        "step": "handle_decision",
        "final_decision": decision,
        "audit_log": [audit_entry],
    }

    # 更新客户流失风险分
    if decision == "accept" and state.get("customer_id"):
        try:
            conn = sqlite3.connect(DB_PATH)
            conn.execute(
                "UPDATE customers SET churn_risk_score = churn_risk_score * 0.5, "
                "churn_risk_level = 'low' WHERE customer_id = ?",
                (state["customer_id"],),
            )
            conn.commit()
            conn.close()
        except Exception:
            pass

    return result


def end_node(state: RetentionState) -> dict:
    """终止节点。"""
    return {"step": "end", "audit_log": [
        {"step": "end", "time": _now(), "final_decision": state.get("final_decision")}
    ]}


def route_from_decision(state: RetentionState) -> Literal["end_node", "present_offer"]:
    """根据审核结果决定是否继续。"""
    if state.get("offer_status") == "rejected":
        return "end_node"
    return "present_offer"


def route_from_presentation(state: RetentionState) -> Literal["end_node"]:
    """路由到处理节点。"""
    return "end_node"


# ===== 构建图 =====

_graph_builder = StateGraph(RetentionState)

_graph_builder.add_node("collect_reason", collect_reason)
_graph_builder.add_node("analyze_customer", analyze_customer)
_graph_builder.add_node("gen_offer", generate_retention_offer)
_graph_builder.add_node("human_review", human_review)
_graph_builder.add_node("present_offer", present_offer)
_graph_builder.add_node("handle_decision", handle_decision)
_graph_builder.add_node("end_node", end_node)

_graph_builder.set_entry_point("collect_reason")
_graph_builder.add_edge("collect_reason", "analyze_customer")
_graph_builder.add_edge("analyze_customer", "gen_offer")
_graph_builder.add_edge("gen_offer", "human_review")
_graph_builder.add_conditional_edges(
    "human_review",
    route_from_decision,
    {"present_offer": "present_offer", "end_node": "end_node"},
)
_graph_builder.add_edge("present_offer", "handle_decision")
_graph_builder.add_edge("handle_decision", "end_node")

retention_graph = _graph_builder.compile(
    checkpointer=MemorySaver(),
    interrupt_before=["human_review"],
)
