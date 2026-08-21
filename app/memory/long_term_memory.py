"""长期记忆模块 - 基于 Milvus + Redis 的用户画像存储

三层记忆体系中的第三层：
- 生命周期：永久（跨会话、跨重启）
- 存储载体：
  1. Redis Hash  → 用户画像结构化字段（偏好分类、历史订单摘要、常问问题）
  2. Milvus      → 用户画像 Embedding 向量（用于语义检索相似用户、个性化推荐）
- 用途：
  1. 个性化问候（记住用户称呼、会员等级）
  2. 主动推荐（基于历史偏好推荐商品）
  3. 对话上下文增强（注入用户画像到 System Prompt）
  4. 相似用户画像检索（找到相似品味用户做协同过滤）

Milvus Collection: user_profiles
  - user_id (VARCHAR, primary)
  - profile_text (VARCHAR)        : 用户画像文本（偏好+历史摘要）
  - embedding (FLOAT_VECTOR)      : 画像文本的 Embedding
  - vip_level (VARCHAR)            : 会员等级
  - preferred_category (VARCHAR)   : 偏好分类
"""
from __future__ import annotations

import json
import logging
import time
from typing import Any, Optional

from app.config import settings
from app.memory.working_memory import working_memory
from app.services.redis_cache import redis_cache

logger = logging.getLogger(__name__)

USER_PROFILE_COLLECTION = "user_profiles"
PROFILE_REDIS_KEY = "user_profile:{user_id}"

# 向量维度映射（与 product_embedding_service 保持一致）
EMBEDDING_DIMS = {
    "text-embedding-v1": 1536,
    "text-embedding-v2": 1536,
    "text-embedding-v3": 1024,
    "text-embedding-3-small": 1536,
    "text-embedding-3-large": 3072,
}


