"""订单服务 - MySQL 数据库操作"""
import logging
from typing import Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from app.database.models import OrderModel, ProductModel, TrackingLogModel, TrackingHistoryModel
from app.database.connection import get_db
from app.models.schemas import OrderInfo

logger = logging.getLogger(__name__)


async def query_order_by_id(order_id: str) -> Optional[OrderInfo]:
    """根据订单ID查询订单"""
    session: AsyncSession = await get_db()
    try:
        result = await session.execute(
            select(OrderModel)
            .options(selectinload(OrderModel.product))
            .where(OrderModel.order_id == order_id)
        )
        order = result.scalar_one_or_none()
        if order is None:
            return None
        return _order_to_info(order)
    finally:
        await session.close()


async def query_orders_by_user(user_id: str) -> list[OrderInfo]:
    """根据用户ID查询所有订单"""
    session: AsyncSession = await get_db()
    try:
        result = await session.execute(
            select(OrderModel)
            .options(selectinload(OrderModel.product))
            .where(OrderModel.user_id == user_id)
            .order_by(OrderModel.created_at.desc())
        )
        return [_order_to_info(o) for o in result.scalars().all()]
    finally:
        await session.close()


async def query_order_tracking(order_id: str) -> Optional[dict]:
    """查询订单物流信息"""
    session: AsyncSession = await get_db()
    try:
        # 查询物流主记录
        result = await session.execute(
            select(TrackingLogModel).where(TrackingLogModel.order_id == order_id)
        )
        tracking = result.scalar_one_or_none()
        if tracking is None:
            return None

        # 查询物流历史
        hist_result = await session.execute(
            select(TrackingHistoryModel)
            .where(TrackingHistoryModel.tracking_number == tracking.tracking_number)
            .order_by(TrackingHistoryModel.event_time.desc())
        )
        history = [
            {
                "time": h.event_time.strftime("%Y-%m-%d %H:%M"),
                "status": h.status,
            }
            for h in hist_result.scalars().all()
        ]

        return {
            "order_id": order_id,
            "tracking_number": tracking.tracking_number,
            "carrier": tracking.carrier,
            "status": tracking.status,
            "estimated_delivery": tracking.estimated_delivery.isoformat() if tracking.estimated_delivery else None,
            "current_location": tracking.location,
            "history": history,
        }
    finally:
        await session.close()


async def query_payment_status(order_id: str) -> Optional[dict]:
    """查询支付状态"""
    order = await query_order_by_id(order_id)
    if order is None:
        return None
    return {
        "order_id": order_id,
        "payment_status": order.payment_status,
        "amount": order.amount,
        "method": order.payment_method or "未知",
        "paid_at": order.created_at if order.payment_status == "paid" else None,
    }


async def get_all_orders(limit: int = 100) -> list[OrderInfo]:
    """获取所有订单（管理员用）"""
    session: AsyncSession = await get_db()
    try:
        result = await session.execute(
            select(OrderModel)
            .options(selectinload(OrderModel.product))
            .order_by(OrderModel.created_at.desc())
            .limit(limit)
        )
        return [_order_to_info(o) for o in result.scalars().all()]
    finally:
        await session.close()


def _order_to_info(order: OrderModel) -> OrderInfo:
    product = order.product
    return OrderInfo(
        order_id=order.order_id,
        user_id=order.user_id,
        product_id=order.product_id,
        product_name=product.product_name if product else "",
        product_category=product.category if product else "",
        amount=float(order.amount),
        status=order.status,
        created_at=order.created_at.isoformat() if order.created_at else "",
        tracking_number=order.tracking_number,
        payment_status=order.payment_status,
        payment_method=order.payment_method,
    )