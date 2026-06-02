"""RAG QA 管线：检索 + 生成 + 引用"""

import warnings
from typing import Optional

from langchain_chroma import Chroma
from langchain_core.language_models import BaseChatModel
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI

from src.config import (
    DEEPSEEK_API_KEY,
    DEEPSEEK_BASE_URL,
    DEEPSEEK_MODEL,
)
from src.rag_engine.knowledge_base import build_vector_store
from src.rag_engine.retriever import retrieve_documents, rerank_documents

warnings.filterwarnings("ignore", category=DeprecationWarning)

_QA_PROMPT = ChatPromptTemplate.from_messages([
    (
        "system",
        "你是一个电信客服助手，回答电信套餐、业务相关的问题。\n\n"
        "请基于以下参考信息回答问题。如果参考信息不足以回答，"
        "明确告知用户你不知道。\n\n"
        "回答要求：\n"
        "- 引用参考信息中提到的套餐名称和价格\n"
        "- 给出具体建议时说明原因\n"
        "- 如果用户的问题与电信业务完全无关（如编程、写作、"
        "美食等），请告知只能回答电信相关问题\n\n"
        "参考信息：\n{documents}",
    ),
    ("human", "{question}"),
])

class QAChain:
    """RAG QA 管线，封装检索 + 生成完整流程。"""

    def __init__(
        self,
        vector_store: Optional[Chroma] = None,
        llm: Optional[BaseChatModel] = None,
    ):
        self._vector_store = vector_store or build_vector_store()
        self._llm = llm or ChatOpenAI(
            model=DEEPSEEK_MODEL,
            openai_api_key=DEEPSEEK_API_KEY,
            openai_api_base=DEEPSEEK_BASE_URL,
            temperature=0,
        )

    def answer(self, question: str) -> str:
        """回答用户关于电信套餐的问题。

        流程：检索 → 重排序 → LLM 生成（LLM 自行判断相关性）。

        Args:
            question: 用户问题。

        Returns:
            回答文本。
        """
        raw_docs = retrieve_documents(question, self._vector_store)
        docs = rerank_documents(question, raw_docs, llm=self._llm)

        if not docs:
            return "我没有找到相关的套餐信息，请换个方式描述你的需求。"

        doc_text = "\n\n---\n\n".join(
            f"来源：{d.metadata.get('name', d.metadata.get('source', '未知'))}\n"
            f"{d.page_content}"
            for d in docs
        )

        result = self._llm.invoke(
            _QA_PROMPT.format(question=question, documents=doc_text)
        )
        return result.content.strip()
