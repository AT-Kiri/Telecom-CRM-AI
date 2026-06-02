"""携号转网挽留工作流 — 对话封装

管理 LangGraph 状态机 + 多轮对话交互。
"""

import warnings
from typing import Optional

from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI

from src.config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL
from src.workflows.retention_graph import retention_graph

warnings.filterwarnings("ignore", category=DeprecationWarning)

_INTENT_PROMPT = ChatPromptTemplate.from_messages([
    (
        "system",
        "用户正在与电信客服对话。判断用户的意图并提取参数。\n\n"
        "输出格式：\n"
        "INTENT=意图\n"
        "customer_id=客户ID（如有）\n"
        "phone=手机号（如有）\n"
        "reason=转网原因（如有）\n\n"
        "意图定义：\n"
        "- churn: 用户表示要转网、携号转网、转到其他运营商\n"
        "- give_reason: 用户提供转网原因\n"
        "- accept: 用户接受挽留方案\n"
        "- reject: 用户拒绝挽留方案\n"
        "- other: 其他\n\n"
        "只输出以上格式。",
    ),
    ("human", "{message}"),
])


class RetentionWorkflow:
    """携号转网挽留工作流。"""

    def __init__(self, llm: Optional[ChatOpenAI] = None):
        self._llm = llm or ChatOpenAI(
            model=DEEPSEEK_MODEL,
            openai_api_key=DEEPSEEK_API_KEY,
            openai_api_base=DEEPSEEK_BASE_URL,
            temperature=0,
        )
        self._config = None
        self._phase = "idle"  # idle | collecting_reason | waiting_review | waiting_decision | done

    def _classify(self, message: str) -> dict:
        r = self._llm.invoke(_INTENT_PROMPT.format(message=message))
        result = {"intent": "other", "customer_id": None, "phone": None, "reason": None}
        for line in r.content.strip().split("\n"):
            line = line.strip()
            if line.startswith("INTENT="):
                result["intent"] = line.split("=", 1)[1].strip()
            elif "customer_id" in line and "=" in line:
                result["customer_id"] = line.split("=", 1)[1].strip().lower()
            elif "reason" in line and "=" in line:
                result["reason"] = line.split("=", 1)[1].strip()
        return result

    def _reason_category(self, reason: str) -> str:
        r = reason.lower()
        if any(kw in r for kw in ["贵", "钱", "费", "价格", "便宜"]):
            return "price"
        if any(kw in r for kw in ["信号", "打不通", "掉线", "覆盖"]):
            return "signal"
        if any(kw in r for kw in ["服务", "客服", "态度", "处理"]):
            return "service"
        return "other"

    def chat(self, message: str) -> str:
        # Phase 1: 检测转网意图
        if self._phase == "idle":
            intent = self._classify(message)
            if intent["intent"] == "churn":
                self._phase = "collecting_reason"
                return "很遗憾听到您想转网。请问是什么原因让您考虑离开呢？是资费、信号、还是服务问题？"
            return "我是电信挽留助手，如果您有携号转网的意向可以告诉我，我帮您看看有没有更合适的方案。"

        # Phase 2: 收集原因
        if self._phase == "collecting_reason":
            intent = self._classify(message)
            reason = intent.get("reason") or message
            category = self._reason_category(reason)

            # 提取客户ID
            cid = intent.get("customer_id") or "cust_001"
            import re
            m = re.search(r"cust_\w+", message)
            if m:
                cid = m.group(0).lower()

            # 启动工作流
            thread_id = f"retention_{cid}_{hash(message) % 10000}"
            self._config = {"configurable": {"thread_id": thread_id}}

            try:
                retention_graph.invoke({
                    "customer_id": cid,
                    "reason": reason,
                    "reason_category": category,
                    "customer_profile": {},
                    "retention_offer": {},
                    "offer_status": "pending",
                    "human_review_comment": "",
                    "final_decision": "",
                    "audit_log": [],
                }, config=self._config)

                # 读取生成的挽留方案
                snap = retention_graph.get_state(self._config)
                offer = snap.values.get("retention_offer", {})

                self._phase = "waiting_review"
                return (
                    f"感谢您的反馈。我已查询到您的客户信息并生成了专属挽留方案：\n\n"
                    f"📋 当前套餐：{offer.get('current_plan', '未知')} "
                    f"（月费 {offer.get('current_fee', 0)}元）\n"
                    f"💡 建议方案：{offer.get('recommended_plan', '待定')}\n"
                    f"💰 每月节省：{offer.get('monthly_savings', 0)}元\n"
                    f"🎁 赠送权益：{'、'.join(offer.get('benefits', []))}\n\n"
                    f"{offer.get('description', '')}\n\n"
                    f"这个方案您觉得怎么样？可以接受吗？"
                )
            except Exception as e:
                self._phase = "idle"
                return f"处理时出错：{e}，请稍后再试。"

        # Phase 3: 等待用户决策
        if self._phase == "waiting_review":
            intent = self._classify(message)
            if intent["intent"] == "accept":
                # 批准方案并继续流程
                retention_graph.update_state(self._config, {
                    "offer_status": "approved",
                    "human_review_comment": "客户接受方案",
                    "final_decision": "accept",
                })
                try:
                    retention_graph.invoke(None, config=self._config)
                except Exception:
                    pass

                self._phase = "done"
                return "太好了！挽留方案已生效。您的专属优惠将在下个账单周期开始享受。感谢您继续选择我们！"

            elif intent["intent"] == "reject":
                retention_graph.update_state(self._config, {
                    "offer_status": "rejected",
                    "human_review_comment": "客户拒绝方案",
                    "final_decision": "reject",
                })
                try:
                    retention_graph.invoke(None, config=self._config)
                except Exception:
                    pass

                self._phase = "done"
                return "很遗憾我们的方案没能让您满意。转网流程已记录，如有需要可随时联系我们。祝您一切顺利！"

            else:
                # 用户还没决定，重新展示方案
                snap = retention_graph.get_state(self._config)
                offer = snap.values.get("retention_offer", {})
                return (
                    "您可以再考虑一下这个方案：\n"
                    + f"  {offer.get('recommended_plan', '')} | "
                    + f"月省 {offer.get('monthly_savings', 0)}元\n"
                    + f"  {'、'.join(offer.get('benefits', []))}\n\n"
                    + "接受的话告诉我 可以，不接受就说 不用了。"
                )

        if self._phase == "done":
            self._phase = "idle"
            return self.chat(message)

        return "请描述您的问题。"

    def reset(self):
        self._phase = "idle"
        self._config = None
