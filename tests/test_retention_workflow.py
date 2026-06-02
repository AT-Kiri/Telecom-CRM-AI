"""Phase 4: 携号转网挽留工作流测试

覆盖 specs/retention-workflow/spec.md 中所有 Scenario。
"""

import os
import warnings

import pytest

warnings.filterwarnings("ignore", category=DeprecationWarning)
os.environ["PYTHONWARNINGS"] = "ignore"
os.environ["LANGCHAIN_TRACING_V2"] = "false"

from src.workflows.retention_graph import retention_graph, _query_customer, _generate_offer
from src.workflows.retention_agent import RetentionWorkflow


@pytest.fixture(scope="module")
def agent():
    return RetentionWorkflow()


# ============================================================
# Requirement: 携号转网意图识别
# ============================================================


class TestIntentRecognition:
    """Scenario: 识别转网意图"""

    def test_detect_churn_intent(self, agent):
        """识别用户转网意图并启动挽留流程。"""
        agent.reset()
        reply = agent.chat("我要转到其他运营商")
        assert "原因" in reply or "转网" in reply, "应识别转网意图并询问原因"

    def test_ask_reason(self, agent):
        """确认转网原因。"""
        agent.reset()
        agent.chat("我要携号转网")
        reply = agent.chat("你们信号太差了")
        assert "方案" in reply or "套餐" in reply, "收集原因后应生成挽留方案"


# ============================================================
# Requirement: 挽留工作流
# ============================================================


class TestRetentionWorkflow:
    """Scenario: 完整挽留流程"""

    def test_accept_offer(self, agent):
        """用户接受挽留方案。"""
        agent.reset()
        agent.chat("我要转网")
        agent.chat("套餐太贵了")
        reply = agent.chat("可以接受")
        assert "生效" in reply or "感谢" in reply, "接受方案后应确认生效"

    def test_reject_offer(self):
        """用户拒绝挽留方案——通过图直接测试。"""
        config = {"configurable": {"thread_id": "test-reject"}}
        retention_graph.invoke({
            "customer_id": "cust_001",
            "reason": "服务不好",
            "reason_category": "service",
            "customer_profile": {},
            "retention_offer": {},
            "offer_status": "pending",
            "human_review_comment": "",
            "final_decision": "",
            "audit_log": [],
        }, config=config)
        retention_graph.update_state(config, {
            "offer_status": "rejected",
            "human_review_comment": "客户拒绝",
            "final_decision": "reject",
        })
        result = retention_graph.invoke(None, config=config)
        assert result["final_decision"] == "reject", "拒绝后 final_decision 应为 reject"

    def test_offer_generation_price(self):
        """Scenario: 挽留方案生成逻辑——资费原因。"""
        profile = {
            "plan_name": "5G 畅享套餐 159元",
            "monthly_fee": 159,
            "lifetime_months": 24,
        }
        offer = _generate_offer("price", profile)
        assert offer["monthly_savings"] > 0
        assert "折" in "".join(offer.get("benefits", [])) or "节省" in offer.get("description", "")

    def test_offer_generation_signal(self):
        """挽留方案——信号原因。"""
        profile = {"plan_name": "5G 畅享套餐 99元", "monthly_fee": 99}
        offer = _generate_offer("signal", profile)
        assert "补偿" in "".join(offer.get("benefits", [])) or "补偿" in offer.get("description", "")

    def test_offer_generation_service(self):
        """挽留方案——服务原因。"""
        profile = {"plan_name": "5G 畅享套餐 99元", "monthly_fee": 99}
        offer = _generate_offer("service", profile)
        assert "专属" in "".join(offer.get("benefits", [])) or "减免" in offer.get("description", "")


# ============================================================
# Requirement: 挽留结果记录
# ============================================================


class TestRetentionRecording:
    """Scenario: 记录挽留结果"""

    def test_audit_log_recorded(self):
        """挽留流程结束后审计日志完整。"""
        config = {"configurable": {"thread_id": "test-audit"}}

        retention_graph.invoke({
            "customer_id": "cust_005",
            "reason": "太贵了",
            "reason_category": "price",
            "customer_profile": {},
            "retention_offer": {},
            "offer_status": "pending",
            "human_review_comment": "",
            "final_decision": "",
            "audit_log": [],
        }, config=config)

        retention_graph.update_state(config, {
            "offer_status": "approved",
            "human_review_comment": "批准",
            "final_decision": "accept",
        })
        result = retention_graph.invoke(None, config=config)

        assert len(result["audit_log"]) >= 5, "审计日志应包含5个以上步骤"
        steps = [e["step"] for e in result["audit_log"]]
        assert "collect_reason" in steps
        assert "analyze_customer" in steps
        assert "generate_retention_offer" in steps
        assert "human_review" in steps
        assert "handle_decision" in steps

    def test_customer_risk_updated(self):
        """挽留成功后客户流失风险分降低。"""
        import sqlite3
        from src.config import DB_PATH

        conn = sqlite3.connect(DB_PATH)
        before = conn.execute(
            "SELECT churn_risk_score, churn_risk_level FROM customers WHERE customer_id='cust_005'"
        ).fetchone()
        conn.close()

        # 执行挽留流程并接受
        config = {"configurable": {"thread_id": "test-risk"}}
        retention_graph.invoke({
            "customer_id": "cust_005",
            "reason": "太贵了",
            "reason_category": "price",
            "customer_profile": {},
            "retention_offer": {},
            "offer_status": "pending",
            "human_review_comment": "",
            "final_decision": "",
            "audit_log": [],
        }, config=config)
        retention_graph.update_state(config, {
            "offer_status": "approved",
            "human_review_comment": "批准",
            "final_decision": "accept",
        })
        retention_graph.invoke(None, config=config)

        conn = sqlite3.connect(DB_PATH)
        after = conn.execute(
            "SELECT churn_risk_score, churn_risk_level FROM customers WHERE customer_id='cust_005'"
        ).fetchone()
        conn.close()

        assert after[0] < before[0], "挽留后流失风险分应降低"


# ============================================================
# Tool test
# ============================================================


class TestTools:
    """工具函数测试。"""

    def test_query_customer(self):
        profile = _query_customer("cust_001")
        assert profile["name"] is not None
        assert profile["plan_name"] is not None
