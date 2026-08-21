"""Tool Calling 层 - 商品查询工具"""
from langchain_core.tools import tool
from app.services.product_service import (
    query_product_by_id,
    query_products,
    query_categories,
)


@tool
async def tool_query_product(product_id: str) -> str:
    """查询指定商品的详细信息，包括名称、价格、分类、尺码、颜色、库存等。

    Args:
        product_id: 商品ID，格式如 PRD-001

    Returns:
        商品详细信息字符串
    """
    product = await query_product_by_id(product_id)
    if not product:
        return f"未找到商品 {product_id}，请确认商品编号是否正确。"
    return (
        f"商品编号: {product.product_id}\n"
        f"商品名称: {product.product_name}\n"
        f"分类: {product.category}\n"
        f"售价: ¥{product.price}\n"
        f"尺码: {product.size}\n"
        f"颜色: {product.color}\n"
        f"库存: {product.stock}件\n"
        f"描述: {product.description}"
    )


@tool
async def tool_query_products(category: str = "") -> str:
    """查询在售商品列表，可按分类筛选。用户询问「有什么商品」、「在售商品」等时使用。

    Args:
        category: 可选，商品分类名称，如 上衣、裤装、裙装、外套、鞋靴、配饰。留空则返回全部分类。

    Returns:
        商品列表字符串
    """
    products = await query_products(category=category if category else None)
    if not products:
        return "暂无在售商品。"
    lines = [f"在售商品列表（共{len(products)}款）:" if not category else f"【{category}】分类商品（共{len(products)}款）:"]
    for p in products:
        lines.append(f"  [{p.product_id}] {p.product_name} | ¥{p.price} | 库存{p.stock}件")
    return "\n".join(lines)


@tool
async def tool_query_categories() -> str:
    """查询所有商品分类。用户询问「有哪些分类」时使用。

    Returns:
        分类列表字符串
    """
    categories = await query_categories()
    if not categories:
        return "暂无商品分类。"
    return "商品分类: " + "、".join(categories)