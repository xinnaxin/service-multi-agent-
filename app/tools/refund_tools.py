"""Tool Calling 层 - 退款相关工具

所有退款能力必须封装为 Tool。
"""
from langchain_core.tools import tool
from app.services.refund_service import (
    create_refund,
    query_refund_status,
    query_refunds_by_order,
    query_refunds_by_user,
)
from app.services.order_service import query_order_by_id
from app.models.schemas import RefundStatus
from app.config import settings


@tool
async def tool_create_refund(order_id: str, user_id: str, reason: str) -> str:
    """创建退款申请。

    Args:
        order_id: 要退款的订单ID
        user_id: 用户ID
        reason: 退款原因

    Returns:
        退款申请结果字符串（HITL 触发时会提示待审核）
    """
    order = await query_order_by_id(order_id)
    if not order:
        return f"创建退款失败: 未找到订单 {order_id}。"
    if order.user_id != user_id:
        return f"创建退款失败: 订单 {order_id} 不属于用户 {user_id}。"
    refund = await create_refund(order_id, user_id, reason, order.amount)

    if refund.status == RefundStatus.PENDING_APPROVAL.value:
        return (
            f"退款申请已提交，由于本次退款金额 ¥{refund.amount} "
            f"超过自动审批上限 ¥{settings.hitl_refund_threshold}，"
            f"已进入人工审核流程（Human-in-the-Loop）。\n"
            f"退款单号: {refund.refund_id}\n"
            f"关联订单: {refund.order_id}\n"
            f"退款原因: {refund.reason}\n"
            f"当前状态: 等待人工审核\n"
            f"我们的客服人员会在 24 小时内处理完毕，处理结果将通过站内消息通知您。"
        )
    return (
        f"退款申请已创建成功!\n"
        f"退款单号: {refund.refund_id}\n"
        f"订单号: {refund.order_id}\n"
        f"退款金额: ¥{refund.amount}\n"
        f"退款原因: {refund.reason}\n"
        f"当前状态: {refund.status}\n"
        f"创建时间: {refund.created_at}"
    )


@tool
async def tool_query_refund(refund_id: str) -> str:
    """查询退款状态。

    Args:
        refund_id: 退款单号，格式如 REF-001

    Returns:
        退款状态字符串
    """
    refund = await query_refund_status(refund_id)
    if not refund:
        return f"未找到退款单 {refund_id}，请确认退款单号是否正确。"
    return (
        f"退款单号: {refund.refund_id}\n"
        f"关联订单: {refund.order_id}\n"
        f"退款金额: ¥{refund.amount}\n"
        f"退款原因: {refund.reason}\n"
        f"状态: {refund.status}\n"
        f"申请时间: {refund.created_at}"
    )


@tool
async def tool_query_refunds_by_order(order_id: str) -> str:
    """查询订单关联的退款记录。

    Args:
        order_id: 订单ID

    Returns:
        退款记录列表字符串
    """
    refunds = await query_refunds_by_order(order_id)
    if not refunds:
        return f"订单 {order_id} 暂无退款记录。"
    lines = [f"订单 {order_id} 的退款记录:"]
    for r in refunds:
        lines.append(f"  - {r.refund_id}: ¥{r.amount} [{r.status}] - {r.reason}")
    return "\n".join(lines)


@tool
async def tool_query_refunds_by_user(user_id: str) -> str:
    """查询用户的所有退款记录。

    Args:
        user_id: 用户ID

    Returns:
        退款记录列表字符串
    """
    refunds = await query_refunds_by_user(user_id)
    if not refunds:
        return f"用户 {user_id} 暂无退款记录。"
    lines = [f"用户 {user_id} 的退款记录:"]
    for r in refunds:
        lines.append(f"  - {r.refund_id}: 订单{r.order_id} ¥{r.amount} [{r.status}]")
    return "\n".join(lines)