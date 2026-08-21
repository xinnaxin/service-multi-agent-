"""Redis 缓存服务 - 热门商品缓存、购物车、秒杀库存扣减、用户Session

Key 设计规范:
- product:hot:{product_id}     → 热门商品详情缓存 (TTL: 30min)
- product:list:{category}      → 分类商品列表缓存 (TTL: 10min)
- cart:{user_id}               → 用户购物车 (Hash: product_id → quantity)
- flash:stock:{product_id}     → 秒杀库存 (String, DECR 原子扣减)
- session:{session_id}         → 用户会话 (已有, 由 RedisMemory 管理)
"""
import json
import logging
from typing import Optional
from datetime import timedelta
import redis.asyncio as aioredis
from app.config import settings

logger = logging.getLogger(__name__)

# TTL 常量
HOT_PRODUCT_TTL = timedelta(minutes=30)
PRODUCT_LIST_TTL = timedelta(minutes=10)
FLASH_STOCK_TTL = timedelta(hours=2)
CART_TTL = timedelta(days=7)


class RedisCacheService:
    """Redis 缓存服务单例"""

    _instance: Optional["RedisCacheService"] = None
    _redis: Optional[aioredis.Redis] = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    async def initialize(self) -> None:
        """初始化 Redis 连接"""
        if self._redis is not None:
            return
        try:
            self._redis = aioredis.from_url(
                settings.redis_url,
                encoding="utf-8",
                decode_responses=True,
            )
            await self._redis.ping()
            logger.info("Redis 缓存服务连接成功")
        except Exception as e:
            logger.warning(f"Redis 缓存服务连接失败: {e}")
            self._redis = None

    @property
    def redis(self) -> aioredis.Redis:
        if self._redis is None:
            raise RuntimeError("Redis 缓存服务未连接，请先调用 initialize()")
        return self._redis

    @property
    def is_connected(self) -> bool:
        return self._redis is not None

    async def close(self) -> None:
        if self._redis:
            await self._redis.close()
            self._redis = None
            logger.info("Redis 缓存服务已关闭")

    # ==================== 热门商品缓存 ====================

    async def cache_product_detail(self, product_id: str, data: dict) -> None:
        """缓存热门商品详情"""
        if not self.is_connected:
            return
        key = f"product:hot:{product_id}"
        await self.redis.set(key, json.dumps(data, ensure_ascii=False), ex=HOT_PRODUCT_TTL)

    async def get_cached_product(self, product_id: str) -> Optional[dict]:
        """获取缓存的热门商品详情"""
        if not self.is_connected:
            return None
        key = f"product:hot:{product_id}"
        data = await self.redis.get(key)
        if data:
            return json.loads(data)
        return None

    async def cache_product_list(self, category: str, data: list[dict]) -> None:
        """缓存分类商品列表"""
        if not self.is_connected:
            return
        key = f"product:list:{category or 'all'}"
        await self.redis.set(key, json.dumps(data, ensure_ascii=False), ex=PRODUCT_LIST_TTL)

    async def get_cached_product_list(self, category: str) -> Optional[list[dict]]:
        """获取缓存的分类商品列表"""
        if not self.is_connected:
            return None
        key = f"product:list:{category or 'all'}"
        data = await self.redis.get(key)
        if data:
            return json.loads(data)
        return None

    async def invalidate_product_cache(self, product_id: str) -> None:
        """使商品缓存失效（商品信息变更时调用）"""
        if not self.is_connected:
            return
        await self.redis.delete(f"product:hot:{product_id}")
        # 清除所有分类列表缓存
        keys = await self.redis.keys("product:list:*")
        if keys:
            await self.redis.delete(*keys)
        logger.info(f"商品缓存已失效: {product_id}")

    # ==================== 购物车 ====================

    async def cart_add(self, user_id: str, product_id: str, quantity: int = 1) -> dict:
        """添加商品到购物车"""
        if not self.is_connected:
            return {"error": "Redis 不可用"}
        key = f"cart:{user_id}"
        await self.redis.hincrby(key, product_id, quantity)
        await self.redis.expire(key, CART_TTL)
        return {"status": "success", "product_id": product_id, "quantity": quantity}

    async def cart_remove(self, user_id: str, product_id: str) -> dict:
        """从购物车移除商品"""
        if not self.is_connected:
            return {"error": "Redis 不可用"}
        key = f"cart:{user_id}"
        await self.redis.hdel(key, product_id)
        return {"status": "success", "product_id": product_id}

    async def cart_get(self, user_id: str) -> dict[str, int]:
        """获取用户购物车全部内容"""
        if not self.is_connected:
            return {}
        key = f"cart:{user_id}"
        raw = await self.redis.hgetall(key)
        return {k: int(v) for k, v in raw.items()}

    async def cart_clear(self, user_id: str) -> dict:
        """清空购物车"""
        if not self.is_connected:
            return {"error": "Redis 不可用"}
        key = f"cart:{user_id}"
        await self.redis.delete(key)
        return {"status": "success"}

    async def cart_update(self, user_id: str, product_id: str, quantity: int) -> dict:
        """更新购物车商品数量"""
        if not self.is_connected:
            return {"error": "Redis 不可用"}
        key = f"cart:{user_id}"
        if quantity <= 0:
            await self.redis.hdel(key, product_id)
        else:
            await self.redis.hset(key, product_id, quantity)
        await self.redis.expire(key, CART_TTL)
        return {"status": "success", "product_id": product_id, "quantity": quantity}

    # ==================== 秒杀库存扣减 ====================

    async def flash_init_stock(self, product_id: str, stock: int) -> None:
        """初始化秒杀库存"""
        if not self.is_connected:
            return
        key = f"flash:stock:{product_id}"
        await self.redis.set(key, stock, ex=FLASH_STOCK_TTL)
        logger.info(f"秒杀库存已初始化: {product_id} = {stock}")

    async def flash_deduct_stock(self, product_id: str, quantity: int = 1) -> dict:
        """原子扣减秒杀库存（使用 Lua 脚本保证原子性）

        Returns:
            {"success": bool, "remaining": int, "message": str}
        """
        if not self.is_connected:
            return {"success": False, "remaining": 0, "message": "Redis 不可用"}

        # Lua 脚本: 原子检查并扣减库存
        lua_script = """
        local key = KEYS[1]
        local amount = tonumber(ARGV[1])
        local stock = redis.call('GET', key)
        if stock == false then
            return {-1, 0}
        end
        stock = tonumber(stock)
        if stock < amount then
            return {0, stock}
        end
        local remaining = redis.call('DECRBY', key, amount)
        return {1, remaining}
        """
        key = f"flash:stock:{product_id}"
        result = await self.redis.eval(lua_script, 1, key, str(quantity))
        status, remaining = result

        if status == -1:
            return {"success": False, "remaining": 0, "message": "秒杀活动不存在"}
        if status == 0:
            return {"success": False, "remaining": remaining, "message": f"库存不足，仅剩 {remaining} 件"}
        return {"success": True, "remaining": remaining, "message": "抢购成功"}

    async def flash_get_stock(self, product_id: str) -> int:
        """查询秒杀剩余库存"""
        if not self.is_connected:
            return -1
        key = f"flash:stock:{product_id}"
        stock = await self.redis.get(key)
        return int(stock) if stock else -1

    # ==================== 热门商品排行榜 ====================

    async def incr_product_view(self, product_id: str) -> None:
        """增加商品浏览次数（ZSet 实现排行榜）"""
        if not self.is_connected:
            return
        await self.redis.zincrby("product:hot_rank", 1, product_id)

    async def get_hot_products(self, top_n: int = 10) -> list[tuple[str, int]]:
        """获取热门商品排行榜"""
        if not self.is_connected:
            return []
        result = await self.redis.zrevrange("product:hot_rank", 0, top_n - 1, withscores=True)
        return [(item[0], int(item[1])) for item in result]


# 全局单例
redis_cache = RedisCacheService()