"""故障诊断 Agent

状态机驱动：每轮根据当前状态决定下一步，LLM 只做当前状态所需的判断。
支持宽带故障和手机信号故障两大场景。
"""

import json
import re
import uuid
import warnings
from datetime import datetime
from typing import Optional

from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI

from src.config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL
from src.agents.diagnosis_tools import (
    check_account_status,
    check_data_usage,
    check_maintenance_notice,
    check_network_outage,
    create_ticket as tool_create_ticket,
)
from src.tools.billing_tools import query_customer_info

warnings.filterwarnings("ignore", category=DeprecationWarning)


def _has_overdue(account_text: str) -> bool:
    """判断账户查询结果中是否包含欠费。

    "无欠费记录" 包含 "欠费" 字符串但不表示欠费，需要排除。
    """
    return ("欠费" in account_text and "无欠费" not in account_text
            and "无欠费记录" not in account_text) or "未结清" in account_text

_PHONE_PATTERN = re.compile(r"1[3-9]\d{9}")
_CUST_ID_PATTERN = re.compile(r"cust_\w+", re.IGNORECASE)

# 各状态专用的分类 prompt —— 缩小 LLM 判断范围
_PROMPTS = {
    "identify": ChatPromptTemplate.from_messages([
        ("system",
         "判断用户遇到的问题类型。只输出以下之一：\n"
         "TYPE=broadband  — 宽带/网络问题（上不了网、网断、连不上）\n"
         "TYPE=mobile     — 手机信号问题（信号差、打不通、掉线）\n"
         "TYPE=other      — 其他\n"
         "phone=手机号（如有）"),
        ("human", "{message}"),
    ]),
    "broadband_restart_result": ChatPromptTemplate.from_messages([
        ("system",
         "用户反馈重启光猫后的结果。只输出：\n"
         "RESULT=resolved        — 问题解决了\n"
         "RESULT=not_resolved    — 还是不行\n"
         "RESULT=other           — 其他"),
        ("human", "{message}"),
    ]),
    "normal_modem_next": ChatPromptTemplate.from_messages([
        ("system",
         "判断用户对查询结果的回应。只输出：\n"
         "ACTION=pay_first    — 用户先缴费\n"
         "ACTION=create_ticket — 创建工单维修\n"
         "ACTION=ask_phone    — 需要手机号查更多\n"
         "其他情况输出：ACTION=continue"),
        ("human", "{message}"),
    ]),
}