class LongTermMemory:
    """长期记忆 - 用户画像管理

    双写策略：Redis 存结构化字段 + Milvus 存语义向量。
    读取时先查工作记忆快照 → Redis 结构化 → Milvus 语义搜索。
    """

    _instance: Optional["LongTermMemory"] = None
    _collection = None
    _connected: bool = False
    _initialized: bool = False

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        self._embedding_model = None
        self._dim = EMBEDDING_DIMS.get(settings.embedding_model, 1536)

    # ==================== Milvus 连接 ====================

    async def initialize(self) -> None:
        """初始化 Milvus 连接和用户画像集合"""
        if not settings.openai_api_key or settings.openai_api_key == "your-api-key-here":
            logger.info("未配置 API Key，长期记忆 Milvus 模块跳过初始化")
            return
        try:
            from pymilvus import (
                connections,
                Collection,
                CollectionSchema,
                FieldSchema,
                DataType,
                utility,
            )
            from app.rag.embedding import EmbeddingModel

            # 连接 Milvus（复用 product_embedding 的 alias 或独立连接）
            alias = "long_term_memory"
            if not self._connected:
                connections.connect(
                    alias=alias,
                    host=settings.milvus_host,
                    port=settings.milvus_port,
                    user=settings.milvus_user or None,
                    password=settings.milvus_password or None,
                    secure=settings.milvus_secure,
                )
                self._connected = True
                logger.info(f"长期记忆 Milvus 已连接: {settings.milvus_host}:{settings.milvus_port}")

            # 创建集合
            if not utility.has_collection(USER_PROFILE_COLLECTION, using=alias):
                fields = [
                    FieldSchema(name="user_id", dtype=DataType.VARCHAR, is_primary=True, max_length=64),
                    FieldSchema(name="profile_text", dtype=DataType.VARCHAR, max_length=65535),
                    FieldSchema(name="vip_level", dtype=DataType.VARCHAR, max_length=32),
                    FieldSchema(name="preferred_category", dtype=DataType.VARCHAR, max_length=64),
                    FieldSchema(name="embedding", dtype=DataType.FLOAT_VECTOR, dim=self._dim),
                ]
                schema = CollectionSchema(fields, description="用户画像长期记忆集合")
                self._collection = Collection(
                    USER_PROFILE_COLLECTION, schema, using=alias
                )
                self._collection.create_index(
                    "embedding",
                    {"metric_type": "IP", "index_type": "IVF_FLAT", "params": {"nlist": 128}},
                )
                logger.info(f"用户画像集合已创建: {USER_PROFILE_COLLECTION}")
            else:
                self._collection = Collection(USER_PROFILE_COLLECTION, using=alias)

            self._collection.load()
            self._embedding_model = EmbeddingModel()
            logger.info("长期记忆用户画像服务初始化完成")
        except Exception as e:
            logger.warning(f"长期记忆 Milvus 初始化失败（降级为纯 Redis 模式）: {e}")
            self._connected = False

    @property
    def is_connected(self) -> bool:
        return self._connected and self._collection is not None

    def _ensure_collection(self):
        if self._collection is None:
            raise RuntimeError("LongTermMemory 未初始化（Milvus 不可用）")
        return self._collection

    # ==================== 用户画像 CRUD ====================

    async def get_profile(self, user_id: str) -> dict:
        """获取用户画像

        查询顺序：工作记忆快照 → Redis 结构化 → 默认空画像
        """
        # 1. 工作记忆快照
        snapshot = working_memory.get_user_profile_snapshot(user_id)
        if snapshot:
            return snapshot

        # 2. Redis 结构化
        profile = await self._get_profile_from_redis(user_id)

        # 3. 写入工作记忆快照
        if profile:
            working_memory.set_user_profile_snapshot(user_id, profile)
        return profile

    async def update_profile(self, user_id: str, updates: dict) -> dict:
        """增量更新用户画像

        Args:
            user_id: 用户ID
            updates: 要更新的字段，如 {"preferred_category": "数码", "vip_level": "gold"}
        Returns:
            更新后的完整画像
        """
        current = await self.get_profile(user_id)
        if not current:
            current = {"user_id": user_id}

        # 合并更新
        current.update(updates)
        current["updated_at"] = time.time()

        # 写 Redis
        await self._save_profile_to_redis(user_id, current)
        # 写工作记忆快照
        working_memory.set_user_profile_snapshot(user_id, current)
        # 异步更新 Milvus（不阻塞主流程）
        try:
            await self._upsert_milvus(user_id, current)
        except Exception as e:
            logger.warning(f"Milvus 画像更新失败（不影响主流程）: {e}")

        return current

    async def record_interaction(self, user_id: str, interaction: dict) -> None:
        """记录用户交互行为，用于画像自动学习

        Args:
            user_id: 用户ID
            interaction: 交互信息，如
                {"type": "query_order", "category": "数码", "amount": 299.0}
                {"type": "refund", "order_id": "ORD-xxx", "amount": 500.0}
                {"type": "faq", "question": "退换货政策"}
        """
        profile = await self.get_profile(user_id)
        if not profile:
            profile = {"user_id": user_id}

        # 根据交互类型更新画像
        itype = interaction.get("type", "")

        if itype == "query_order" or itype == "purchase":
            cat = interaction.get("category", "")
            if cat:
                # 更新偏好分类计数
                prefs = profile.get("category_preferences", {})
                prefs[cat] = prefs.get(cat, 0) + 1
                profile["category_preferences"] = prefs
                # 更新最偏好分类
                top_cat = max(prefs, key=prefs.get)
                profile["preferred_category"] = top_cat

        elif itype == "faq":
            # 记录常问问题
            faqs = profile.get("frequent_questions", [])
            q = interaction.get("question", "")
            if q and q not in faqs[-5:]:
                faqs.append(q)
                profile["frequent_questions"] = faqs[-20:]  # 保留最近20条

        elif itype == "refund":
            # 记录退款次数
            profile["refund_count"] = profile.get("refund_count", 0) + 1
            profile["total_refund_amount"] = (
                profile.get("total_refund_amount", 0) + interaction.get("amount", 0)
            )

        # 记录总交互次数
        profile["interaction_count"] = profile.get("interaction_count", 0) + 1
        profile["last_active"] = time.time()

        # 写入存储
        await self._save_profile_to_redis(user_id, profile)
        working_memory.set_user_profile_snapshot(user_id, profile)

        # 每 5 次交互更新一次 Milvus 向量（降低开销）
        if profile["interaction_count"] % 5 == 0:
            try:
                await self._upsert_milvus(user_id, profile)
            except Exception as e:
                logger.warning(f"Milvus 画像定期更新失败: {e}")

    async def build_profile_context(self, user_id: str) -> str:
        """构建注入 LLM System Prompt 的用户画像上下文

        Returns:
            格式化的用户画像文本，如：
            "用户偏好: 数码类商品; 历史退款: 1次; 常问: 退换货政策; 会员等级: gold"
        """
        profile = await self.get_profile(user_id)
        if not profile or not user_id:
            return ""

        parts = []
        if profile.get("preferred_category"):
            parts.append(f"偏好分类: {profile['preferred_category']}")
        if profile.get("vip_level"):
            parts.append(f"会员等级: {profile['vip_level']}")
        if profile.get("refund_count"):
            parts.append(f"历史退款{profile['refund_count']}次")
        if profile.get("frequent_questions"):
            top_faqs = profile["frequent_questions"][-3:]
            parts.append(f"常问: {'、'.join(top_faqs)}")
        if profile.get("interaction_count"):
            parts.append(f"累计交互{profile['interaction_count']}次")

        if not parts:
            return ""

        return "用户画像 [" + "; ".join(parts) + "]"

    # ==================== 相似用户检索 ====================

    async def find_similar_users(self, user_id: str, top_k: int = 5) -> list[dict]:
        """基于用户画像向量检索相似用户（协同过滤推荐）

        Args:
            user_id: 目标用户ID
            top_k: 返回数量

        Returns:
            相似用户列表 [{user_id, score, preferred_category, vip_level}, ...]
        """
        if not self.is_connected:
            return []

        collection = self._ensure_collection()

        # 获取当前用户的画像向量
        try:
            results = collection.query(
                expr=f'user_id == "{user_id}"',
                output_fields=["embedding"],
                limit=1,
            )
            if not results:
                return []
            query_vec = results[0]["embedding"]
        except Exception as e:
            logger.warning(f"获取用户画像向量失败: {e}")
            return []

        # 语义搜索相似用户
        search_params = {"metric_type": "IP", "params": {"nprobe": 16}}
        search_results = collection.search(
            data=[query_vec],
            anns_field="embedding",
            param=search_params,
            limit=top_k + 1,  # +1 排除自己
            output_fields=["user_id", "vip_level", "preferred_category"],
        )

        similar = []
        for hits in search_results:
            for hit in hits:
                uid = hit.entity.get("user_id", "")
                if uid != user_id:  # 排除自己
                    similar.append({
                        "user_id": uid,
                        "score": round(hit.score, 4),
                        "vip_level": hit.entity.get("vip_level", ""),
                        "preferred_category": hit.entity.get("preferred_category", ""),
                    })

        return similar[:top_k]

    # ==================== Redis 存储 ====================

    async def _get_profile_from_redis(self, user_id: str) -> dict:
        """从 Redis 获取用户画像"""
        if not redis_cache.is_connected:
            return {}
        try:
            data = await redis_cache.redis.get(PROFILE_REDIS_KEY.format(user_id=user_id))
            if data:
                return json.loads(data)
        except Exception as e:
            logger.error(f"从 Redis 获取用户画像失败: {e}")
        return {}

    async def _save_profile_to_redis(self, user_id: str, profile: dict) -> None:
        """保存用户画像到 Redis（TTL=30天）"""
        if not redis_cache.is_connected:
            return
        try:
            key = PROFILE_REDIS_KEY.format(user_id=user_id)
            await redis_cache.redis.set(
                key, json.dumps(profile, ensure_ascii=False), ex=86400 * 30
            )
        except Exception as e:
            logger.error(f"保存用户画像到 Redis 失败: {e}")

    # ==================== Milvus 向量存储 ====================

    def _build_profile_text(self, profile: dict) -> str:
        """将用户画像构建为文本用于 Embedding"""
        parts = [
            f"用户ID: {profile.get('user_id', '')}",
            f"会员等级: {profile.get('vip_level', '普通')}",
            f"偏好分类: {profile.get('preferred_category', '未知')}",
        ]
        prefs = profile.get("category_preferences", {})
        if prefs:
            top = sorted(prefs.items(), key=lambda x: x[1], reverse=True)[:3]
            parts.append(f"偏好明细: {', '.join(f'{k}({v}次)' for k, v in top)}")
        if profile.get("frequent_questions"):
            parts.append(f"常问问题: {'、'.join(profile['frequent_questions'][-3:])}")
        if profile.get("refund_count"):
            parts.append(f"退款次数: {profile['refund_count']}")
        parts.append(f"累计交互: {profile.get('interaction_count', 0)}次")
        return " | ".join(parts)

    async def _upsert_milvus(self, user_id: str, profile: dict) -> None:
        """更新/插入用户画像到 Milvus"""
        if not self.is_connected or self._embedding_model is None:
            return

        collection = self._ensure_collection()
        profile_text = self._build_profile_text(profile)
        embedding = await self._embedding_model.embed_query(profile_text)

        # 先删除旧数据
        collection.delete(f'user_id == "{user_id}"')

        # 插入新数据
        entities = [
            [user_id],
            [profile_text],
            [profile.get("vip_level", "普通")],
            [profile.get("preferred_category", "")],
            [embedding],
        ]
        collection.insert(entities)
        collection.flush()
        logger.info(f"用户画像已更新到 Milvus: {user_id}")

    def close(self) -> None:
        if self._connected:
            try:
                from pymilvus import connections
                connections.disconnect("long_term_memory")
            except Exception:
                pass
            self._connected = False


# 全局单例
long_term_memory = LongTermMemory()
