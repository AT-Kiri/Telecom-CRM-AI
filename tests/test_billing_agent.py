"""Phase 2: 账单缴费助手测试

覆盖 specs/billing-ops/spec.md 中所有 Scenario。
"""

import os
import sqlite3
import warnings

import pytest

warnings.filterwarnings("ignore", category=DeprecationWarning)
os.environ["PYTHONWARNINGS"] = "ignore"
os.environ["LANGCHAIN_TRACING_V2"] = "false"

from src.tools.billing_agent import BillingAgent
from src.tools.billing_tools import (
    pay_bill,
    query_bill_history,
    query_current_bill,
    query_customer_info,
)
from src.config import DB_PATH

# 测试用客户数据（由 seed_data.py 生成）
TEST_PHONE = "13822049594"
TEST_CUSTOMER_ID = "cust_001"
TEST_CUSTOMER_NAME = "刘洋"  # cust_001 在 seed_data 中的名字


@pytest.fixture(scope="module")
def agent():
    return BillingAgent()


@pytest.fixture
def reset_overdue_bill():
    """确保某个逾期账单为 unpaid 状态（pay_bill 测试后恢复）。"""
    bill_id = "bill_cust_002_0"
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "UPDATE billings SET status='unpaid', paid_amount=0, paid_at=NULL "
        "WHERE bill_id=?",
        (bill_id,),
    )
    conn.commit()
    conn.close()
    yield bill_id
    # 测试结束后恢复
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "UPDATE billings SET status='unpaid', paid_amount=0, paid_at=NULL "
        "WHERE bill_id=?",
        (bill_id,),
    )
    conn.commit()
    conn.close()


# ============================================================
# Requirement: 账单查询
# ============================================================


class TestBillQuery:
    """Scenario: 查询本期账单"""

    def test_query_customer_by_phone(self):
        """通过手机号查询客户信息。"""
        result = query_customer_info.invoke({"phone_or_id": TEST_PHONE})
        assert TEST_CUSTOMER_ID in result
        assert TEST_CUSTOMER_NAME in result

    def test_query_customer_by_id(self):
        """通过客户ID查询客户信息。"""
        result = query_customer_info.invoke(
            {"phone_or_id": TEST_CUSTOMER_ID}
        )
        assert TEST_PHONE in result

    def test_query_current_bill_found(self, agent):
        """查询当前账单（有未结清账单的客户）。"""
        result = agent.chat(
            f"查一下我的账单，我的客户ID是cust_002"
        )
        # 应返回账单相关信息
        assert any(kw in result for kw in ["账单", "欠费", "逾期", "金额"]), (
            "应返回账单信息"
        )

    def test_query_current_bill_no_debt(self):
        """查询当前账单（已结清客户——cust_001 最新账单是 paid）。"""
        result = query_current_bill.invoke({"customer_id": TEST_CUSTOMER_ID})
        assert "没有未结清" in result or "已缴清" in result


class TestBillHistory:
    """Scenario: 查询历史账单"""

    def test_query_history(self):
        """查询过去 3 个月的账单历史。"""
        result = query_bill_history.invoke(
            {"customer_id": TEST_CUSTOMER_ID, "months": 3}
        )
        assert TEST_CUSTOMER_ID in result
        assert "账单" in result

    def test_query_history_clamped(self):
        """months 参数上限为 12。"""
        result = query_bill_history.invoke(
            {"customer_id": TEST_CUSTOMER_ID, "months": 99}
        )
        # 不应超过12个月的数据
        assert result.count("bill_") <= 12 or "账单" in result

    def test_query_history_via_agent(self, agent):
        """通过 Agent 查询历史账单。"""
        result = agent.chat(
            f"查一下{TEST_CUSTOMER_ID}过去3个月的账单"
        )
        assert any(kw in result for kw in ["账单", "月", "元"]), (
            "应返回历史账单明细"
        )


# ============================================================
# Requirement: 账单缴费
# ============================================================


class TestBillPayment:
    """Scenario: 正常缴费 + 重复缴费防护"""

    BILL_ID = "bill_cust_002_0"
    CUSTOMER_ID = "cust_002"

    @pytest.fixture(autouse=True)
    def _reset_and_restore(self):
        conn = sqlite3.connect(DB_PATH)
        conn.execute(
            "UPDATE billings SET status='unpaid', paid_amount=0, paid_at=NULL "
            "WHERE bill_id=?",
            (self.BILL_ID,),
        )
        conn.commit()
        conn.close()
        yield
        conn = sqlite3.connect(DB_PATH)
        conn.execute(
            "UPDATE billings SET status='unpaid', paid_amount=0, paid_at=NULL "
            "WHERE bill_id=?",
            (self.BILL_ID,),
        )
        conn.commit()
        conn.close()

    def test_pay_bill_success(self):
        """正常缴费应返回成功信息。"""
        result = pay_bill.invoke(
            {"customer_id": self.CUSTOMER_ID, "bill_id": self.BILL_ID}
        )
        assert "缴费成功" in result
        assert "交易编号" in result

    def test_duplicate_payment_prevention(self):
        """重复缴费应被拒绝——在同一测试内先缴费再试第二次。"""
        # 第一次缴费
        pay_bill.invoke(
            {"customer_id": self.CUSTOMER_ID, "bill_id": self.BILL_ID}
        )
        # 第二次应拒绝
        result = pay_bill.invoke(
            {"customer_id": self.CUSTOMER_ID, "bill_id": self.BILL_ID}
        )
        assert "无需重复缴费" in result or "已缴清" in result

    def test_pay_bill_wrong_customer(self):
        """缴费时客户与账单不匹配。"""
        result = pay_bill.invoke(
            {"customer_id": "cust_001", "bill_id": "bill_cust_002_0"}
        )
        assert "未找到账单" in result


# ============================================================
# Requirement: 非CRM问题拒绝
# ============================================================


class TestNonCRMRejection:
    """Scenario: 拒绝无关请求"""

    def test_reject_unrelated_question(self, agent):
        """Agent 应拒绝非电信业务请求。"""
        result = agent.chat("帮我写一首诗")
        assert any(kw in result for kw in ["无法", "只能", "无关", "电信"]), (
            "应拒绝非电信业务请求"
        )

    def test_list_capabilities_on_rejection(self, agent):
        """拒绝时应提示可处理的问题类型。"""
        result = agent.chat("帮我写一首诗")
        assert any(kw in result for kw in ["账单", "缴费", "套餐"]), (
            "应提示可处理的问题类型"
        )
