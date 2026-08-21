"""Tool Calling 层 - 订单相关工具

所有外部能力必须封装为 Tool，禁止 Agent 直接访问数据库。
"""
from langchain_core.tools import tool
from app.services.order_service import (
    query_order_by_id,
    query_orders_by_user,
    query_order_tracking,
    query_payment_status,
)


@tool
async def tool_query_order(order_id: str) -> str:
    """查询指定订单的详细信息。

    Args:
        order_id: 订单ID，格式如 ORD-001

    Returns:
        订单详细信息字符串
    """
    order = await query_order_by_id(order_id)
    if not order:
        return f"未找到订单 {order_id}，请确认订单号是否正确。"
    return (
        f"订单号: {order.order_id}\n"
        f"商品: {order.product_name}\n"
        f"金额: ¥{order.amount}\n"
        f"状态: {order.status}\n"
        f"下单时间: {order.created_at}\n"
        f"支付状态: {order.payment_status}\n"
        f"物流单号: {order.tracking_number or '暂无'}"
    )


@tool
async def tool_query_user_orders(user_id: str) -> str:
    """查询用户的所有订单列表。

    Args:
        user_id: 用户ID，格式如 USR-001

    Returns:
        用户订单列表字符串
    """
    orders = await query_orders_by_user(user_id)
    if not orders:
        return f"用户 {user_id} 暂无订单记录。"
    lines = [f"用户 {user_id} 的订单列表:"]
    for o in orders:
        lines.append(f"  - {o.order_id}: {o.product_name} (¥{o.amount}) [{o.status}]")
    return "\n".join(lines)


@tool
async def tool_query_logistics(order_id: str) -> str:
    """查询订单的物流追踪信息。

    Args:
        order_id: 订单ID，格式如 ORD-001

    Returns:
        物流追踪信息字符串
    """
    tracking = await query_order_tracking(order_id)
    if not tracking:
        return f"订单 {order_id} 暂无物流信息，可能尚未发货。"
    lines = [
        f"物流信息 - 订单 {order_id}:",
        f"快递公司: {tracking['carrier']}",
        f"运单号: {tracking['tracking_number']}",
        f"当前状态: {tracking['status']}",
        f"当前位置: {tracking['current_location']}",
        f"预计送达: {tracking['estimated_delivery']}",
        "物流轨迹:",
    ]
    for h in tracking["history"]:
        lines.append(f"  {h['time']} - {h['status']}")
    return "\n".join(lines)


@tool
async def tool_query_payment(order_id: str) -> str:
    """查询订单的支付状态。

    Args:
        order_id: 订单ID，格式如 ORD-001

    Returns:
        支付状态字符串
    """
    payment = await query_payment_status(order_id)
    if not payment:
        return f"未找到订单 {order_id} 的支付信息。"
    return (
        f"支付信息 - 订单 {order_id}:\n"
        f"支付状态: {payment['payment_status']}\n"
        f"支付金额: ¥{payment['amount']}\n"
        f"支付方式: {payment['method']}\n"
        f"支付时间: {payment['paid_at'] or '未支付'}"
    )