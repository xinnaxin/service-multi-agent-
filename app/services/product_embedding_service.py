"""Milvus 商品嵌入服务 - 拍照搜同款、猜你喜欢语义推荐

Milvus Collection: product_embeddings
  - id (VARCHAR, primary)   : product_id
  - content (VARCHAR)        : 商品描述拼接文本（名称+分类+描述+颜色+尺码）
  - embedding (FLOAT_VECTOR) : 商品描述的 Embedding 向量
  - category (VARCHAR)       : 商品分类（用于过滤）
  - price (FLOAT)            : 商品价格（用于排序加权）

使用场景:
  - 拍照搜同款: 用户上传图片/描述文字 → Embedding → Milvus 相似度搜索 → 返回相似商品
  - 猜你喜欢: 基于用户浏览/购买历史 → 聚合 Embedding → Milvus 相似度推荐
"""
import asyncio
import logging
from typing import Optional, List
from pymilvus import (
    connections,
    Collection,
    CollectionSchema,
    FieldSchema,
    DataType,
    utility,
)
from app.config import settings
from app.rag.embedding import EmbeddingModel

logger = logging.getLogger(__name__)

PRODUCT_COLLECTION_NAME = "product_embeddings"

# 向量维度映射
EMBEDDING_DIMS = {
    "text-embedding-v1": 1536,
    "text-embedding-v2": 1536,
    "text-embedding-v3": 1024,
    "text-embedding-3-small": 1536,
    "text-embedding-3-large": 3072,
}


