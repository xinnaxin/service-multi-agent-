"""工作记忆模块 - 进程内存级临时缓存

三层记忆体系中的第二层：
- 速度最快（纯内存，无网络开销）
- 生命周期：单次会话请求内 + 短时 TTL（5分钟）
- 用途：
  1. 当前对话的上下文摘要（避免反复传完整历史给 LLM）
  2. 工具调用中间结果（同一轮对话内复用）
  3. 意图识别缓存（相似输入秒级命中）
  4. 用户实时偏好（本轮对话中提取的临时偏好）

与 Redis 短期记忆的区别：
  Redis 负责跨请求的持久对话历史（TTL=7天）
  工作记忆负责单次请求内/短时窗口的极速缓存（TTL=5分钟）
"""
from __future__ import annotations

import hashlib
import logging
import time
import threading
from dataclasses import dataclass, field
from typing import Any, Optional

logger = logging.getLogger(__name__)

# 默认 TTL（秒）
DEFAULT_TTL = 300  # 5 分钟


@dataclass
class _CacheEntry:
    """单个缓存条目"""
    value: Any
    expire_at: float  # 过期时间戳


class WorkingMemory:
    """工作记忆 - 进程级 LRU + TTL 缓存

    线程安全（使用细粒度锁）。
    全局单例，所有 Agent 共享。
    """

    _instance: Optional["WorkingMemory"] = None
    _lock = threading.Lock()

    def __new__(cls) -> "WorkingMemory":
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if getattr(self, "_initialized", False):
            return
        self._initialized = True
        self._store: dict[str, _CacheEntry] = {}
        self._max_size = 500  # 最大缓存条目数
        self._local = threading.local()  # 每请求隔离的临时上下文

    # ==================== 通用 KV 缓存 ====================

    def get(self, key: str) -> Optional[Any]:
        """获取缓存值，过期则自动删除"""
        entry = self._store.get(key)
        if entry is None:
            return None
        if time.time() > entry.expire_at:
            del self._store[key]
            return None
        return entry.value

    def set(self, key: str, value: Any, ttl: int = DEFAULT_TTL) -> None:
        """写入缓存"""
        # 容量控制：超过上限时清理最早过期条目
        if len(self._store) >= self._max_size:
            self._evict()
        self._store[key] = _CacheEntry(value=value, expire_at=time.time() + ttl)

    def delete(self, key: str) -> None:
        self._store.pop(key, None)

    def clear(self) -> None:
        """清空所有工作记忆"""
        self._store.clear()

    def _evict(self) -> None:
        """淘汰过期+最老的条目"""
        now = time.time()
        # 先清过期的
        expired_keys = [k for k, v in self._store.items() if now > v.expire_at]
        for k in expired_keys:
            del self._store[k]
        # 如果还是满的，删最早过期的
        if len(self._store) >= self._max_size:
            sorted_items = sorted(self._store.items(), key=lambda x: x[1].expire_at)
            for k, _ in sorted_items[: len(sorted_items) // 4]:
                del self._store[k]

    # ==================== 语义化便捷方法 ====================

    # ---- 意图识别缓存 ----

    @staticmethod
    def _intent_cache_key(user_input: str) -> str:
        digest = hashlib.md5(user_input.strip().encode()).hexdigest()[:16]
        return f"intent:{digest}"

    def get_intent(self, user_input: str) -> Optional[str]:
        """获取缓存的意图识别结果"""
        return self.get(self._intent_cache_key(user_input))

    def set_intent(self, user_input: str, intent: str) -> None:
        """缓存意图识别结果（TTL=10分钟，意图相对稳定）"""
        self.set(self._intent_cache_key(user_input), intent, ttl=600)

    # ---- 工具结果缓存 ----

    @staticmethod
    def _tool_cache_key(tool_name: str, args: dict) -> str:
        import json
        args_str = json.dumps(args, sort_keys=True, ensure_ascii=False)
        digest = hashlib.md5(f"{tool_name}:{args_str}".encode()).hexdigest()[:16]
        return f"tool:{digest}"

    def get_tool_result(self, tool_name: str, args: dict) -> Optional[str]:
        """获取缓存的工具调用结果"""
        return self.get(self._tool_cache_key(tool_name, args))

    def set_tool_result(self, tool_name: str, args: dict, result: str) -> None:
        """缓存工具调用结果（TTL=2分钟，商品/订单数据短时不变）"""
        self.set(self._tool_cache_key(tool_name, args), result, ttl=120)

    # ---- 每请求上下文（线程隔离） ----

    def set_request_context(self, key: str, value: Any) -> None:
        """设置当前请求内的临时上下文（请求结束自动消失）"""
        if not hasattr(self._local, "ctx"):
            self._local.ctx = {}
        self._local.ctx[key] = value

    def get_request_context(self, key: str) -> Optional[Any]:
        """获取当前请求内的临时上下文"""
        if not hasattr(self._local, "ctx"):
            return None
        return self._local.ctx.get(key)

    def clear_request_context(self) -> None:
        """清除当前请求的所有临时上下文"""
        if hasattr(self._local, "ctx"):
            self._local.ctx.clear()

    # ---- 用户画像快照缓存 ----

    def get_user_profile_snapshot(self, user_id: str) -> Optional[dict]:
        """获取用户画像的内存快照（避免每次都查 Milvus）"""
        return self.get(f"profile:{user_id}")

    def set_user_profile_snapshot(self, user_id: str, profile: dict) -> None:
        """缓存用户画像快照（TTL=10分钟）"""
        self.set(f"profile:{user_id}", profile, ttl=600)

    # ---- 统计 ----

    def stats(self) -> dict:
        """返回工作记忆统计信息"""
        now = time.time()
        active = sum(1 for v in self._store.values() if now <= v.expire_at)
        expired = len(self._store) - active
        return {
            "total_entries": len(self._store),
            "active_entries": active,
            "expired_entries": expired,
            "max_size": self._max_size,
        }


# 全局单例
working_memory = WorkingMemory()
