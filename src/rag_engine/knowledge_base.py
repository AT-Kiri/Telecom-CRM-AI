"""套餐知识库构建模块

从 SQLite 结构化数据 + 知识库文档构建 ChromaDB 向量存储。
"""

import json
import os
import sqlite3
import warnings

from langchain_community.embeddings import DashScopeEmbeddings
from langchain_core.documents import Document
from langchain_chroma import Chroma

from src.config import (
    DASHSCOPE_API_KEY,
    DASHSCOPE_EMBEDDING_MODEL,
    DB_PATH,
    VECTOR_STORE_PATH,
)

warnings.filterwarnings("ignore", category=DeprecationWarning)

KNOWLEDGE_DIR = os.path.join(
    os.path.dirname(__file__), "..", "..", "data", "knowledge_base"
)


def _get_embedding() -> DashScopeEmbeddings:
    return DashScopeEmbeddings(
        model=DASHSCOPE_EMBEDDING_MODEL,
        dashscope_api_key=DASHSCOPE_API_KEY,
    )


def _price_tag(monthly_fee: float) -> str:
    """根据月费返回价格标签，增强语义匹配。"""
    if monthly_fee <= 49:
        return "低价实惠套餐，月费低至百元以内，性价比高"
    elif monthly_fee <= 99:
        return "中等价位套餐，价格适中，日常使用够用"
    elif monthly_fee <= 169:
        return "中高档套餐，流量充足，适合重度用户"
    else:
        return "尊享旗舰套餐，超大流量，全家共享"


def _load_plans_from_db() -> list[Document]:
    """从 SQLite 加载套餐数据并转为 Document。"""
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute(
        "SELECT plan_id, name, type, monthly_fee, data_limit_gb, "
        "call_minutes, extra_features, description, status FROM plans"
    ).fetchall()
    conn.close()

    docs: list[Document] = []
    for row in rows:
        meta = {
            "id": row[0],
            "name": row[1],
            "type": row[2],
            "monthly_fee": row[3],
            "status": row[8],
        }
        extra = json.loads(row[6]) if row[6] else []
        price_tag = _price_tag(row[3])
        content = (
            f"套餐名称：{row[1]}\n"
            f"月费：{row[3]}元 —— {price_tag}\n"
            f"流量额度：{row[4] if row[4] else 0}GB\n"
            f"通话分钟：{row[5] if row[5] else 0}分钟\n"
            f"额外功能：{'、'.join(extra)}\n"
            f"适用人群：{row[7] if row[7] else ''}"
        )
        docs.append(Document(page_content=content, metadata=meta))
    return docs


def _load_knowledge_docs() -> list[Document]:
    """从 knowledge_base 目录加载文档。"""
    if not os.path.isdir(KNOWLEDGE_DIR):
        return []

    docs: list[Document] = []
    for fname in os.listdir(KNOWLEDGE_DIR):
        if not fname.endswith(".md"):
            continue
        fpath = os.path.join(KNOWLEDGE_DIR, fname)
        with open(fpath, "r", encoding="utf-8") as f:
            content = f.read()
        docs.append(
            Document(page_content=content, metadata={"source": fname})
        )
    return docs


def build_vector_store(
    force_rebuild: bool = False,
) -> Chroma:
    """构建/加载 ChromaDB 向量存储。

    Args:
        force_rebuild: 是否强制重建（忽略已有缓存）。

    Returns:
        构建好的 Chroma 向量存储实例。
    """
    embedding = _get_embedding()

    if not force_rebuild and os.path.isdir(VECTOR_STORE_PATH):
        return Chroma(
            collection_name="telecom_plans",
            embedding_function=embedding,
            persist_directory=VECTOR_STORE_PATH,
        )

    # 强制重建时先清理旧集合
    if os.path.isdir(VECTOR_STORE_PATH):
        try:
            old = Chroma(
                collection_name="telecom_plans",
                embedding_function=embedding,
                persist_directory=VECTOR_STORE_PATH,
            )
            old.delete_collection()
        except Exception:
            pass

    plan_docs = _load_plans_from_db()
    knowledge_docs = _load_knowledge_docs()
    all_docs = plan_docs + knowledge_docs

    if not all_docs:
        raise RuntimeError("没有找到任何套餐数据或知识库文档")

    vector_store = Chroma.from_documents(
        documents=all_docs,
        embedding=embedding,
        collection_name="telecom_plans",
        persist_directory=VECTOR_STORE_PATH,
    )
    return vector_store
