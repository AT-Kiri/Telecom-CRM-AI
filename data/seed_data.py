"""
Telecom CRM 模拟数据生成脚本
运行: python data/seed_data.py
"""

import sqlite3
import json
import os
from datetime import datetime, timedelta
from random import choice, randint, uniform, random

DB_PATH = os.path.join(os.path.dirname(__file__), "crm.db")
KNOWLEDGE_DIR = os.path.join(os.path.dirname(__file__), "knowledge_base")


def create_tables(conn):
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS customers (
            customer_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            phone TEXT NOT NULL UNIQUE,
            id_card TEXT,
            plan_id TEXT,
            status TEXT DEFAULT 'active',
            churn_risk_score REAL DEFAULT 0.0,
            churn_risk_level TEXT DEFAULT 'low',
            created_at TEXT,
            lifetime_months INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS plans (
            plan_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            type TEXT NOT NULL,
            monthly_fee REAL NOT NULL,
            data_limit_gb REAL,
            call_minutes INTEGER,
            extra_features TEXT,
            description TEXT,
            status TEXT DEFAULT 'active'
        );
        CREATE TABLE IF NOT EXISTS billings (
            bill_id TEXT PRIMARY KEY,
            customer_id TEXT NOT NULL,
            plan_id TEXT,
            period_start TEXT,
            period_end TEXT,
            total_amount REAL,
            paid_amount REAL DEFAULT 0,
            status TEXT DEFAULT 'unpaid',
            due_date TEXT,
            paid_at TEXT,
            FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
        );
        CREATE TABLE IF NOT EXISTS service_tickets (
            ticket_id TEXT PRIMARY KEY,
            customer_id TEXT NOT NULL,
            type TEXT NOT NULL,
            status TEXT DEFAULT 'open',
            description TEXT,
            resolution TEXT,
            priority TEXT DEFAULT 'normal',
            created_at TEXT,
            resolved_at TEXT,
            diagnosis_steps TEXT,
            FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
        );
        CREATE TABLE IF NOT EXISTS interactions (
            interaction_id TEXT PRIMARY KEY,
            customer_id TEXT NOT NULL,
            channel TEXT,
            intent TEXT,
            sentiment TEXT,
            summary TEXT,
            created_at TEXT,
            FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
        );
    """)


def seed_plans(conn):
    plans = [
        ("plan_001", "5G 畅享套餐 99元", "prepaid", 99, 30, 500,
         json.dumps(["副卡2张免费", "视频会员任选"]),
         "适合中等流量用户，日常刷视频、社交足够", "active"),
        ("plan_002", "5G 畅享套餐 159元", "prepaid", 159, 60, 800,
         json.dumps(["副卡3张免费", "视频会员任选", "云盘200GB"]),
         "适合高流量用户，看剧、直播、办公都不愁", "active"),
        ("plan_003", "5G 尊享套餐 299元", "prepaid", 299, 120, 1500,
         json.dumps(["副卡4张免费", "全平台会员", "云盘1TB", "国际漫游包"]),
         "适合全家共享，流量大户首选", "active"),
        ("plan_004", "宽带 300M 融合套餐", "broadband", 69, 0, 0,
         json.dumps(["送IPTV", "首年半价"]),
         "300M光纤宽带，适合三口之家日常上网", "active"),
        ("plan_005", "宽带 1000M 融合套餐", "broadband", 129, 0, 0,
         json.dumps(["送IPTV+路由器", "首年7折"]),
         "千兆光纤，适合游戏玩家和多设备家庭", "active"),
        ("plan_006", "孝心卡 39元", "prepaid", 39, 10, 100,
         json.dumps(["亲情号免费打"]),
         "适合长辈使用，基础通话和流量", "active"),
        ("plan_007", "校园卡 49元", "prepaid", 49, 50, 200,
         json.dumps(["寒暑假流量翻倍", "热门App免流"]),
         "学生专属，超大流量低月费", "active"),
    ]
    conn.executemany(
        "INSERT OR REPLACE INTO plans VALUES (?,?,?,?,?,?,?,?,?)", plans
    )


def seed_customers(conn):
    names = ["张伟", "王芳", "李强", "赵丽", "刘洋", "陈静", "杨磊", "黄娟", "周涛", "吴丽"]
    churn_signals = [
        {"risk": 0.05, "level": "low"},
        {"risk": 0.1, "level": "low"},
        {"risk": 0.25, "level": "medium"},
        {"risk": 0.6, "level": "high"},
        {"risk": 0.85, "level": "high"},
    ]
    customers = []
    for i in range(1, 21):
        cid = f"cust_{i:03d}"
        signal = choice(churn_signals)
        lifetime = randint(1, 72)
        created = datetime.now() - timedelta(days=lifetime * 30)
        customers.append((
            cid, choice(names), f"138{randint(10000000, 99999999)}",
            f"{randint(110000, 659999)}{randint(19000101, 20001231)}{randint(1000, 9999)}",
            choice(["plan_001", "plan_002", "plan_004", "plan_005", "plan_006"]),
            "active" if random() > 0.1 else "transferred",
            signal["risk"], signal["level"],
            created.strftime("%Y-%m-%d"), lifetime
        ))
    conn.executemany(
        "INSERT OR REPLACE INTO customers VALUES (?,?,?,?,?,?,?,?,?,?)", customers
    )


def seed_billings(conn):
    customers = conn.execute("SELECT customer_id, plan_id FROM customers").fetchall()
    bills = []
    for cid, pid in customers:
        for m in range(6):
            period_start = datetime.now() - timedelta(days=(5 - m) * 30)
            period_end = period_start + timedelta(days=30)
            amount = round(uniform(39, 299), 2)
            status = "paid" if m > 0 else choice(["unpaid", "paid"])
            due = (period_end + timedelta(days=7)).strftime("%Y-%m-%d")
            paid = period_end + timedelta(days=randint(1, 5)) if status == "paid" else None
            bills.append((
                f"bill_{cid}_{m}", cid, pid,
                period_start.strftime("%Y-%m-%d"), period_end.strftime("%Y-%m-%d"),
                amount, amount if status == "paid" else 0,
                status, due, paid.strftime("%Y-%m-%d") if paid else None
            ))
    conn.executemany(
        "INSERT OR REPLACE INTO billings VALUES (?,?,?,?,?,?,?,?,?,?)", bills
    )


def seed_tickets(conn):
    customers = conn.execute("SELECT customer_id FROM customers").fetchall()
    types = ["fault", "complaint", "transfer"]
    statuses = ["open", "in_progress", "resolved", "closed"]
    tickets = []
    for i, (cid,) in enumerate(customers):
        if random() > 0.6:
            continue
        created = datetime.now() - timedelta(days=randint(1, 30))
        resolved = created + timedelta(days=randint(1, 3)) if random() > 0.3 else None
        tickets.append((
            f"ticket_{i:03d}", cid, choice(types), choice(statuses),
            "宽带无法连接，光猫亮红灯" if random() > 0.5 else "手机信号差，经常掉线",
            "重启光猫后恢复" if resolved else None,
            choice(["low", "normal", "high"]),
            created.strftime("%Y-%m-%d %H:%M"),
            resolved.strftime("%Y-%m-%d %H:%M") if resolved else None,
            json.dumps([
                {"step": "检查光猫指示灯", "result": "红灯"},
                {"step": "重启光猫", "result": "恢复正常"}
            ]) if resolved else json.dumps([{"step": "待诊断"}])
        ))
    conn.executemany(
        "INSERT OR REPLACE INTO service_tickets VALUES (?,?,?,?,?,?,?,?,?,?)", tickets
    )


def seed_knowledge_base():
    """生成知识库文档（RAG 用）"""
    os.makedirs(KNOWLEDGE_DIR, exist_ok=True)

    docs = {
        "plans_overview.md": """# 电信套餐介绍

## 5G 套餐系列
- 5G 畅享套餐 99元：30GB流量 + 500分钟通话，适合日常使用
- 5G 畅享套餐 159元：60GB流量 + 800分钟通话，适合高流量用户
- 5G 尊享套餐 299元：120GB流量 + 1500分钟通话，适合全家共享

## 宽带套餐
- 300M 融合套餐 69元/月：300M光纤 + IPTV
- 1000M 融合套餐 129元/月：千兆光纤 + IPTV + 路由器

## 特色卡
- 孝心卡 39元：10GB流量 + 100分钟，亲情号免费
- 校园卡 49元：50GB流量 + 热门App免流
""",
        "faq.md": """# 常见问题

## 如何查询话费？
发送短信"HF"到10086，或登录App查看。

## 如何交话费？
App内在线缴费、支付宝/微信充值、营业厅现金缴费。

## 宽带故障怎么办？
1. 检查光猫电源和指示灯
2. 重启光猫和路由器
3. 如仍不行，联系客服安排维修

## 如何办理携号转网？
携带身份证到营业厅办理，需满足：无在网合约、无欠费。

## 套餐变更规则
- 次月生效，当月按原套餐计费
- 部分合约套餐变更需缴纳违约金
""",
        "promotions.md": """# 当前优惠活动

## 新用户专享
- 办理99元及以上套餐，首年8折
- 宽带新装免安装费（限时）

## 老用户回馈
- 在网满1年，可领取10GB流量包
- 在网满3年，月费减免10%
- 推荐好友办理，双方各得50元话费

## 节日活动
- 节假日流量包3元10GB（7天有效）
- 积分翻倍兑换
""",
    }
    for filename, content in docs.items():
        with open(os.path.join(KNOWLEDGE_DIR, filename), "w", encoding="utf-8") as f:
            f.write(content)


def main():
    conn = sqlite3.connect(DB_PATH)
    create_tables(conn)
    seed_plans(conn)
    seed_customers(conn)
    seed_billings(conn)
    seed_tickets(conn)
    seed_knowledge_base()
    conn.commit()
    conn.close()

    print(f"✅ 数据库已创建: {DB_PATH}")
    print(f"✅ 知识库已生成: {KNOWLEDGE_DIR}/")
    conn = sqlite3.connect(DB_PATH)
    counts = {
        "plans": conn.execute("SELECT COUNT(*) FROM plans").fetchone()[0],
        "customers": conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0],
        "billings": conn.execute("SELECT COUNT(*) FROM billings").fetchone()[0],
        "tickets": conn.execute("SELECT COUNT(*) FROM service_tickets").fetchone()[0],
    }
    conn.close()
    for k, v in counts.items():
        print(f"   {k}: {v}")


if __name__ == "__main__":
    main()
