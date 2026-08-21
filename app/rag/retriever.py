"""RAG 检索器 - 从向量存储中检索相关文档"""
from typing import Optional
from langchain_core.documents import Document
from app.config import settings
from app.rag.vector_store import VectorStore


class Retriever:
    """检索器，从向量存储中检索相关文档"""

    def __init__(self, vector_store: VectorStore):
        self.vector_store = vector_store
        self.top_k = settings.top_k_retrieval

    async def retrieve(self, query: str, top_k: int | None = None) -> list[Document]:
        """检索与查询相关的文档"""
        k = top_k or self.top_k
        documents = await self.vector_store.similarity_search(query, k=k)
        return documents

    async def retrieve_with_scores(
        self, query: str, top_k: int | None = None
    ) -> list[tuple[Document, float]]:
        """带相关度分数的检索"""
        k = top_k or self.top_k
        results = await self.vector_store.similarity_search_with_score(query, k=k)
        return results