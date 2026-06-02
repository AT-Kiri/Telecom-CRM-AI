"""检索模块：查询改写 + 向量检索 + LLM 重排序"""

import warnings
from typing import Optional

from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_core.language_models import BaseChatModel
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI

from src.config import (
    DEEPSEEK_API_KEY,
    DEEPSEEK_BASE_URL,
    DEEPSEEK_MODEL,
    RETRIEVER_TOP_K,
    RERANKER_TOP_K,
)

warnings.filterwarnings("ignore", category=DeprecationWarning)

_REWRITE_PROMPT = ChatPromptTemplate.from_messages([
    (
        "system",
        "你是一个电信客服查询助手。将用户的口语化问题改写成"
        "适合向量检索的关键词查询，用空格分隔关键词。"
        "要求：\n"
        "- 保留核心意图（如便宜、流量多、适合看视频等）\n"
        "- 补充同义关键词帮助检索（如'便宜'补充'低价、月费低'）\n"
        "- 只输出改写后的查询，不要多余解释",
    ),
    ("human", "{question}"),
])

_RERANK_PROMPT = ChatPromptTemplate.from_messages([
    (
        "system",
        "你是一个电信套餐专家。给定用户问题和多个候选套餐，"
        "请从中选出最相关的 TOP-{top_k} 个套餐并排序。"
        "直接输出套餐名称列表，每行一个，不要多余解释。",
    ),
    ("human", "用户问题：{question}\n\n候选套餐：\n{documents}"),
])


def _get_llm() -> ChatOpenAI:
    return ChatOpenAI(
        model=DEEPSEEK_MODEL,
        openai_api_key=DEEPSEEK_API_KEY,
        openai_api_base=DEEPSEEK_BASE_URL,
        temperature=0,
    )


def rewrite_query(question: str, llm: Optional[BaseChatModel] = None) -> str:
    """将口语化问题改写为检索友好的查询。

    Args:
        question: 用户原始问题。
        llm: 语言模型实例，不传则创建默认。

    Returns:
        改写后的查询字符串。
    """
    if llm is None:
        llm = _get_llm()
    result = llm.invoke(_REWRITE_PROMPT.format(question=question))
    return result.content.strip()


def retrieve_documents(
    question: str,
    vector_store: Chroma,
    top_k: int = RETRIEVER_TOP_K,
) -> list[Document]:
    """从向量存储检索相关文档。

    Args:
        question: 用户问题（自动进行查询改写）。
        vector_store: ChromaDB 向量存储。
        top_k: 检索数量。

    Returns:
        检索到的文档列表。
    """
    llm = _get_llm()
    rewritten = rewrite_query(question, llm)
    results = vector_store.similarity_search(rewritten, k=top_k)
    return results


def rerank_documents(
    question: str,
    documents: list[Document],
    top_k: int = RERANKER_TOP_K,
    llm: Optional[BaseChatModel] = None,
) -> list[Document]:
    """用 LLM 对检索结果进行重排序。

    Args:
        question: 用户原始问题。
        documents: 候选文档列表。
        top_k: 重排序后保留的数量。
        llm: 语言模型实例。

    Returns:
        重排序后的文档列表。
    """
    if not documents:
        return []

    if llm is None:
        llm = _get_llm()

    doc_text = "\n---\n".join(
        f"名称：{d.metadata.get('name', d.metadata.get('source', '未知'))}\n"
        f"内容：{d.page_content[:200]}"
        for d in documents
    )

    result = llm.invoke(
        _RERANK_PROMPT.format(
            question=question,
            documents=doc_text,
            top_k=min(top_k, len(documents)),
        )
    )

    selected_names = set(
        line.strip()
        for line in result.content.strip().split("\n")
        if line.strip()
    )

    reranked = [
        d for d in documents
        if d.metadata.get("name") in selected_names
    ]

    return reranked[:top_k] if reranked else documents[:top_k]
