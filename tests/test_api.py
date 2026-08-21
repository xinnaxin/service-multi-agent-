"""测试 FastAPI 接口"""
import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from httpx import AsyncClient, ASGITransport
from app.main import app


class TestHealthCheck:
    @pytest.mark.asyncio
    async def test_health(self):
        """测试健康检查"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/health")
            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "ok"
            assert data["version"] == "1.0.0"


class TestChatAPI:
    @pytest.mark.asyncio
    async def test_chat_endpoint(self):
        """测试对话接口"""
        mock_result = {
            "user_input": "退换货政策",
            "intent": "faq",
            "messages": [],
            "result": "faq_agent",
            "response": "您好，我们的退换货政策是7天内无理由退换货。",
        }

        with patch("app.main.agent_graph.ainvoke", new_callable=AsyncMock) as mock_graph:
            mock_graph.return_value = mock_result

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post("/chat", json={
                    "session_id": "test_001",
                    "message": "退换货政策",
                })
                assert response.status_code == 200
                data = response.json()
                assert data["session_id"] == "test_001"
                assert data["intent"] == "faq"
                assert data["agent"] == "faq_agent"
                assert len(data["response"]) > 0

    @pytest.mark.asyncio
    async def test_chat_empty_message(self):
        """测试空消息"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post("/chat", json={
                "session_id": "test_001",
                "message": "",
            })
            assert response.status_code == 422  # Validation error

    @pytest.mark.asyncio
    async def test_chat_order_intent(self):
        """测试订单意图对话"""
        mock_result = {
            "user_input": "查询ORD-001",
            "intent": "order",
            "messages": [],
            "result": "order_agent",
            "response": "您的订单 ORD-001 状态为已发货。",
        }

        with patch("app.main.agent_graph.ainvoke", new_callable=AsyncMock) as mock_graph:
            mock_graph.return_value = mock_result

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post("/chat", json={
                    "session_id": "test_002",
                    "message": "查询ORD-001",
                })
                assert response.status_code == 200
                data = response.json()
                assert data["intent"] == "order"


class TestOrderAPI:
    @pytest.mark.asyncio
    async def test_get_order(self):
        """测试查询订单详情"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/order/ORD-001")
            assert response.status_code == 200
            data = response.json()
            assert data["order_id"] == "ORD-001"
            assert "iPhone" in data["product_name"]

    @pytest.mark.asyncio
    async def test_get_order_not_found(self):
        """测试查询不存在的订单"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/order/ORD-999")
            assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_get_user_orders(self):
        """测试查询用户订单"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/orders/user/USR-001")
            assert response.status_code == 200
            data = response.json()
            assert data["user_id"] == "USR-001"
            assert data["count"] >= 2

    @pytest.mark.asyncio
    async def test_get_order_tracking(self):
        """测试查询物流"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/order/ORD-001/tracking")
            assert response.status_code == 200
            data = response.json()
            assert data["tracking_number"] == "SF1234567890"

    @pytest.mark.asyncio
    async def test_get_order_tracking_not_found(self):
        """测试查询无物流订单"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/order/ORD-003/tracking")
            assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_get_order_payment(self):
        """测试查询支付状态"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/order/ORD-001/payment")
            assert response.status_code == 200
            data = response.json()
            assert data["payment_status"] == "paid"


class TestRefundAPI:
    @pytest.mark.asyncio
    async def test_create_refund(self):
        """测试创建退款"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post("/refund", json={
                "order_id": "ORD-001",
                "reason": "商品质量问题",
                "user_id": "USR-001",
            })
            assert response.status_code == 200
            data = response.json()
            assert "REF-" in data["refund_id"]
            assert data["order_id"] == "ORD-001"
            assert data["status"] == "pending"

    @pytest.mark.asyncio
    async def test_create_refund_order_not_found(self):
        """测试对不存在的订单创建退款"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post("/refund", json={
                "order_id": "ORD-999",
                "reason": "测试",
                "user_id": "USR-001",
            })
            assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_get_refund(self):
        """测试查询退款"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/refund/REF-001")
            assert response.status_code == 200
            data = response.json()
            assert data["refund_id"] == "REF-001"

    @pytest.mark.asyncio
    async def test_get_refund_not_found(self):
        """测试查询不存在的退款"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/refund/REF-999")
            assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_get_user_refunds(self):
        """测试查询用户退款"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/refunds/user/USR-003")
            assert response.status_code == 200
            data = response.json()
            assert data["user_id"] == "USR-003"
            assert data["count"] >= 1


class TestSessionAPI:
    @pytest.mark.asyncio
    async def test_get_session(self):
        """测试获取会话"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/session/test_session")
            assert response.status_code == 200
            data = response.json()
            assert data["session_id"] == "test_session"

    @pytest.mark.asyncio
    async def test_delete_session(self):
        """测试删除会话"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.delete("/session/test_session")
            assert response.status_code == 200