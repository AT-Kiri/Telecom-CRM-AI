"""账单缴费 Agent

架构：意图识别 → 工具执行 → 结果生成，三步分离。
不依赖模型自动 tool calling（DeepSeek 不可靠），由代码控制工具调用。
"""

import re
import warnings
from typing import Optional

from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI

from src.config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL
from src.tools.billing_tools import (
    pay_bill,
    query_bill_history,
    query_current_bill,
    query_customer_info,
)

warnings.filterwarnings("ignore", category=DeprecationWarning)

_PHONE_PATTERN = re.compile(r"1[3-9]\d{9}")
_CUST_ID_PATTERN = re.compile(r"cust_\w+", re.IGNORECASE)

_INTENT_PROMPT = ChatPromptTemplate.from_messages([
    (
        "system",
        "你是电信CRM的意图识别系统。分析用户消息，输出意图和参数。\n\n"
        "输出格式：\n"
        "INTENT=意图名称\n"
        "phone=手机号（如有）\n"
        "customer_id=客户ID（如有，如cust_001）\n"
        "months=月数（历史账单用，整数，默认3）\n\n"
        "意图定义：\n"
        "- query_customer: 查询客户信息（\"查信息/查资料/查套餐\"等）\n"
        "- query_bill: 查当前话费/账单/欠费\n"
        "- query_history: 查历史账单（含\"过去N个月\"等）\n"
        "- pay_bill: 缴费/交话费/付款\n"
        "- other: 问候、无关问题或以上都不匹配\n\n"
        "示例：\n"
        "用户：我的手机号是13822049594，帮我查一下信息\n"
        "输出：INTENT=query_customer\nphone=13822049594\n\n"
        "用户：查一下cust_001过去3个月的账单\n"
        "输出：INTENT=query_history\ncustomer_id=cust_001\nmonths=3\n\n"
        "只输出以上格式，不要多余解释。",
    ),
    ("human", "{message}"),
])

_FORMAT_PROMPT = ChatPromptTemplate.from_messages([
    (
        "system",
        "你是一个电信CRM客服助手。根据查询到的真实数据，"
        "用中文友好地回答用户的问题。\n"
        "如果用户的问题与电信完全无关，告知只能回答电信相关问题。",
    ),
    ("human", "用户问题：{message}\n\n查询结果：{tool_result}"),
])


def _parse_intent(text: str) -> dict:
    """解析 LLM 输出的意图文本为字典。"""
    result = {"intent": "other", "customer_id": None, "phone": None, "months": 3}
    for line in text.strip().split("\n"):
        line = line.strip()
        if line.startswith("INTENT="):
            result["intent"] = line.split("=", 1)[1].strip()
        elif "phone" in line or "手机号" in line:
            val = line.split("=", 1)[1].strip() if "=" in line else ""
            if re.match(r"1[3-9]\d{9}", val):
                result["phone"] = val
        elif "customer_id" in line or "客户ID" in line or "客户" in line:
            if "=" in line:
                result["customer_id"] = line.split("=", 1)[1].strip().lower()
        elif "month" in line.lower() or "月数" in line:
            if "=" in line:
                val = line.split("=", 1)[1].strip()
                nums = re.findall(r"\d+", val)
                if nums:
                    result["months"] = min(int(nums[0]), 12)
    return result


def _extract_phone(text: str) -> Optional[str]:
    m = _PHONE_PATTERN.search(text)
    return m.group(0) if m else None


def _extract_customer_id(text: str) -> Optional[str]:
    m = _CUST_ID_PATTERN.search(text)
    return m.group(0).lower() if m else None


class BillingAgent:
    """账单缴费助手。

    三步处理：意图分类(LLM) → 工具执行(代码) → 结果生成(LLM)。
    """

    def __init__(self, llm: Optional[ChatOpenAI] = None):
        self._llm = llm or ChatOpenAI(
            model=DEEPSEEK_MODEL,
            openai_api_key=DEEPSEEK_API_KEY,
            openai_api_base=DEEPSEEK_BASE_URL,
            temperature=0,
        )

    def _classify(self, message: str) -> dict:
        """Step 1: 用 LLM 识别意图和参数。"""
        result = self._llm.invoke(_INTENT_PROMPT.format(message=message))
        parsed = _parse_intent(result.content)

        # 用正则补充可能遗漏的参数
        if not parsed.get("phone"):
            parsed["phone"] = _extract_phone(message)
        if not parsed.get("customer_id"):
            parsed["customer_id"] = _extract_customer_id(message)

        return parsed

    def _execute(self, intent: dict) -> str:
        """Step 2: 根据意图执行工具。"""
        intent_type = intent["intent"]
        cid = intent.get("customer_id")
        phone = intent.get("phone")

        if intent_type == "query_customer":
            identifier = phone or cid or ""
            return query_customer_info.invoke({"phone_or_id": identifier})

        if intent_type == "query_bill":
            if not cid:
                return "请提供客户ID或手机号以便查询账单。"
            return query_current_bill.invoke({"customer_id": cid})

        if intent_type == "query_history":
            if not cid:
                return "请提供客户ID或手机号以便查询历史账单。"
            months = intent.get("months", 3)
            return query_bill_history.invoke(
                {"customer_id": cid, "months": months}
            )

        if intent_type == "pay_bill":
            cid = cid or ""
            bill_id = intent.get("bill_id", f"bill_{cid}_0")
            return pay_bill.invoke({"customer_id": cid, "bill_id": bill_id})

        return ""

    def chat(self, message: str) -> str:
        """处理用户消息。

        Args:
            message: 用户输入。

        Returns:
            回复文本。
        """
        # Step 1: 意图分类
        intent = self._classify(message)

        # Step 2: 无关问题直接回复
        if intent["intent"] == "other":
            result = self._llm.invoke(
                _FORMAT_PROMPT.format(
                    message=message,
                    tool_result="（该问题与电信业务无关）",
                )
            )
            return result.content.strip()

        # Step 2: 执行工具
        tool_result = self._execute(intent)

        # Step 3: 生成回答
        result = self._llm.invoke(
            _FORMAT_PROMPT.format(
                message=message,
                tool_result=tool_result,
            )
        )
        return result.content.strip()
