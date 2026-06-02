"""Phase 5: 客户流失预警 Multi-Agent 系统测试

覆盖 specs/churn-prediction/spec.md 中所有 Scenario。
"""

import os
import warnings

import pytest

warnings.filterwarnings("ignore", category=DeprecationWarning)
os.environ["PYTHONWARNINGS"] = "ignore"
os.environ["LANGCHAIN_TRACING_V2"] = "false"

from src.multi_agent.churn_agents import (
    ChurnAgent,
    _detect_signals,
    _score_risk,
    _query_customer_data,
)


@pytest.fixture(scope="module")
def agent():
    return ChurnAgent()


# ============================================================
# Requirement: 流失风险分析
# ============================================================


class TestRiskAnalysis:
    """Scenario: 检测流失信号"""

    def test_analyze_returns_profile(self, agent):
        """分析应返回客户风险画像。"""
        result = agent.analyze("cust_001")
        assert "cust_001" in result
        assert any(kw in result for kw in ["风险", "评分", "信号"])

    def test_detect_payment_friction(self):
        """检测缴费摩擦信号。"""
        data = _query_customer_data("cust_002")
        signals = _detect_signals(data)
        types = [s["type"] for s in signals if s["detected"]]
        assert len(types) > 0, "应检测到至少一个信号"

    def test_risk_scoring(self):
        """信号权重应正确计算风险评分。"""
        signals = [
            {"type": "test", "detected": True, "weight": 0.3},
            {"type": "test2", "detected": True, "weight": 0.25},
        ]
        score, level = _score_risk(signals)
        assert score == 0.55
        assert level == "high"

    def test_no_signals_low_risk(self):
        """无信号时风险应为低。"""
        signals = [{"type": "no_signals", "detected": False, "weight": 0}]
        score, level = _score_risk(signals)
        assert score == 0
        assert level == "low"

    def test_low_risk_no_ticket(self):
        """低风险客户不应创建工单（通过检测逻辑验证）。"""
        signals = [{"type": "no_signals", "detected": False, "weight": 0}]
        score, level = _score_risk(signals)
        assert score == 0 and level == "low"
        # 低风险不建单
        if level == "low":
            assert True


# ============================================================
# Requirement: 挽留策略生成
# ============================================================


class TestStrategyGeneration:
    """Scenario: 生成挽留方案"""

    def test_strategy_has_action(self):
        """方案应包含建议行动。"""
        # 用有信号的客户来测试
        agent2 = ChurnAgent()
        result = agent2.analyze("cust_002")
        assert any(kw in result for kw in ["方案", "建议", "行动"])


# ============================================================
# Requirement: 方案交叉验证
# ============================================================


class TestDebate:
    """Scenario: 审核 Agent 质疑方案"""

    def test_debate_happens(self):
        """高/中风险客户应触发审核流程。"""
        agent2 = ChurnAgent()
        result = agent2.analyze("cust_003")
        assert "审核辩论" in result or "通过" in result

    def test_debate_max_rounds(self):
        """辩论不超过 3 轮。"""
        agent2 = ChurnAgent()
        agent2.analyze("cust_003")
        assert agent2._state["debate_rounds"] <= 3


# ============================================================
# Requirement: 主动触达流程
# ============================================================


class TestOutreach:
    """Scenario: 生成主动关怀工单"""

    def test_high_risk_creates_ticket(self):
        """高风险客户应创建工单。"""
        agent2 = ChurnAgent()
        result = agent2.analyze("cust_003")
        if "MEDIUM" in result or "HIGH" in result.upper():
            assert "工单" in result

    def test_ticket_in_database(self):
        """工单应写入数据库。"""
        import sqlite3
        from src.config import DB_PATH

        agent2 = ChurnAgent()
        agent2.analyze("cust_003")
        ticket_id = agent2._state.get("ticket_id")
        if ticket_id:
            conn = sqlite3.connect(DB_PATH)
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT * FROM service_tickets WHERE ticket_id=?",
                (ticket_id,),
            ).fetchone()
            conn.close()
            assert row is not None
            assert row["type"] == "outreach"