class ProductEmbeddingService:
    """商品嵌入服务 - 基于 Milvus 的语义搜索与推荐"""

    _instance: Optional["ProductEmbeddingService"] = None
    _collection: Optional[Collection] = None
    _connected: bool = False
    _initialized: bool = False

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._embedding = EmbeddingModel()
        self._dim = EMBEDDING_DIMS.get(settings.embedding_model, 1536)
        self._initialized = True

    async def initialize(self) -> None:
        """初始化 Milvus 连接和商品嵌入集合"""
        self._connect()
        self._create_collection_if_not_exists()
        self._collection = Collection(PRODUCT_COLLECTION_NAME)
        self._collection.load()
        logger.info(f"商品嵌入服务已初始化: collection={PRODUCT_COLLECTION_NAME}, dim={self._dim}")

    def _connect(self) -> None:
        if self._connected:
            return
        connections.connect(
            alias="product_embedding",
            host=settings.milvus_host,
            port=settings.milvus_port,
            user=settings.milvus_user or None,
            password=settings.milvus_password or None,
            secure=settings.milvus_secure,
        )
        self._connected = True
        logger.info(f"商品嵌入 Milvus 已连接: {settings.milvus_host}:{settings.milvus_port}")

    def _create_collection_if_not_exists(self) -> None:
        if utility.has_collection(PRODUCT_COLLECTION_NAME, using="product_embedding"):
            return

        fields = [
            FieldSchema(name="id", dtype=DataType.VARCHAR, is_primary=True, max_length=64),
            FieldSchema(name="content", dtype=DataType.VARCHAR, max_length=65535),
            FieldSchema(name="category", dtype=DataType.VARCHAR, max_length=64),
            FieldSchema(name="price", dtype=DataType.FLOAT),
            FieldSchema(name="embedding", dtype=DataType.FLOAT_VECTOR, dim=self._dim),
        ]
        schema = CollectionSchema(fields, description="商品描述嵌入向量集合")
        self._collection = Collection(PRODUCT_COLLECTION_NAME, schema, using="product_embedding")

        index_params = {
            "metric_type": "IP",
            "index_type": "IVF_FLAT",
            "params": {"nlist": 128},
        }
        self._collection.create_index("embedding", index_params)
        logger.info(f"商品嵌入集合已创建: {PRODUCT_COLLECTION_NAME}")

    def _ensure_collection(self) -> Collection:
        if self._collection is None:
            raise RuntimeError("ProductEmbeddingService 未初始化")
        return self._collection

    def _build_product_text(self, product: dict) -> str:
        """构建商品描述文本用于 Embedding"""
        parts = [
            product.get("product_name", ""),
            f"分类: {product.get('category', '')}",
            f"描述: {product.get('description', '')}",
            f"颜色: {product.get('color', '')}",
            f"尺码: {product.get('size', '')}",
            f"价格: ¥{product.get('price', 0)}",
        ]
        return " | ".join(filter(None, parts))

    # ==================== 商品索引 ====================

    async def index_products(self, products: list[dict]) -> int:
        """将商品批量索引到 Milvus 向量库

        Args:
            products: 商品信息列表，每个 dict 需包含 product_id, product_name, category, description, price 等

        Returns:
            索引成功的商品数量
        """
        collection = self._ensure_collection()

        # 构建文本和 ID
        ids = []
        texts = []
        categories = []
        prices = []
        for p in products:
            product_id = p.get("product_id", "")
            if not product_id:
                continue
            ids.append(product_id)
            texts.append(self._build_product_text(p))
            categories.append(p.get("category", ""))
            prices.append(float(p.get("price", 0)))

        if not ids:
            return 0

        # 生成 Embedding
        embeddings = await self._embedding.embed_documents(texts)

        # 插入 Milvus
        entities = [ids, texts, categories, prices, embeddings]
        collection.insert(entities)
        collection.flush()
        logger.info(f"已索引 {len(ids)} 个商品到 Milvus")
        return len(ids)

    async def upsert_product(self, product: dict) -> None:
        """更新/插入单个商品向量"""
        collection = self._ensure_collection()

        product_id = product.get("product_id", "")
        text = self._build_product_text(product)
        embedding = await self._embedding.embed_query(text)

        # 先删除旧数据
        collection.delete(f'id == "{product_id}"')
        # 插入新数据
        entities = [
            [product_id],
            [text],
            [product.get("category", "")],
            [float(product.get("price", 0))],
            [embedding],
        ]
        collection.insert(entities)
        collection.flush()

    async def delete_product(self, product_id: str) -> None:
        """从 Milvus 删除商品向量"""
        collection = self._ensure_collection()
        collection.delete(f'id == "{product_id}"')

    # ==================== 拍照搜同款 ====================

    async def search_similar(
        self,
        query_text: str,
        top_k: int = 10,
        category_filter: str | None = None,
        min_price: float | None = None,
        max_price: float | None = None,
    ) -> list[dict]:
        """拍照搜同款 - 基于文本描述的语义相似搜索

        Args:
            query_text: 查询文本（商品描述、图片识别结果等）
            top_k: 返回数量
            category_filter: 可选，限定分类
            min_price: 可选，最低价格
            max_price: 可选，最高价格

        Returns:
            相似商品列表 [{product_id, score, category, price}, ...]
        """
        collection = self._ensure_collection()

        # 生成查询向量
        query_embedding = await self._embedding.embed_query(query_text)

        # 构建过滤表达式
        filters = []
        if category_filter:
            filters.append(f'category == "{category_filter}"')
        if min_price is not None:
            filters.append(f"price >= {min_price}")
        if max_price is not None:
            filters.append(f"price <= {max_price}")
        expr = " and ".join(filters) if filters else None

        search_params = {"metric_type": "IP", "params": {"nprobe": 16}}
        results = collection.search(
            data=[query_embedding],
            anns_field="embedding",
            param=search_params,
            limit=top_k * 2,  # 多检索一些，后续过滤
            expr=expr,
            output_fields=["id", "category", "price", "content"],
        )

        similar_products = []
        for hits in results:
            for hit in hits:
                similar_products.append({
                    "product_id": hit.entity.get("id", ""),
                    "score": round(hit.score, 4),
                    "category": hit.entity.get("category", ""),
                    "price": hit.entity.get("price", 0.0),
                })

        return similar_products[:top_k]

    # ==================== 猜你喜欢 ====================

    async def recommend_you_may_like(
        self,
        viewed_product_ids: list[str],
        purchased_product_ids: list[str] | None = None,
        top_k: int = 10,
    ) -> list[dict]:
        """猜你喜欢 - 基于用户浏览/购买历史的语义推荐

        策略:
        1. 聚合用户浏览商品的 Embedding 向量（取平均）
        2. 对购买过的商品加权
        3. 在 Milvus 中搜索相似商品
        4. 排除已浏览/已购买的商品

        Args:
            viewed_product_ids: 用户浏览过的商品 ID 列表
            purchased_product_ids: 用户购买过的商品 ID 列表（加权更高）
            top_k: 返回推荐数量

        Returns:
            推荐商品列表 [{product_id, score, category, price}, ...]
        """
        collection = self._ensure_collection()
        purchased = purchased_product_ids or []

        # 获取浏览商品的向量
        seen_ids = set(viewed_product_ids + purchased)
        all_vectors = await self._get_product_embeddings(viewed_product_ids + purchased)

        if not all_vectors:
            return []

        # 加权聚合: 已购买商品权重 2x
        weighted_vectors = []
        for pid, vec in all_vectors:
            weight = 2.0 if pid in purchased else 1.0
            weighted_vectors.append((pid, vec, weight))

        # 计算加权平均向量
        dim = self._dim
        avg_vector = [0.0] * dim
        total_weight = 0.0
        for _, vec, w in weighted_vectors:
            for i in range(dim):
                avg_vector[i] += vec[i] * w
            total_weight += w

        if total_weight > 0:
            avg_vector = [v / total_weight for v in avg_vector]

        # 搜索相似商品
        search_params = {"metric_type": "IP", "params": {"nprobe": 16}}
        results = collection.search(
            data=[avg_vector],
            anns_field="embedding",
            param=search_params,
            limit=top_k + len(seen_ids),
            output_fields=["id", "category", "price"],
        )

        # 排除已浏览/已购买
        recommendations = []
        for hits in results:
            for hit in hits:
                pid = hit.entity.get("id", "")
                if pid not in seen_ids:
                    recommendations.append({
                        "product_id": pid,
                        "score": round(hit.score, 4),
                        "category": hit.entity.get("category", ""),
                        "price": hit.entity.get("price", 0.0),
                    })

        return recommendations[:top_k]

    async def _get_product_embeddings(self, product_ids: list[str]) -> list[tuple[str, list[float]]]:
        """从 Milvus 获取指定商品的 Embedding 向量"""
        collection = self._ensure_collection()
        if not product_ids:
            return []

        # 构建查询表达式
        id_list = ", ".join(f'"{pid}"' for pid in product_ids)
        expr = f"id in [{id_list}]"

        try:
            results = collection.query(
                expr=expr,
                output_fields=["id", "embedding"],
                limit=len(product_ids),
            )
            return [(r["id"], r["embedding"]) for r in results]
        except Exception as e:
            logger.warning(f"获取商品向量失败: {e}")
            return []

    # ==================== 统计 ====================

    def get_stats(self) -> dict:
        """获取集合统计信息"""
        try:
            collection = self._ensure_collection()
            count = collection.num_entities
            return {"collection_name": PRODUCT_COLLECTION_NAME, "product_count": count, "backend": "Milvus"}
        except Exception:
            return {"collection_name": PRODUCT_COLLECTION_NAME, "product_count": 0, "backend": "Milvus"}

    def close(self) -> None:
        if self._connected:
            connections.disconnect("product_embedding")
            self._connected = False
            logger.info("商品嵌入 Milvus 连接已关闭")


# 全局单例
product_embedding = ProductEmbeddingService()