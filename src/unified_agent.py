"""统一客服入口 — 自动路由到各 Phase 能力

改进：plan_query 路由也能查客户数据，解决"问套餐就丢失客户信息"的问题。
"""

import re
import warnings

from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI

from src.config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL
from src.rag_engine.qa_chain import QAChain
from src.tools.billing_agent import BillingAgent
from src.tools.billing_tools import query_customer_info
from src.agents.diagnosis_agent import DiagnosisAgent
from src.workflows.retention_agent import RetentionWorkflow
from src.multi_agent.churn_agents import ChurnAgent

warnings.filterwarnings("ignore", category=DeprecationWarning)

_PHONE_PATTERN = re.compile(r"1[3-9]\d{9}")
_CUST_ID_PATTERN = re.compile(r"cust_\w+", re.IGNORECASE)

ROUTE_NAMES = {
    "plan_query": "套餐咨询",
    "billing": "账单缴费",
    "fault": "故障诊断",
    "retention": "携号转网",
    "churn_risk": "流失预警",
    "other": "通用",
}

_ROUTER_PROMPT = ChatPromptTemplate.from_messages([
    (
        "system",
        "你是电信CRM的路由器。判断用户意图，只输出以下之一：\n"
        "ROUTE=plan_query    — 套餐推荐、对比、介绍（不涉及具体手机号/客户ID）\n"
        "ROUTE=billing       — 查话费、查账单、缴费、查客户信息或具体客户套餐\n"
        "ROUTE=fault         — 宽带断网、上不了网、信号差、故障报修\n"
        "ROUTE=retention     — 转网、携号转网、想换运营商\n"
        "ROUTE=churn_risk    — 分析客户流失风险（含\"分析客户\"关键词）\n"
        "ROUTE=other         — 其他\n\n"
        "只输出ROUTE=xxx，不要多余解释。",
    ),
    ("human", "{message}"),
])


class UnifiedAgent:
    """统一客服入口，自动路由。"""

    def __init__(self):
        self._llm = ChatOpenAI(
            model=DEEPSEEK_MODEL,
            openai_api_key=DEEPSEEK_API_KEY,
            openai_api_base=DEEPSEEK_BASE_URL,
            temperature=0,
        )
        self._rag = None
        self._billing = None
        self._diagnosis = None
        self._retention = None
        self._churn = None
        self._last_route = ""

    @property
    def last_route(self) -> str:
        return self._last_route

    @property
    def last_route_name(self) -> str:
        return ROUTE_NAMES.get(self._last_route, self._last_route)

    def _has_active_conversation(self) -> str:
        """返回正在进行多轮对话的 agent 路由名，没有则返回空字符串。"""
        if self._retention is not None and self._retention._phase != "idle":
            return "retention"
        if self._diagnosis is not None and self._diagnosis._state["step"] not in (
            "identify",
            "done",
        ):
            return "fault"
        return ""

    def _route(self, message: str) -> str:
        # 活跃的多轮对话中，简短消息直接保持当前路由，不经过 LLM
        active = self._has_active_conversation()
        if active and len(message) <= 4:
            return active

        r = self._llm.invoke(_ROUTER_PROMPT.format_prompt(message=message))
        text = r.content.strip()
        for line in text.split("\n"):
            line = line.strip()
            if line.startswith("ROUTE="):
                return line.split("=", 1)[1].strip()
        return "other"

    def _get_customer_context(self, message: str) -> str:
        """如果消息含手机号或客户ID，预查客户信息返回上下文。"""
        phone = _PHONE_PATTERN.search(message)
        cid = _CUST_ID_PATTERN.search(message)
        identifier = phone.group(0) if phone else (cid.group(0).lower() if cid else "")
        if not identifier:
            return ""
        result = query_customer_info.invoke({"phone_or_id": identifier})
        if "未找到" in result:
            return ""
        return result

    def chat(self, message: str) -> str:
        route = self._route(message)
        self._last_route = route

        # plan_query：如果消息带手机号/客户ID，预查客户信息注入 RAG
        if route == "plan_query":
            customer_ctx = self._get_customer_context(message)
            if customer_ctx:
                enriched = (
                    f"{message}\n\n"
                    f"（客户信息：{customer_ctx}）"
                )
            else:
                enriched = message
            if self._rag is None:
                self._rag = QAChain()
            return self._rag.answer(enriched)

        if route == "billing":
            if self._billing is None:
                self._billing = BillingAgent()
            return self._billing.chat(message)

        if route == "fault":
            if self._diagnosis is None:
                self._diagnosis = DiagnosisAgent()
            return self._diagnosis.chat(message)

        if route == "retention":
            if self._retention is None:
                self._retention = RetentionWorkflow()
            return self._retention.chat(message)

        if route == "churn_risk":
            if self._churn is None:
                self._churn = ChurnAgent()
            m = _CUST_ID_PATTERN.search(message)
            if m:
                return self._churn.analyze(m.group(0).lower())
            return "请提供客户ID，例如：分析客户 cust_003 的流失风险"

        return (
            "您好！我是电信CRM智能助手，可以帮您：\n"
            "- 查询套餐、推荐套餐\n"
            "- 查话费、查账单、缴费\n"
            "- 故障诊断（宽带/手机信号）\n"
            "- 携号转网办理\n"
            "- 客户流失风险分析\n\n"
            "请问有什么可以帮您？"
        )
