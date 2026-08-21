"""测试 Tool Calling 层 - 订单和退款工具"""
import pytest
from app.tools.order_tools import (
    tool_query_order,
    tool_query_user_orders,
    tool_query_logistics,
    tool_query_payment,
)
from app.tools.refund_tools import (
    tool_create_refund,
    tool_query_refund,
    tool_query_refunds_by_order,
    tool_query_refunds_by_user,
)


class TestOrderTools:
    @pytest.mark.asyncio
    async def test_query_order_exists(self):
        """测试查询存在的订单"""
        result = await tool_query_order.ainvoke({"order_id": "ORD-001"})
        assert "ORD-001" in result
        assert "iPhone 15 Pro" in result
        assert "8999" in result

    @pytest.mark.asyncio
    async def test_query_order_not_exists(self):
        """测试查询不存在的订单"""
        result = await tool_query_order.ainvoke({"order_id": "ORD-999"})
        assert "未找到" in result

    @pytest.mark.asyncio
    async def test_query_user_orders(self):
        """测试查询用户订单"""
        result = await tool_query_user_orders.ainvoke({"user_id": "USR-001"})
        assert "USR-001" in result
        assert "ORD-001" in result
        assert "ORD-002" in result

    @pytest.mark.asyncio
    async def test_query_user_orders_empty(self):
        """测试查询无订单用户"""
        result = await tool_query_user_orders.ainvoke({"user_id": "USR-999"})
        assert "暂无订单" in result

    @pytest.mark.asyncio
    async def test_query_logistics_exists(self):
        """测试查询物流信息"""
        result = await tool_query_logistics.ainvoke({"order_id": "ORD-001"})
        assert "SF1234567890" in result
        assert "顺丰速运" in result
        assert "运输中" in result

    @pytest.mark.asyncio
    async def test_query_logistics_not_exists(self):
        """测试查询无物流订单"""
        result = await tool_query_logistics.ainvoke({"order_id": "ORD-003"})
        assert "暂无物流" in result

    @pytest.mark.asyncio
    async def test_query_payment(self):
        """测试查询支付状态"""
        result = await tool_query_payment.ainvoke({"order_id": "ORD-001"})
        assert "paid" in result
        assert "微信支付" in result


class TestRefundTools:
    @pytest.mark.asyncio
    async def test_create_refund(self):
        """测试创建退款"""
        result = await tool_create_refund.ainvoke({
            "order_id": "ORD-001",
            "user_id": "USR-001",
            "reason": "商品质量问题",
        })
        assert "退款申请已创建成功" in result
        assert "ORD-001" in result
        assert "REF-" in result

    @pytest.mark.asyncio
    async def test_create_refund_wrong_user(self):
        """测试错误用户退款"""
        result = await tool_create_refund.ainvoke({
            "order_id": "ORD-001",
            "user_id": "USR-999",
            "reason": "不想要了",
        })
        assert "失败" in result

    @pytest.mark.asyncio
    async def test_query_refund(self):
        """测试查询退款"""
        result = await tool_query_refund.ainvoke({"refund_id": "REF-001"})
        assert "REF-001" in result
        assert "ORD-005" in result

    @pytest.mark.asyncio
    async def test_query_refund_not_exists(self):
        """测试查询不存在的退款"""
        result = await tool_query_refund.ainvoke({"refund_id": "REF-999"})
        assert "未找到" in result

    @pytest.mark.asyncio
    async def test_query_refunds_by_order(self):
        """测试查询订单退款"""
        result = await tool_query_refunds_by_order.ainvoke({"order_id": "ORD-005"})
        assert "REF-001" in result

    @pytest.mark.asyncio
    async def test_query_refunds_by_user(self):
        """测试查询用户退款"""
        result = await tool_query_refunds_by_user.ainvoke({"user_id": "USR-003"})
        assert "REF-001" in result