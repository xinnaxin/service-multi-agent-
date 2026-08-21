"""测试 RAG 系统 - Loader、Splitter、Reranker"""
import os
import pytest
from app.rag.loader import DocumentLoader
from app.rag.splitter import TextSplitter
from app.rag.reranker import Reranker
from app.config import settings


class TestDocumentLoader:
    @pytest.mark.asyncio
    async def test_load_documents(self):
        """测试文档加载"""
        loader = DocumentLoader(knowledge_dir="./data/faq_knowledge")
        documents = await loader.load_documents()
        assert len(documents) > 0
        assert any("退换货" in doc.page_content for doc in documents)

    @pytest.mark.asyncio
    async def test_load_documents_with_source(self):
        """测试文档加载包含来源"""
        loader = DocumentLoader(knowledge_dir="./data/faq_knowledge")
        documents = await loader.load_documents()
        for doc in documents:
            assert "source" in doc.metadata


class TestTextSplitter:
    @pytest.mark.asyncio
    async def test_split_documents(self):
        """测试文档分割"""
        loader = DocumentLoader(knowledge_dir="./data/faq_knowledge")
        documents = await loader.load_documents()

        splitter = TextSplitter(chunk_size=200, chunk_overlap=20)
        chunks = await splitter.split_documents(documents)

        assert len(chunks) > 0
        for chunk in chunks:
            assert len(chunk.page_content) > 0

    @pytest.mark.asyncio
    async def test_split_custom_size(self):
        """测试自定义 chunk 大小"""
        splitter = TextSplitter(chunk_size=100, chunk_overlap=10)
        text = "这是一个测试文档。" * 50
        chunks = await splitter.split_text(text, {"source": "test"})
        assert len(chunks) > 1
        for chunk in chunks:
            assert len(chunk.page_content) <= 100 + 10  # 允许一些 tolernce

    @pytest.mark.asyncio
    async def test_split_metadata_preserved(self):
        """测试分割后 metadata 保留"""
        splitter = TextSplitter(chunk_size=200, chunk_overlap=20)
        text = "测试内容。" * 50
        metadata = {"source": "test_source", "category": "test"}
        chunks = await splitter.split_text(text, metadata)
        for chunk in chunks:
            assert chunk.metadata.get("source") == "test_source"
            assert chunk.metadata.get("category") == "test"


class TestReranker:
    @pytest.mark.asyncio
    async def test_rerank(self):
        """测试重排序"""
        from langchain_core.documents import Document

        reranker = Reranker()
        docs = [
            Document(page_content="退换货政策：7天内可无理由退货", metadata={"source": "policy"}),
            Document(page_content="配送政策：全国包邮，顺丰速运", metadata={"source": "shipping"}),
            Document(page_content="支付方式：支持微信、支付宝", metadata={"source": "payment"}),
            Document(page_content="售后服务：1年质保，免费维修", metadata={"source": "service"}),
        ]

        reranked = await reranker.rerank("退换货怎么办理？", docs, top_k=2)
        assert len(reranked) == 2
        assert "退换货" in reranked[0].page_content

    @pytest.mark.asyncio
    async def test_rerank_top_k_limit(self):
        """测试重排序 top_k 限制"""
        from langchain_core.documents import Document

        reranker = Reranker()
        docs = [Document(page_content=f"文档 {i}", metadata={}) for i in range(10)]

        reranked = await reranker.rerank("查询", docs, top_k=3)
        assert len(reranked) == 3

    @pytest.mark.asyncio
    async def test_rerank_fewer_docs(self):
        """测试文档数少于 top_k"""
        from langchain_core.documents import Document

        reranker = Reranker()
        docs = [Document(page_content="测试", metadata={})]

        reranked = await reranker.rerank("查询", docs, top_k=5)
        assert len(reranked) == 1

    @pytest.mark.asyncio
    async def test_rerank_with_scores(self):
        """测试带分数的重排序"""
        from langchain_core.documents import Document

        reranker = Reranker()
        docs = [
            Document(page_content="退换货政策：7天无理由", metadata={"source": "a"}),
            Document(page_content="配送信息：顺丰快递", metadata={"source": "b"}),
        ]

        results = await reranker.rerank_with_scores("退换货政策", docs, top_k=2)
        assert len(results) == 2
        assert all(isinstance(r[1], float) for r in results)
        # 包含"退换货"的文档分数应该更高
        assert results[0][1] >= results[1][1]