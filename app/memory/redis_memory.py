"""Redis Memory 模块 - 会话记忆管理

保存结构:
1. session:{session_id} -> {
    conversation_history: [...],
    agent_state: {...},
    user_context: {...}
}
2. user_history:{user_id} -> [Message, ...]  # 用户级别历史，跨会话持久化

支持断点恢复、多轮对话和用户级历史记忆。
"""
import json
import logging
from typing import Optional, Any
from datetime import datetime, timedelta
import redis.asyncio as aioredis
from app.config import settings
from app.models.schemas import Message

logger = logging.getLogger(__name__)


class RedisMemory:
    """Redis 会话记忆管理"""

    def __init__(self):
        self._redis: Optional[aioredis.Redis] = None
        self._ttl = timedelta(days=7)  # 会话过期时间7天
        self._user_history_ttl = timedelta(days=30)  # 用户历史过期时间30天（更持久）

    async def initialize(self) -> None:
        """初始化 Redis 连接"""
        try:
            self._redis = aioredis.from_url(
                settings.redis_url,
                encoding="utf-8",
                decode_responses=True,
            )
            await self._redis.ping()
            logger.info("Redis 连接成功")
        except Exception as e:
            logger.warning(f"Redis 连接失败: {e}，将使用内存存储作为后备")
            self._redis = None

    @property
    def redis(self) -> aioredis.Redis:
        if self._redis is None:
            raise RuntimeError("Redis 未连接，请先调用 initialize()")
        return self._redis

    @property
    def is_connected(self) -> bool:
        return self._redis is not None

    def _session_key(self, session_id: str) -> str:
        return f"session:{session_id}"

    def _user_history_key(self, user_id: str) -> str:
        """用户级别历史存储键"""
        return f"user_history:{user_id}"

    # ---- 会话管理 ----

    async def get_session(self, session_id: str) -> Optional[dict]:
        """获取会话数据"""
        if not self.is_connected:
            return None
        try:
            data = await self.redis.get(self._session_key(session_id))
            if data:
                return json.loads(data)
        except Exception as e:
            logger.error(f"获取会话失败: {e}")
        return None

    async def save_session(self, session_id: str, data: dict) -> None:
        """保存会话数据"""
        if not self.is_connected:
            return
        try:
            key = self._session_key(session_id)
            await self.redis.set(key, json.dumps(data, ensure_ascii=False), ex=self._ttl)
        except Exception as e:
            logger.error(f"保存会话失败: {e}")

    async def delete_session(self, session_id: str) -> None:
        """删除会话数据"""
        if not self.is_connected:
            return
        try:
            await self.redis.delete(self._session_key(session_id))
        except Exception as e:
            logger.error(f"删除会话失败: {e}")

    # ---- 对话历史管理（会话级） ----

    async def get_conversation_history(self, session_id: str) -> list[Message]:
        """获取对话历史（会话级）"""
        if not self.is_connected:
            return []
        try:
            session = await self.get_session(session_id)
            if session and "conversation_history" in session:
                return [Message(**m) for m in session["conversation_history"]]
        except Exception as e:
            logger.error(f"获取对话历史失败: {e}")
        return []

    async def add_message(self, session_id: str, message: Message) -> None:
        """添加消息到对话历史（会话级）"""
        session = await self.get_session(session_id) or {}
        if "conversation_history" not in session:
            session["conversation_history"] = []
        session["conversation_history"].append(message.model_dump())
        await self.save_session(session_id, session)

    async def clear_history(self, session_id: str) -> None:
        """清除对话历史（会话级）"""
        session = await self.get_session(session_id) or {}
        session["conversation_history"] = []
        await self.save_session(session_id, session)

    # ---- 用户级历史管理（跨会话持久化） ----

    async def get_user_history(self, user_id: str, limit: int = 50) -> list[Message]:
        """获取用户的完整对话历史（跨会话持久化）
        
        从 Redis List 中读取，返回最近 limit 条消息
        """
        if not self.is_connected:
            return []
        try:
            key = self._user_history_key(user_id)
            # LRANGE 读取列表，0 表示第一个元素，-1 表示最后一个
            # 使用负索引从尾部读取最近的 limit 条
            data = await self.redis.lrange(key, -limit, -1)
            if data:
                return [Message(**json.loads(d)) for d in data]
        except Exception as e:
            logger.error(f"获取用户历史失败: {e}")
        return []

    async def append_user_message(self, user_id: str, message: Message) -> None:
        """追加消息到用户历史（跨会话持久化）
        
        使用 Redis List 存储，支持高效追加和读取
        """
        if not self.is_connected:
            return
        try:
            key = self._user_history_key(user_id)
            # 将消息序列化为 JSON 存储
            msg_json = json.dumps(message.model_dump(), ensure_ascii=False)
            await self.redis.rpush(key, msg_json)
            # 设置过期时间，确保历史在 30 天内持久化
            await self.redis.expire(key, int(self._user_history_ttl.total_seconds()))
            logger.debug(f"已追加消息到用户 {user_id} 的历史")
        except Exception as e:
            logger.error(f"追加用户历史消息失败: {e}")

    async def clear_user_history(self, user_id: str) -> None:
        """清除用户的所有历史"""
        if not self.is_connected:
            return
        try:
            await self.redis.delete(self._user_history_key(user_id))
            logger.info(f"已清除用户 {user_id} 的历史对话")
        except Exception as e:
            logger.error(f"清除用户历史失败: {e}")

    async def get_user_history_length(self, user_id: str) -> int:
        """获取用户历史记录条数"""
        if not self.is_connected:
            return 0
        try:
            key = self._user_history_key(user_id)
            return await self.redis.llen(key) or 0
        except Exception as e:
            logger.error(f"获取用户历史长度失败: {e}")
            return 0

    # ---- Agent 状态管理 ----

    async def get_agent_state(self, session_id: str) -> Optional[dict]:
        """获取 Agent 状态"""
        session = await self.get_session(session_id)
        if session:
            return session.get("agent_state")
        return None

    async def save_agent_state(self, session_id: str, state: dict) -> None:
        """保存 Agent 状态（支持断点恢复）"""
        session = await self.get_session(session_id) or {}
        session["agent_state"] = state
        await self.save_session(session_id, session)

    # ---- 用户上下文管理 ----

    async def get_user_context(self, session_id: str) -> Optional[dict]:
        """获取用户上下文"""
        session = await self.get_session(session_id)
        if session:
            return session.get("user_context")
        return None

    async def save_user_context(self, session_id: str, context: dict) -> None:
        """保存用户上下文"""
        session = await self.get_session(session_id) or {}
        session["user_context"] = context
        await self.save_session(session_id, session)

    # ---- 断点恢复 ----

    async def save_checkpoint(self, session_id: str, checkpoint: dict) -> None:
        """保存工作流断点"""
        session = await self.get_session(session_id) or {}
        session["checkpoint"] = checkpoint
        session["checkpoint_time"] = datetime.now().isoformat()
        await self.save_session(session_id, session)

    async def get_checkpoint(self, session_id: str) -> Optional[dict]:
        """获取工作流断点，支持断点恢复"""
        session = await self.get_session(session_id)
        if session:
            return session.get("checkpoint")
        return None

    async def close(self) -> None:
        """关闭 Redis 连接"""
        if self.is_connected:
            await self._redis.close()
            logger.info("Redis 连接已关闭")