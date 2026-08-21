"""RAG 向量存储 - 使用 ChromaDB 作为向量数据库"""
import asyncio
import os
import uuid
from typing import Optional
import chromadb
from chromadb.config import Settings as ChromaSettings
from langchain_chroma import Chroma
from langchain_core.documents import Document
from app.config import settings
from app.rag.embedding import EmbeddingModel


class VectorStore:
    """向量存储封装，基于 ChromaDB"""

    def __init__(self):
        self._store: Optional[Chroma] = None
        self._embedding_model = EmbeddingModel()
        self._collection_name = "ecommerce_faq"

    async def initialize(self) -> None:
        """初始化向量存储"""
        persist_dir = os.path.abspath(settings.chroma_persist_dir)
        os.makedirs(persist_dir, exist_ok=True)

        self._store = Chroma(
            collection_name=self._collection_name,
            embedding_function=self._embedding_model.get_model(),
            persist_directory=persist_dir,
            client_settings=ChromaSettings(
                anonymized_telemetry=False,
                is_persistent=True,
            ),
        )

    @property
    def store(self) -> Chroma:
        if self._store is None:
            raise RuntimeError("VectorStore 未初始化，请先调用 initialize()")
        return self._store

    async def add_documents(self, documents: list[Document]) -> list[str]:
        """添加文档到向量存储，返回文档ID列表（线程池执行，避免阻塞事件循环）"""
        ids = [str(uuid.uuid4()) for _ in documents]
        await asyncio.to_thread(self.store.add_documents, documents=documents, ids=ids)
        return ids

    async def similarity_search(
        self, query: str, k: int | None = None
    ) -> list[Document]:
        """相似度搜索"""
        k = k or settings.top_k_retrieval
        return await asyncio.to_thread(self.store.similarity_search, query, k=k)

    async def similarity_search_with_score(
        self, query: str, k: int | None = None
    ) -> list[tuple[Document, float]]:
        """带分数的相似度搜索"""
        k = k or settings.top_k_retrieval
        return await asyncio.to_thread(self.store.similarity_search_with_score, query, k=k)

    def get_collection_stats(self) -> dict:
        """获取集合统计信息"""
        try:
            count = self.store._collection.count()
            return {"collection_name": self._collection_name, "document_count": count}
        except Exception:
            return {"collection_name": self._collection_name, "document_count": 0}