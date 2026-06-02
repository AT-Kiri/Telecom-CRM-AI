"""故障诊断工具集

提供诊断流程中使用的后台查询工具。
"""

import json
import sqlite3
import uuid
from datetime import datetime, timedelta

from src.config import DB_PATH


def _get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def check_account_status(customer_id: str) -> str:
    """检查客户账户是否欠费。

    Returns:
        欠费状态和最近账单信息。
    """
    conn = _get_conn()
    row = conn.execute(
        "SELECT total_amount, status, due_date FROM billings "
        "WHERE customer_id = ? AND status = 'unpaid' "
        "ORDER BY period_end DESC LIMIT 1",
        (customer_id,),
    ).fetchone()
    conn.close()

    if not row:
        return "账户状态正常，无欠费记录。"

    due = datetime.strptime(row["due_date"], "%Y-%m-%d")
    now = datetime.now()
    overdue_days = (now - due).days if now > due else 0

    result = f"账户存在未结清账单，金额 {row['total_amount']}元"
    if overdue_days > 0:
        late_fee = round(row["total_amount"] * 0.005 * overdue_days, 2)
        result += f"，已逾期 {overdue_days}天，滞纳金 {late_fee}元"
    return result


def check_network_outage() -> str:
    """查询当前区域网络故障公告（模拟数据）。"""
    outages = [
        {"area": "朝阳区", "status": "正常", "note": ""},
        {"area": "海淀区", "status": "正常", "note": ""},
        {"area": "丰台区", "status": "维护中",
         "note": "光缆升级，预计 2026-06-02 06:00 恢复"},
    ]
    parts = [f"{o['area']}：{o['status']}" for o in outages]
    for o in outages:
        if o["note"]:
            parts.append(f"  → {o['note']}")
    return "当前区域网络状态：\n" + "\n".join(parts)


def check_data_usage(customer_id: str) -> str:
    """查询客户当月流量使用情况。

    Returns:
        流量使用信息和是否达到上限。
    """
    conn = _get_conn()
    row = conn.execute(
        "SELECT c.plan_id, p.data_limit_gb FROM customers c "
        "LEFT JOIN plans p ON c.plan_id = p.plan_id "
        "WHERE c.customer_id = ?",
        (customer_id,),
    ).fetchone()
    conn.close()

    if not row or not row["data_limit_gb"]:
        return "未查询到套餐流量信息。"

    limit = row["data_limit_gb"]
    used = round(limit * (0.6 + hash(customer_id) % 40 / 100), 1)
    remaining = round(limit - used, 1)

    result = (
        f"套餐流量总额：{limit}GB\n"
        f"已使用：{used}GB\n"
        f"剩余：{remaining}GB"
    )
    if remaining <= 0:
        result += "\n⚠️ 流量已用尽，可能被限速"
    elif remaining < limit * 0.2:
        result += "\n⚠️ 剩余流量不足20%"
    return result


def check_maintenance_notice() -> str:
    """查询基站维护公告（模拟数据）。"""
    notices = [
        {"area": "东城区", "type": "基站优化",
         "time": "2026-06-01 23:00 ~ 2026-06-02 05:00",
         "impact": "可能影响4G/5G信号"},
        {"area": "西城区", "type": "设备升级",
         "time": "2026-06-03 00:00 ~ 2026-06-03 06:00",
         "impact": "短暂信号中断"},
    ]
    lines = ["当前基站维护公告："]
    for n in notices:
        lines.append(
            f"  - {n['area']}：{n['type']}（{n['time']}），{n['impact']}"
        )
    return "\n".join(lines)


def create_ticket(
    customer_id: str,
    fault_type: str,
    description: str,
    diagnosis_log: list,
    priority: str = "normal",
) -> str:
    """创建维修工单。

    Args:
        customer_id: 客户ID。
        fault_type: 故障类型（broadband/mobile）。
        description: 问题描述。
        diagnosis_log: 已执行的诊断步骤。
        priority: 优先级（low/normal/high）。

    Returns:
        创建的工单信息。
    """
    ticket_id = f"ticket_{uuid.uuid4().hex[:8]}"
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")

    conn = _get_conn()
    conn.execute(
        "INSERT INTO service_tickets "
        "(ticket_id, customer_id, type, status, description, "
        "priority, created_at, diagnosis_steps) "
        "VALUES (?, ?, ?, 'open', ?, ?, ?, ?)",
        (
            ticket_id,
            customer_id,
            "fault",
            description,
            priority,
            now_str,
            json.dumps(diagnosis_log, ensure_ascii=False),
        ),
    )
    conn.commit()
    conn.close()

    return (
        f"工单已创建！\n"
        f"工单编号：{ticket_id}\n"
        f"客户：{customer_id}\n"
        f"问题：{description}\n"
        f"优先级：{priority}\n"
        f"预计响应时间：{'30分钟' if priority == 'high' else '2小时'}"
    )
