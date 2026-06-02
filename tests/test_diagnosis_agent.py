"""Phase 3: 故障诊断 Agent 测试

覆盖 specs/fault-diagnosis/spec.md 中所有 Scenario。
"""

import os
import warnings

import pytest

warnings.filterwarnings("ignore", category=DeprecationWarning)
os.environ["PYTHONWARNINGS"] = "ignore"
os.environ["LANGCHAIN_TRACING_V2"] = "false"

from src.agents.diagnosis_agent import DiagnosisAgent
from src.agents.diagnosis_tools import (
    check_account_status,
    check_data_usage,
    check_maintenance_notice,
    check_network_outage,
    create_ticket,
)


@pytest.fixture(scope="module")
def agent():
    return DiagnosisAgent()


# ============================================================
# Requirement: 宽带故障诊断
# ============================================================


class TestBroadbandDiagnosis:
    """Scenario: 宽带断网诊断"""

    def test_identify_broadband_fault(self, agent):
        """第一步：识别为宽带故障。"""
        agent.reset()
        reply = agent.chat("家里上不了网")
        assert "光猫" in reply or "指示灯" in reply, "应询问光猫指示灯状态"

    def test_modem_red_light(self, agent):
        """红灯 → 给出重启建议。"""
        reply = agent.chat("亮红灯")
        assert "重启" in reply or "电源" in reply, "红灯时应建议重启光猫"

    def test_restart_not_resolved_then_ticket(self, agent):
        """重启无效 → 创建维修工单。"""
        reply = agent.chat("重启了还是不行")
        assert "工单" in reply or "ticket_" in reply, "应创建维修工单"

    def test_modem_normal_light_flow(self, agent):
        """光猫正常 → 查欠费 → 显示区域故障/建单。"""
        agent.reset()
        agent.chat("宽带断了")
        reply = agent.chat("光猫正常")
        assert any(kw in reply for kw in ["账户", "网络", "区域", "维护"]), (
            "光猫正常时应检查账户和区域网络"
        )

    def test_restart_resolved(self, agent):
        """重启后恢复 → 确认解决。"""
        agent.reset()
        agent.chat("上不了网")
        agent.chat("亮红灯")
        reply = agent.chat("重启了，好了")
        assert "解决" in reply or "高兴" in reply, "应确认问题已解决"


# ============================================================
# Requirement: 手机信号故障诊断
# ============================================================


class TestMobileDiagnosis:
    """Scenario: 信号差排查"""

    def test_identify_mobile_fault(self, agent):
        """识别手机信号故障。"""
        agent.reset()
        reply = agent.chat("信号很差，经常掉线")
        assert any(kw in reply for kw in ["位置", "多久", "区域"]), (
            "应询问位置和持续时间"
        )

    def test_mobile_with_phone_then_advice(self, agent):
        """提供手机号后查流量和基站信息。"""
        agent.reset()
        agent.chat("信号不好")
        reply = agent.chat("我的手机号是13822049594")
        assert any(kw in reply for kw in ["流量", "基站", "飞行", "重启"]), (
            "应返回流量、基站信息和排障建议"
        )

    def test_mobile_ticket_creation(self, agent):
        """仍无法解决 → 创建工单。"""
        agent.reset()
        agent.chat("信号不好")
        agent.chat("我的手机号是13822049594")
        reply = agent.chat("还是不行，帮我创建工单")
        assert "工单" in reply or "ticket_" in reply, "应创建维修工单"


# ============================================================
# Requirement: 排障工具测试
# ============================================================


class TestDiagnosisTools:
    """工具函数单元测试。"""

    def test_check_account_no_overdue(self):
        """无欠费客户返回正常。"""
        result = check_account_status("cust_001")
        assert "欠费" not in result or "无欠费" in result, (
            "cust_001 应无欠费"
        )

    def test_check_account_overdue(self):
        """有欠费客户返回欠费信息。"""
        result = check_account_status("cust_002")
        assert "未结清" in result or "欠费" in result, (
            "cust_002 应有欠费"
        )

    def test_network_outage(self):
        """区域故障查询返回信息。"""
        result = check_network_outage()
        assert "朝阳区" in result or "丰台区" in result, (
            "应返回区域网络状态"
        )

    def test_data_usage(self):
        """流量使用查询返回信息。"""
        result = check_data_usage("cust_001")
        assert "GB" in result, "应返回流量使用信息"

    def test_maintenance_notice(self):
        """基站维护公告返回信息。"""
        result = check_maintenance_notice()
        assert "维护" in result or "基站" in result, (
            "应返回基站维护信息"
        )

    def test_create_ticket(self):
        """创建工单返回正确格式。"""
        result = create_ticket(
            customer_id="cust_001",
            fault_type="broadband",
            description="测试工单",
            diagnosis_log=[{"step": "check_modem", "result": "红灯"}],
        )
        assert "工单已创建" in result
        assert "ticket_" in result
        assert "cust_001" in result
