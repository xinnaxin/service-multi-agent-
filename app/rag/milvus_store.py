"""Milvus 向量存储模块 - 替代 ChromaDB 的高性能向量检索"""
import logging
import uuid
from typing import Optional, List
from pymilvus import (
    connections,
    Collection,
    CollectionSchema,
    FieldSchema,
    DataType,
    utility,
)
from langchain_core.documents import Document
from app.config import settings
from app.rag.embedding import EmbeddingModel

logger = logging.getLogger(__name__)

# 向量维度映射（根据 embedding 模型）
EMBEDDING_DIMS = {
    "text-embedding-v1": 1536,
    "text-embedding-v2": 1536,
    "text-embedding-v3": 1024,
    "text-embedding-3-small": 1536,
    "text-embedding-3-large": 3072,
}


class MilvusVectorStore:
    """Milvus 向量存储封装"""

    def __init__(self):
        self._collection: Optional[Collection] = None
        self._embedding_model = EmbeddingModel()
        self._collection_name = settings.milvus_collection_name
        self._dim = EMBEDDING_DIMS.get(settings.embedding_model, 1536)
        self._connected = False

    async def initialize(self) -> None:
        """初始化 Milvus 连接和集合"""
        self._connect()
        self._create_collection_if_not_exists()
        self._collection = Collection(self._collection_name)
        self._collection.load()
        logger.info(f"Milvus 向量存储已初始化: collection={self._collection_name}, dim={self._dim}")

    def _connect(self) -> None:
        """连接 Milvus"""
        if self._connected:
            return
        connections.connect(
            alias="default",
            host=settings.milvus_host,
            port=settings.milvus_port,
            user=settings.milvus_user or None,
            password=settings.milvus_password or None,
            secure=settings.milvus_secure,
        )
        self._connected = True
        logger.info(f"Milvus 已连接: {settings.milvus_host}:{settings.milvus_port}")

    def _create_collection_if_not_exists(self) -> None:
        """创建集合（如果不存在）"""
        if utility.has_collection(self._collection_name):
            return

        fields = [
            FieldSchema(name="id", dtype=DataType.VARCHAR, is_primary=True, max_length=64),
            FieldSchema(name="content", dtype=DataType.VARCHAR, max_length=65535),
            FieldSchema(name="source", dtype=DataType.VARCHAR, max_length=256),
            FieldSchema(name="embedding", dtype=DataType.FLOAT_VECTOR, dim=self._dim),
        ]
        schema = CollectionSchema(fields, description="电商知识库向量集合")
        self._collection = Collection(self._collection_name, schema)

        # 创建 IVF_FLAT 索引（适合中小规模，高精度）
        index_params = {
            "metric_type": "IP",  # 内积相似度
            "index_type": "IVF_FLAT",
            "params": {"nlist": 128},
        }
        self._collection.create_index("embedding", index_params)
        logger.info(f"Milvus 集合已创建: {self._collection_name}")

    def _ensure_collection(self) -> Collection:
        if self._collection is None:
            raise RuntimeError("MilvusVectorStore 未初始化，请先调用 initialize()")
        return self._collection

    async def add_documents(self, documents: List[Document]) -> List[str]:
        """添加文档到向量存储"""
        collection = self._ensure_collection()
        texts = [doc.page_content for doc in documents]
        embeddings = await self._embedding_model.embed_documents(texts)
        ids = [str(uuid.uuid4()).replace("-", "")[:32] for _ in documents]

        entities = [
            ids,
            texts,
            [doc.metadata.get("source", "unknown") for doc in documents],
            embeddings,
        ]
        collection.insert(entities)
        collection.flush()
        logger.info(f"Milvus 已插入 {len(ids)} 条向量")
        return ids

    async def similarity_search(
        self, query: str, k: int | None = None
    ) -> List[Document]:
        """相似度搜索"""
        k = k or settings.top_k_retrieval
        collection = self._ensure_collection()
        query_embedding = await self._embedding_model.embed_query(query)

        search_params = {"metric_type": "IP", "params": {"nprobe": 16}}
        results = collection.search(
            data=[query_embedding],
            anns_field="embedding",
            param=search_params,
            limit=k,
            output_fields=["content", "source"],
        )

        documents = []
        for hits in results:
            for hit in hits:
                doc = Document(
                    page_content=hit.entity.get("content", ""),
                    metadata={"source": hit.entity.get("source", "unknown"), "score": hit.score},
                )
                documents.append(doc)
        return documents

    async def similarity_search_with_score(
        self, query: str, k: int | None = None
    ) -> List[tuple[Document, float]]:
        """带分数的相似度搜索"""
        k = k or settings.top_k_retrieval
        collection = self._ensure_collection()
        query_embedding = await self._embedding_model.embed_query(query)

        search_params = {"metric_type": "IP", "params": {"nprobe": 16}}
        results = collection.search(
            data=[query_embedding],
            anns_field="embedding",
            param=search_params,
            limit=k,
            output_fields=["content", "source"],
        )

        docs_with_scores = []
        for hits in results:
            for hit in hits:
                doc = Document(
                    page_content=hit.entity.get("content", ""),
                    metadata={"source": hit.entity.get("source", "unknown")},
                )
                docs_with_scores.append((doc, hit.score))
        return docs_with_scores

    def get_collection_stats(self) -> dict:
        """获取集合统计信息"""
        try:
            collection = self._ensure_collection()
            count = collection.num_entities
            return {"collection_name": self._collection_name, "document_count": count, "backend": "Milvus"}
        except Exception:
            return {"collection_name": self._collection_name, "document_count": 0, "backend": "Milvus"}

    def close(self) -> None:
        """关闭连接"""
        if self._connected:
            connections.disconnect("default")
            self._connected = False
            logger.info("Milvus 连接已关闭")