class DiagnosisAgent:
    """故障诊断 Agent，状态机驱动。"""

    def __init__(self, llm: Optional[ChatOpenAI] = None):
        self._llm = llm or ChatOpenAI(
            model=DEEPSEEK_MODEL,
            openai_api_key=DEEPSEEK_API_KEY,
            openai_api_base=DEEPSEEK_BASE_URL,
            temperature=0,
        )
        self.reset()

    def reset(self):
        self._state = {
            "step": "identify",
            "fault_type": None,
            "customer_id": None,
            "phone": None,
            "modem_status": None,
            "diagnosis_log": [],
        }

    def _log(self, step: str, result: str):
        self._state["diagnosis_log"].append(
            {"step": step, "result": result, "time": datetime.now().isoformat()}
        )

    def _extract_id(self, message: str):
        phone = _PHONE_PATTERN.search(message)
        if phone:
            self._state["phone"] = phone.group(0)
        cid = _CUST_ID_PATTERN.search(message)
        if cid:
            self._state["customer_id"] = cid.group(0).lower()

    def _resolve_identity(self):
        """用手机号查客户ID。"""
        if self._state["phone"] and not self._state["customer_id"]:
            result = query_customer_info.invoke(
                {"phone_or_id": self._state["phone"]}
            )
            if "客户ID" in result:
                for line in result.split("\n"):
                    if "客户ID" in line:
                        self._state["customer_id"] = line.split("：")[-1].strip()

    def chat(self, message: str) -> str:
        step = self._state["step"]
        self._extract_id(message)
        self._resolve_identity()

        # ============ identify ============
        if step == "identify":
            r = self._llm.invoke(_PROMPTS["identify"].format(message=message))
            text = r.content.strip()
            if "TYPE=broadband" in text:
                self._state["fault_type"] = "broadband"
                self._state["step"] = "broadband_ask_modem"
                return "请检查一下光猫（光纤猫）的指示灯，是什么状态？红灯、闪红灯还是正常？"
            elif "TYPE=mobile" in text:
                self._state["fault_type"] = "mobile"
                self._state["step"] = "mobile_ask_details"
                return "请问您当前在什么位置？信号问题持续多久了？是特定区域还是全程都这样？"
            else:
                return "我是电信故障诊断助手，可以帮您排查宽带无法上网或手机信号不好的问题。请描述您遇到的故障。"

        # ============ broadband flow ============
        if step == "broadband_ask_modem":
            self._log("ask_modem", message)
            if "红" in message:
                self._state["modem_status"] = "红灯"
                self._state["step"] = "broadband_restart"
                return (
                    "光猫亮红灯说明光纤信号有问题。请尝试以下步骤：\n"
                    "1. 拔掉光猫电源，等待30秒\n"
                    "2. 重新插上电源，等待2分钟\n"
                    "3. 观察指示灯是否变绿\n\n"
                    "重启后问题解决了吗？"
                )
            elif "正常" in message or "绿" in message:
                self._state["modem_status"] = "正常"
                self._state["step"] = "broadband_check_account"
                # 直接查欠费和区域故障
                cid = self._state.get("customer_id") or "cust_001"
                account = check_account_status(cid)
                self._log("check_account", account)
                outage = check_network_outage()
                self._log("check_outage", outage)
                if _has_overdue(account):
                    return f"光猫正常。但您的{account}\n\n请及时缴费，缴费后网络会自动恢复。"
                return (
                    f"光猫正常，账户也无欠费。区域网络状态：\n{outage}\n\n"
                    "如区域有维护请等待恢复，否则我帮您创建维修工单。需要创建工单吗？"
                )
            else:
                return (
                    "请观察光猫指示灯：正常是绿色常亮，"
                    "红灯表示光纤问题，不亮表示可能没通电。"
                )

        if step == "broadband_restart":
            r = self._llm.invoke(
                _PROMPTS["broadband_restart_result"].format(message=message)
            )
            text = r.content.strip()
            if "RESULT=resolved" in text:
                self._log("resolved", "用户确认问题已解决")
                self._state["step"] = "done"
                return "很高兴听到问题解决了！如果后续还有问题，随时联系我。"
            else:
                self._log("restart_failed", "重启未能解决问题")
                self._state["step"] = "broadband_check_account"
                cid = self._state.get("customer_id") or "cust_001"
                account = check_account_status(cid)
                self._log("check_account", account)
                if _has_overdue(account):
                    return (
                        f"重启后仍未解决。查询到{account}\n\n"
                        "请及时缴费，缴费后网络会自动恢复。"
                    )
                outage = check_network_outage()
                self._log("check_outage", outage)
                # 没有欠费，直接创建工单
                ticket = tool_create_ticket(
                    customer_id=cid,
                    fault_type="broadband",
                    description="宽带无法连接，重启光猫无效，账户正常",
                    diagnosis_log=self._state["diagnosis_log"],
                    priority="high",
                )
                self._log("create_ticket", ticket)
                self._state["step"] = "done"
                return f"已为您创建维修工单：\n{ticket}"

        if step == "broadband_check_account":
            cid = self._state.get("customer_id") or "cust_001"
            account = check_account_status(cid)
            self._log("check_account", account)
            if _has_overdue(account):
                return f"查询到{account}\n\n请及时缴费，缴费后网络会自动恢复。"
            outage = check_network_outage()
            self._log("check_outage", outage)
            ticket = tool_create_ticket(
                customer_id=cid,
                fault_type="broadband",
                description="宽带无法连接，诊断后无法恢复",
                diagnosis_log=self._state["diagnosis_log"],
            )
            self._log("create_ticket", ticket)
            self._state["step"] = "done"
            return f"已为您创建维修工单：\n{ticket}"

        # ============ mobile flow ============
        if step == "mobile_ask_details":
            self._log("ask_details", message)
            self._state["step"] = "mobile_check_data"
            cid = self._state.get("customer_id")
            if not cid:
                return (
                    "请提供您的手机号码，我来帮您查询流量使用情况和基站信息。"
                )
            usage = check_data_usage(cid)
            self._log("check_data_usage", usage)
            maint = check_maintenance_notice()
            self._log("check_maintenance", maint)
            return (
                f"您当前的流量使用情况：\n{usage}\n\n"
                f"基站维护信息：\n{maint}\n\n"
                f"建议您尝试：\n"
                f"1. 开关飞行模式重新搜索信号\n"
                f"2. 移动到不同位置测试\n"
                f"3. 重启手机\n\n"
                f"如果问题仍然存在，我帮您创建维修工单，需要创建吗？"
            )

        if step == "mobile_check_data":
            # 用户回应后，创建工单或者继续排查
            if any(kw in message for kw in ["好", "行", "创建", "要", "是"]):
                cid = self._state.get("customer_id") or "cust_001"
                ticket = tool_create_ticket(
                    customer_id=cid,
                    fault_type="mobile",
                    description="手机信号故障，经诊断无法恢复",
                    diagnosis_log=self._state["diagnosis_log"],
                )
                self._log("create_ticket", ticket)
                self._state["step"] = "done"
                return f"已为您创建信号故障工单：\n{ticket}"
            else:
                return "请试试我上面的建议步骤，如果还是不行告诉我，我帮您创建工单。"

        # ============ done ============
        if step == "done":
            self.reset()
            return self.chat(message)

        return "请问您遇到了什么问题？宽带无法上网还是手机信号不好？"
