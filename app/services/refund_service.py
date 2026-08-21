"""退款服务 - MySQL 数据库操作"""
import logging
import uuid
from typing import Optional
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.database.models import RefundModel, OrderModel
from app.database.connection import get_db
from app.models.schemas import RefundInfo, RefundStatus
from app.config import settings

logger = logging.getLogger(__name__)


async def create_refund(
    order_id: str, user_id: str, reason: str, amount: Optional[float] = None
) -> RefundInfo:
    """创建退款申请

    HITL 规则：如果退款金额 >= HITL_REFUND_THRESHOLD，状态设为 pending_approval，等待人工审核
    """
    session: AsyncSession = await get_db()
    try:
        # 验证订单是否存在且属于该用户
        result = await session.execute(
            select(OrderModel).where(
                OrderModel.order_id == order_id,
                OrderModel.user_id == user_id,
            )
        )
        order = result.scalar_one_or_none()
        if order is None:
            raise ValueError(f"订单 {order_id} 不存在或不属于用户 {user_id}")

        # 使用订单金额作为退款金额（如果未显式指定）
        if amount is None:
            amount = float(order.amount)

        # HITL：金额超过阈值则进入人工审核
        if amount >= settings.hitl_refund_threshold:
            status = RefundStatus.PENDING_APPROVAL.value
            logger.info(
                f"[HITL] 大额退款触发人工审核: user={user_id}, order={order_id}, "
                f"amount={amount} >= {settings.hitl_refund_threshold}"
            )
        else:
            status = RefundStatus.PENDING.value

        refund_id = f"REF-{uuid.uuid4().hex[:6].upper()}"
        refund = RefundModel(
            refund_id=refund_id,
            order_id=order_id,
            user_id=user_id,
            amount=amount,
            reason=reason,
            status=status,
        )
        session.add(refund)
        await session.commit()
        await session.refresh(refund)
        return _refund_to_info(refund)
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


async def query_refund_status(refund_id: str) -> Optional[RefundInfo]:
    """查询退款状态"""
    session: AsyncSession = await get_db()
    try:
        result = await session.execute(
            select(RefundModel).where(RefundModel.refund_id == refund_id)
        )
        refund = result.scalar_one_or_none()
        if refund is None:
            return None
        return _refund_to_info(refund)
    finally:
        await session.close()


async def query_refunds_by_order(order_id: str) -> list[RefundInfo]:
    """根据订单ID查询退款记录"""
    session: AsyncSession = await get_db()
    try:
        result = await session.execute(
            select(RefundModel).where(RefundModel.order_id == order_id)
        )
        return [_refund_to_info(r) for r in result.scalars().all()]
    finally:
        await session.close()


async def query_refunds_by_user(user_id: str) -> list[RefundInfo]:
    """根据用户ID查询退款记录"""
    session: AsyncSession = await get_db()
    try:
        result = await session.execute(
            select(RefundModel)
            .where(RefundModel.user_id == user_id)
            .order_by(RefundModel.created_at.desc())
        )
        return [_refund_to_info(r) for r in result.scalars().all()]
    finally:
        await session.close()


async def update_refund_status(
    refund_id: str, status: str, remarks: str | None = None
) -> Optional[RefundInfo]:
    """更新退款状态（管理员用）"""
    session: AsyncSession = await get_db()
    try:
        result = await session.execute(
            select(RefundModel).where(RefundModel.refund_id == refund_id)
        )
        refund = result.scalar_one_or_none()
        if refund is None:
            return None
        refund.status = status
        if remarks:
            refund.remarks = remarks
        await session.commit()
        await session.refresh(refund)
        return _refund_to_info(refund)
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


async def query_pending_approvals(limit: int = 50) -> list[RefundInfo]:
    """查询所有等待人工审核的退款申请（HITL 待审列表）"""
    session: AsyncSession = await get_db()
    try:
        result = await session.execute(
            select(RefundModel)
            .where(RefundModel.status == RefundStatus.PENDING_APPROVAL.value)
            .order_by(RefundModel.created_at.desc())
            .limit(limit)
        )
        return [_refund_to_info(r) for r in result.scalars().all()]
    finally:
        await session.close()


def _refund_to_info(refund: RefundModel) -> RefundInfo:
    return RefundInfo(
        refund_id=refund.refund_id,
        order_id=refund.order_id,
        user_id=refund.user_id,
        amount=float(refund.amount),
        reason=refund.reason,
        status=refund.status,
        created_at=refund.created_at.isoformat() if refund.created_at else "",
    )