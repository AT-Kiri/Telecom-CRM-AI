"""Phase 1: 套餐查询 RAG 系统测试

覆盖 specs/package-query/spec.md 中所有 Scenario。
"""

import os
import warnings

import pytest

# 抑制 deprecation warning 和 LangSmith 日志
warnings.filterwarnings("ignore", category=DeprecationWarning)
os.environ["PYTHONWARNINGS"] = "ignore"
os.environ["LANGCHAIN_TRACING_V2"] = "false"

from src.rag_engine.knowledge_base import build_vector_store
from src.rag_engine.qa_chain import QAChain


@pytest.fixture(scope="module")
def vector_store():
    """全局共享的向量存储（测试模块只构建一次）。"""
    return build_vector_store(force_rebuild=True)


@pytest.fixture(scope="module")
def qa_chain(vector_store):
    """全局共享的 QA 管线实例。"""
    return QAChain(vector_store=vector_store)


# ============================================================
# Requirement: 套餐知识库构建
# ============================================================


class TestKnowledgeBase:
    """Scenario: 构建套餐知识库"""

    def test_vector_store_contains_all_plans(self, vector_store):
        """GIVEN 系统中存在 5 个以上电信套餐数据
        WHEN 执行知识库构建脚本
        THEN 向量库中包含所有套餐的 embedding
        """
        count = vector_store._collection.count()
        assert count >= 5, f"向量库应有 5+ 文档，实际只有 {count}"

    def test_plan_document_has_required_fields(self, vector_store):
        """AND 每个套餐文档包含：名称、月费、流量、通话分钟、副卡、优惠活动等字段"""
        results = vector_store.similarity_search("套餐", k=7)
        plan_docs = [
            d for d in results
            if d.metadata.get("id", "").startswith("plan_")
        ]
        assert len(plan_docs) >= 1, "至少应检索到套餐文档"

        doc = plan_docs[0]
        content = doc.page_content

        # 验证关键字段存在
        assert "套餐名称" in content
        assert "月费" in content
        assert "流量" in content or "数据" in content
        assert "通话" in content or "分钟" in content

    def test_vector_store_persisted(self, vector_store):
        """向量存储已持久化到磁盘。"""
        chroma_path = os.path.join(
            os.path.dirname(__file__), "..", "data", "chroma_db"
        )
        assert os.path.isdir(chroma_path), "ChromaDB 持久化目录应存在"


# ============================================================
# Requirement: 套餐查询问答
# ============================================================


class TestPlanQuery:
    """Scenario: 按需求推荐套餐"""

    def test_recommend_high_data_plans(self, qa_chain):
        """GIVEN 一个已构建的套餐知识库
        WHEN 用户询问"流量多的套餐有什么"
        THEN 系统返回 TOP-3 高流量套餐的名称、月费和流量额度
        AND 回答中包含数据来源引用
        """
        answer = qa_chain.answer("流量多的套餐有什么？推荐几个")
        # 验证返回了具体套餐信息
        assert any(kw in answer for kw in ["套餐", "流量", "GB"]), (
            "回答应包含套餐、流量等关键信息"
        )
        # 验证包含至少一个套餐名称
        assert any(name in answer for name in [
            "5G 畅享套餐", "5G 尊享套餐", "畅享套餐", "尊享套餐"
        ]), "回答应提及具体套餐名称"
        # 验证提到月费
        assert "元" in answer or "月费" in answer, "回答应包含价格信息"

    def test_plan_comparison(self, qa_chain):
        """Scenario: 套餐对比
        GIVEN 已构建的套餐知识库
        WHEN 用户询问"套餐A和套餐B哪个更适合我"
        THEN 系统对比两个套餐的关键差异（价格、流量、通话）
        AND 给出基于用户描述需求的选择建议
        """
        answer = qa_chain.answer(
            "5G畅享套餐99元和159元哪个更适合我？我平时刷视频多"
        )
        # 验证对比了关键差异
        assert any(kw in answer for kw in ["99", "159", "30GB", "60GB"]), (
            "回答应对比两个套餐的关键差异"
        )
        # 验证给出了建议
        assert any(kw in answer for kw in ["建议", "推荐", "适合"]), (
            "回答应给出选择建议"
        )

    def test_fuzzy_query(self, qa_chain):
        """Scenario: 模糊查询
        GIVEN 已构建的套餐知识库
        WHEN 用户询问"有没有便宜的套餐"
        THEN 系统理解"便宜"为低月费或高性价比
        AND 返回 3 个最低月费套餐并说明各自特点
        """
        answer = qa_chain.answer("有没有便宜的套餐")
        # 理解"便宜"为低月费
        assert "39" in answer or "49" in answer or "69" in answer, (
            "回答应涉及最便宜的套餐（39元、49元、69元等）"
        )
        # 说明了特点
        assert any(kw in answer for kw in ["适合", "包含", "流量", "通话"]), (
            "回答应说明各套餐特点"
        )


# ============================================================
# Requirement: 查询无结果处理
# ============================================================


class TestNoMatch:
    """Scenario: 知识库无匹配"""

    def test_non_telecom_question_rejected(self, qa_chain):
        """GIVEN 已构建的套餐知识库
        WHEN 用户询问套餐知识库范围外的问题（如"股票推荐"）
        THEN 系统回复"我无法回答这个问题，请咨询电信套餐相关问题"
        AND 给出可查询的问题示例引导
        """
        answer = qa_chain.answer("今天股市怎么样？推荐几只股票")
        # 拒绝回答非电信相关问题
        assert "无法" in answer or "只能" in answer, (
            "应拒绝回答非电信相关问题"
        )
        # 提供引导（提及可回答电信问题）
        assert "电信" in answer, "回应中应提示可回答电信业务"
