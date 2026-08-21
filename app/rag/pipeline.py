"""RAG Pipeline - 完整的 RAG 流水线

Pipeline:
Loader -> Splitter -> Embedding -> VectorStore(Milvus/ChromaDB) -> Retriever -> Reranker -> LLM
"""
import logging
from typing import Optional
from langchain_core.documents import Document
from app.config import settings
from app.rag.loader import DocumentLoader
from app.rag.splitter import TextSplitter
from app.rag.embedding import EmbeddingModel
from app.rag.retriever import Retriever
from app.rag.reranker import Reranker

logger = logging.getLogger(__name__)


class RAGPipeline:
    """RAG 完整流水线，支持 ChromaDB 和 Milvus 双后端"""

    def __init__(self):
        self.loader = DocumentLoader()
        self.splitter = TextSplitter()
        self.embedding_model = EmbeddingModel()
        self.vector_store = None
        self.retriever: Optional[Retriever] = None
        self.reranker = Reranker()
        self._initialized = False

    async def initialize(self) -> None:
        """初始化 RAG pipeline: 加载文档 -> 分割 -> 嵌入 -> 存入向量库"""
        if self._initialized:
            return

        logger.info("初始化 RAG Pipeline...")

        # 根据配置选择向量存储后端
        if settings.vector_store_type == "milvus":
            from app.rag.milvus_store import MilvusVectorStore
            self.vector_store = MilvusVectorStore()
            logger.info("使用 Milvus 向量存储")
        else:
            from app.rag.vector_store import VectorStore
            self.vector_store = VectorStore()
            logger.info("使用 ChromaDB 向量存储")

        # 初始化向量存储
        await self.vector_store.initialize()
        self.retriever = Retriever(self.vector_store)

        # 检查是否已有文档（避免重复加载）
        stats = self.vector_store.get_collection_stats()
        if stats.get("document_count", 0) > 0:
            logger.info(f"向量库已有 {stats['document_count']} 条文档，跳过加载")
            self._initialized = True
            return

        # 加载文档
        logger.info("加载知识文档...")
        documents = await self.loader.load_documents()
        logger.info(f"加载了 {len(documents)} 个文档")

        # 分割文档
        logger.info(f"分割文档 (chunk_size={self.splitter.chunk_size}, overlap={self.splitter.chunk_overlap})...")
        chunks = await self.splitter.split_documents(documents)
        logger.info(f"分割为 {len(chunks)} 个 chunk")

        # 存入向量库
        logger.info("存入向量库...")
        try:
            ids = await self.vector_store.add_documents(chunks)
            logger.info(f"已存入 {len(ids)} 条向量")
        except Exception as e:
            logger.warning(f"向量存储失败（Embedding API 不可用）: {e}")
            # 标记为已初始化但无向量数据，后续查询将降级

        self._initialized = True
        logger.info("RAG Pipeline 初始化完成")

    async def query(self, query: str, top_k: int | None = None) -> dict:
        """执行 RAG 查询

        Args:
            query: 查询文本
            top_k: 返回文档数量

        Returns:
            {"documents": [...], "answer": "..."}
        """
        if not self._initialized:
            await self.initialize()

        # 检索
        documents = await self.retriever.retrieve(query, top_k)

        # 重排序
        reranked_docs = await self.reranker.rerank(query, documents)

        # 格式化结果
        result = {
            "query": query,
            "documents": [
                {
                    "content": doc.page_content,
                    "metadata": doc.metadata,
                }
                for doc in reranked_docs
            ],
            "answer": None,
        }

        return result

    async def add_document(self, content: str, metadata: dict | None = None) -> list[str]:
        """动态添加文档到知识库"""
        if not self._initialized:
            await self.initialize()

        chunks = await self.splitter.split_text(content, metadata)
        ids = await self.vector_store.add_documents(chunks)
        return ids

    async def evaluate_recall(
        self, query: str, relevant_doc_ids: list[str], top_k: int | None = None
    ) -> dict:
        """评估召回率

        Args:
            query: 查询文本
            relevant_doc_ids: 相关文档ID列表
            top_k: 检索数量

        Returns:
            {"recall": float, "retrieved_count": int, "relevant_count": int}
        """
        documents = await self.retriever.retrieve(query, top_k)
        retrieved_ids = {doc.metadata.get("source", "") for doc in documents}
        relevant_set = set(relevant_doc_ids)
        relevant_retrieved = retrieved_ids & relevant_set

        return {
            "recall": len(relevant_retrieved) / len(relevant_set) if relevant_set else 0.0,
            "retrieved_count": len(documents),
            "relevant_count": len(relevant_set),
            "relevant_retrieved": len(relevant_retrieved),
        }