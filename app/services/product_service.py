"""商品服务 - 查询在售商品（MySQL 主数据 + Redis 缓存加速）"""
import logging
from typing import Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.database.models import ProductModel
from app.database.connection import get_db
from app.models.schemas import ProductInfo
from app.services.redis_cache import redis_cache

logger = logging.getLogger(__name__)


async def query_product_by_id(product_id: str, use_cache: bool = True) -> Optional[ProductInfo]:
    """根据商品ID查询商品详情（优先 Redis 缓存）

    Args:
        product_id: 商品ID
        use_cache: 是否使用 Redis 缓存加速
    """
    # 1. 尝试 Redis 缓存
    if use_cache and redis_cache.is_connected:
        cached = await redis_cache.get_cached_product(product_id)
        if cached:
            logger.debug(f"Redis 缓存命中: {product_id}")
            # 增加热度
            await redis_cache.incr_product_view(product_id)
            return ProductInfo(**cached)

    # 2. MySQL 查询
    session: AsyncSession = await get_db()
    try:
        result = await session.execute(
            select(ProductModel).where(
                ProductModel.product_id == product_id,
                ProductModel.is_active == 1,
            )
        )
        product = result.scalar_one_or_none()
        if product is None:
            return None
        info = _product_to_info(product)

        # 3. 写入 Redis 缓存
        if redis_cache.is_connected:
            await redis_cache.cache_product_detail(product_id, info.model_dump())
            await redis_cache.incr_product_view(product_id)

        return info
    finally:
        await session.close()


async def query_products(
    category: str | None = None,
    keyword: str | None = None,
    use_cache: bool = True,
) -> list[ProductInfo]:
    """查询在售商品列表，支持按分类和关键词筛选（优先 Redis 缓存）

    Args:
        category: 商品分类
        keyword: 关键词搜索
        use_cache: 是否使用 Redis 缓存加速
    """
    # 1. 尝试 Redis 缓存（仅无关键词时可用缓存）
    cache_key = category or "all"
    if use_cache and not keyword and redis_cache.is_connected:
        cached = await redis_cache.get_cached_product_list(cache_key)
        if cached:
            logger.debug(f"Redis 列表缓存命中: {cache_key}")
            return [ProductInfo(**item) for item in cached]

    # 2. MySQL 查询
    session: AsyncSession = await get_db()
    try:
        stmt = select(ProductModel).where(ProductModel.is_active == 1)
        if category:
            stmt = stmt.where(ProductModel.category == category)
        if keyword:
            stmt = stmt.where(ProductModel.product_name.contains(keyword))
        stmt = stmt.order_by(ProductModel.category, ProductModel.product_id)
        result = await session.execute(stmt)
        products = [_product_to_info(p) for p in result.scalars().all()]

        # 3. 写入 Redis 缓存
        if not keyword and redis_cache.is_connected and products:
            await redis_cache.cache_product_list(
                cache_key, [p.model_dump() for p in products]
            )

        return products
    finally:
        await session.close()


async def query_categories(use_cache: bool = True) -> list[str]:
    """查询所有商品分类"""
    session: AsyncSession = await get_db()
    try:
        from sqlalchemy import distinct
        result = await session.execute(
            select(distinct(ProductModel.category))
            .where(ProductModel.is_active == 1)
            .order_by(ProductModel.category)
        )
        return [row[0] for row in result.all()]
    finally:
        await session.close()


async def get_hot_products(top_n: int = 10) -> list[ProductInfo]:
    """获取热门商品排行榜（基于 Redis ZSet）"""
    if not redis_cache.is_connected:
        # 降级：返回库存最多的商品
        return await _get_top_stock_products(top_n)

    hot_list = await redis_cache.get_hot_products(top_n)
    if not hot_list:
        return await _get_top_stock_products(top_n)

    products = []
    for product_id, views in hot_list:
        info = await query_product_by_id(product_id, use_cache=True)
        if info:
            products.append(info)
    return products


async def _get_top_stock_products(top_n: int) -> list[ProductInfo]:
    """降级：返回库存最多的商品"""
    session: AsyncSession = await get_db()
    try:
        stmt = (
            select(ProductModel)
            .where(ProductModel.is_active == 1)
            .order_by(ProductModel.stock.desc())
            .limit(top_n)
        )
        result = await session.execute(stmt)
        return [_product_to_info(p) for p in result.scalars().all()]
    finally:
        await session.close()


def _product_to_info(product: ProductModel) -> ProductInfo:
    return ProductInfo(
        product_id=product.product_id,
        product_name=product.product_name,
        category=product.category,
        price=float(product.price),
        description=product.description or "",
        size=product.size or "",
        color=product.color or "",
        stock=product.stock,
    )