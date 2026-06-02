"""账单缴费工具集

提供账单查询、客户信息查询、缴费等功能的 LangChain Tool。
"""

import sqlite3
import uuid
from datetime import datetime, timedelta
from typing import Optional

from langchain_core.tools import tool

from src.config import DB_PATH


def _get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


@tool
def query_customer_info(phone_or_id: str) -> str:
    """根据手机号或客户ID查询客户基本信息。

    Args:
        phone_or_id: 手机号码（如 13812345678）或客户ID（如 cust_001）。
    """
    conn = _get_conn()
    row = conn.execute(
        "SELECT c.*, p.name as plan_name "
        "FROM customers c "
        "LEFT JOIN plans p ON c.plan_id = p.plan_id "
        "WHERE c.phone = ? OR c.customer_id = ?",
        (phone_or_id, phone_or_id),
    ).fetchone()
    conn.close()

    if not row:
        return f"未找到客户：{phone_or_id}，请检查手机号或客户ID是否正确。"

    return (
        f"客户ID：{row['customer_id']}\n"
        f"姓名：{row['name']}\n"
        f"手机号：{row['phone']}\n"
        f"当前套餐：{row['plan_name'] or '未知'}\n"
        f"状态：{'正常' if row['status'] == 'active' else '已转网'}\n"
        f"在网时长：{row['lifetime_months']}个月"
    )


@tool
def query_current_bill(customer_id: str) -> str:
    """查询客户的当前未结清账单。

    只返回最近一期未缴清或已逾期的账单。
    如果有逾期会提示逾期天数和滞纳金。

    Args:
        customer_id: 客户ID（如 cust_001）。
    """
    conn = _get_conn()
    row = conn.execute(
        "SELECT bill_id, plan_id, period_start, period_end, "
        "total_amount, paid_amount, status, due_date "
        "FROM billings "
        "WHERE customer_id = ? AND status = 'unpaid' "
        "ORDER BY period_end DESC LIMIT 1",
        (customer_id,),
    ).fetchone()
    conn.close()

    if not row:
        return f"客户 {customer_id} 当前没有未结清的账单。"

    due = datetime.strptime(row["due_date"], "%Y-%m-%d")
    now = datetime.now()
    overdue_days = (now - due).days if now > due else 0

    result = (
        f"账单编号：{row['bill_id']}\n"
        f"账期：{row['period_start']} 至 {row['period_end']}\n"
        f"应缴金额：{row['total_amount']}元\n"
        f"缴费截止日：{row['due_date']}\n"
        f"状态：{'已逾期' if overdue_days > 0 else '待缴费'}"
    )
    if overdue_days > 0:
        late_fee = round(row["total_amount"] * 0.005 * overdue_days, 2)
        result += (
            f"\n逾期天数：{overdue_days}天"
            f"\n滞纳金（每日0.5%）：{late_fee}元"
        )
    return result


@tool
def query_bill_history(customer_id: str, months: int = 3) -> str:
    """查询客户过去 N 个月的历史账单。

    Args:
        customer_id: 客户ID（如 cust_001）。
        months: 查询月数，默认3个月，最大12个月。
    """
    months = max(1, min(months, 12))

    conn = _get_conn()
    rows = conn.execute(
        "SELECT bill_id, period_start, period_end, total_amount, "
        "paid_amount, status, due_date, paid_at "
        "FROM billings "
        "WHERE customer_id = ? "
        "ORDER BY period_start DESC LIMIT ?",
        (customer_id, months),
    ).fetchall()
    conn.close()

    if not rows:
        return f"客户 {customer_id} 没有找到历史账单。"

    lines = [f"客户 {customer_id} 近 {months} 个月账单："]
    for r in rows:
        status_text = "已缴清" if r["status"] == "paid" else "未缴费"
        paid_info = f"，缴费日期：{r['paid_at']}" if r["paid_at"] else ""
        lines.append(
            f"  - {r['bill_id']} | "
            f"{r['period_start'][:7]} | "
            f"{r['total_amount']}元 | "
            f"{status_text}{paid_info}"
        )
    return "\n".join(lines)


@tool
def pay_bill(customer_id: str, bill_id: str) -> str:
    """为客户的指定账单缴费。

    缴费前会检查账单是否已缴清，防止重复缴费。

    Args:
        customer_id: 客户ID（如 cust_001）。
        bill_id: 账单编号（如 bill_cust_001_0）。
    """
    conn = _get_conn()
    row = conn.execute(
        "SELECT total_amount, paid_amount, status, due_date "
        "FROM billings WHERE bill_id = ? AND customer_id = ?",
        (bill_id, customer_id),
    ).fetchone()

    if not row:
        conn.close()
        return f"未找到账单 {bill_id}，请检查账单编号是否正确。"

    if row["status"] == "paid":
        conn.close()
        return (
            f"该账单（{bill_id}）已于之前缴清，金额 {row['total_amount']}元，"
            f"无需重复缴费。"
        )

    transaction_id = f"TXN{uuid.uuid4().hex[:12].upper()}"
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")

    conn.execute(
        "UPDATE billings SET status = 'paid', paid_amount = total_amount, "
        "paid_at = ? WHERE bill_id = ?",
        (now_str, bill_id),
    )
    conn.commit()
    conn.close()

    return (
        f"缴费成功！\n"
        f"账单编号：{bill_id}\n"
        f"缴费金额：{row['total_amount']}元\n"
        f"交易编号：{transaction_id}\n"
        f"缴费时间：{now_str}"
    )
