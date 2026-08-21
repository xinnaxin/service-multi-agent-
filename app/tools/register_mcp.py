"""工具注册入口 - 将现有 LangChain 工具注册到 MCP Registry

注册后，工具可通过 MCP 协议统一调用，支持:
- 跨 Agent 复用（通过白名单控制）
- 热更新（运行时 register/unregister）
- 远程部署（通过 MCP Server 暴露 HTTP 接口）
- OpenTelemetry 自动追踪
"""
import logging

from app.mcp.registry import mcp_registry
from app.mcp.client import mcp_client, configure_mcp_client
from app.mcp.context import mcp_context

logger = logging.getLogger(__name__)

# 标记是否已注册（避免重复注册）
_registered: bool = False


def register_all_tools() -> None:
    """注册所有工具到 MCP Registry

    在应用启动时调用一次。
    每个工具的 agents 字段控制哪些 Agent 可调用（白名单）。
    """
    global _registered
    if _registered:
        return
    _registered = True

    # ========== 订单工具 ==========
    from app.tools.order_tools import (
        tool_query_order,
        tool_query_user_orders,
        tool_query_logistics,
        tool_query_payment,
    )
    mcp_registry.register(
        name="tool_query_order",
        func=tool_query_order,
        description="查询指定订单的详细信息",
        category="order",
        agents=["order_agent"],
    )
    mcp_registry.register(
        name="tool_query_user_orders",
        func=tool_query_user_orders,
        description="查询用户的所有订单列表",
        category="order",
        agents=["order_agent"],
    )
    mcp_registry.register(
        name="tool_query_logistics",
        func=tool_query_logistics,
        description="查询订单的物流追踪信息",
        category="order",
        agents=["order_agent"],
    )
    mcp_registry.register(
        name="tool_query_payment",
        func=tool_query_payment,
        description="查询订单的支付状态",
        category="order",
        agents=["order_agent"],
    )

    # ========== 退款工具 ==========
    from app.tools.refund_tools import (
        tool_create_refund,
        tool_query_refund,
        tool_query_refunds_by_order,
        tool_query_refunds_by_user,
    )
    mcp_registry.register(
        name="tool_create_refund",
        func=tool_create_refund,
        description="创建退款申请（HITL 触发时进入人工审核）",
        category="refund",
        agents=["refund_agent"],
    )
    mcp_registry.register(
        name="tool_query_refund",
        func=tool_query_refund,
        description="查询退款状态",
        category="refund",
        agents=["refund_agent"],
    )
    mcp_registry.register(
        name="tool_query_refunds_by_order",
        func=tool_query_refunds_by_order,
        description="查询订单关联的退款记录",
        category="refund",
        agents=["refund_agent"],
    )
    mcp_registry.register(
        name="tool_query_refunds_by_user",
        func=tool_query_refunds_by_user,
        description="查询用户的所有退款记录",
        category="refund",
        agents=["refund_agent"],
    )

    # ========== 商品工具 ==========
    from app.tools.product_tools import (
        tool_query_product,
        tool_query_products,
        tool_query_categories,
    )
    mcp_registry.register(
        name="tool_query_product",
        func=tool_query_product,
        description="查询指定商品的详细信息",
        category="product",
        agents=["order_agent"],
    )
    mcp_registry.register(
        name="tool_query_products",
        func=tool_query_products,
        description="查询在售商品列表，可按分类筛选",
        category="product",
        agents=["order_agent"],
    )
    mcp_registry.register(
        name="tool_query_categories",
        func=tool_query_categories,
        description="查询所有商品分类",
        category="product",
        agents=["order_agent"],
    )

    # ========== FAQ 工具 ==========
    from app.tools.faq_tools import tool_search_knowledge_base
    mcp_registry.register(
        name="tool_search_knowledge_base",
        func=tool_search_knowledge_base,
        description="检索知识库回答常见问题",
        category="faq",
        agents=["faq_agent"],
    )

    # 配置 MCP Client
    configure_mcp_client()

    logger.info(f"MCP 工具注册完成: {mcp_registry.stats()}")
