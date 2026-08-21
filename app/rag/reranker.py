"""RAG 重排序器 - 对检索结果进行重排序，提高相关性"""
from typing import Optional
from langchain_core.documents import Document
from app.config import settings


class Reranker:
    """重排序器，使用 LLM 对检索结果进行重排序"""

    def __init__(self):
        self.top_k = settings.rerank_top_k

    async def rerank(
        self,
        query: str,
        documents: list[Document],
        top_k: int | None = None,
    ) -> list[Document]:
        """对检索到的文档进行重排序

        使用基于相关性的简单重排序策略：
        1. 计算 query 与每个文档的 BM25 风格的词频重叠
        2. 按分数降序排列
        """
        k = top_k or self.top_k
        if len(documents) <= k:
            return documents

        # 简单的词频重叠重排序
        query_terms = set(query.lower().split())
        scored_docs: list[tuple[Document, float]] = []

        for doc in documents:
            content_lower = doc.page_content.lower()
            # 计算词频重叠分数
            score = sum(1 for term in query_terms if term in content_lower)
            # 对较长的文档进行轻微惩罚
            score = score / (len(content_lower) ** 0.05)
            scored_docs.append((doc, score))

        # 按分数降序排序
        scored_docs.sort(key=lambda x: x[1], reverse=True)
        return [doc for doc, _ in scored_docs[:k]]

    async def rerank_with_scores(
        self,
        query: str,
        documents: list[Document],
        top_k: int | None = None,
    ) -> list[tuple[Document, float]]:
        """带分数的重排序"""
        k = top_k or self.top_k
        query_terms = set(query.lower().split())
        scored_docs: list[tuple[Document, float]] = []

        for doc in documents:
            content_lower = doc.page_content.lower()
            score = sum(1 for term in query_terms if term in content_lower)
            score = score / (len(content_lower) ** 0.05)
            scored_docs.append((doc, score))

        scored_docs.sort(key=lambda x: x[1], reverse=True)
        return scored_docs[:k]