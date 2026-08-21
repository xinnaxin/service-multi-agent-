"""测试 Agent 层 - Supervisor、FAQ、Order、Refund、Human Agent"""
import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from app.models.schemas import AgentState, Message
from app.agents.supervisor_agent import supervisor_agent
from app.agents.faq_agent import faq_agent
from app.agents.order_agent import order_agent
from app.agents.refund_agent import refund_agent
from app.agents.human_agent import human_agent


def make_state(user_input: str, intent: str = "") -> AgentState:
    return AgentState(
        user_input=user_input,
        intent=intent,
        messages=[],
        result="",
        response="",
    )


# ==================== Supervisor Agent ====================

class TestSupervisorAgent:
    @pytest.mark.asyncio
    async def test_route_to_faq(self):
        """测试 FAQ 意图路由"""
        mock_response = MagicMock()
        mock_response.content = "faq_agent"

        with patch("app.agents.supervisor_agent.create_llm") as mock_llm:
            mock_llm.return_value.ainvoke = AsyncMock(return_value=mock_response)
            state = make_state("你们的退换货政策是什么？")
            result = await supervisor_agent(state)
            assert result["intent"] == "faq"
            assert result["result"] == "faq_agent"

    @pytest.mark.asyncio
    async def test_route_to_order(self):
        """测试订单意图路由"""
        mock_response = MagicMock()
        mock_response.content = "order_agent"

        with patch("app.agents.supervisor_agent.create_llm") as mock_llm:
            mock_llm.return_value.ainvoke = AsyncMock(return_value=mock_response)
            state = make_state("帮我查一下订单ORD-001的状态")
            result = await supervisor_agent(state)
            assert result["intent"] == "order"
            assert result["result"] == "order_agent"

    @pytest.mark.asyncio
    async def test_route_to_refund(self):
        """测试退款意图路由"""
        mock_response = MagicMock()
        mock_response.content = "refund_agent"

        with patch("app.agents.supervisor_agent.create_llm") as mock_llm:
            mock_llm.return_value.ainvoke = AsyncMock(return_value=mock_response)
            state = make_state("我要申请退款")
            result = await supervisor_agent(state)
            assert result["intent"] == "refund"
            assert result["result"] == "refund_agent"

    @pytest.mark.asyncio
    async def test_route_to_human(self):
        """测试人工客服意图路由"""
        mock_response = MagicMock()
        mock_response.content = "human_agent"

        with patch("app.agents.supervisor_agent.create_llm") as mock_llm:
            mock_llm.return_value.ainvoke = AsyncMock(return_value=mock_response)
            state = make_state("转人工客服")
            result = await supervisor_agent(state)
            assert result["intent"] == "human"
            assert result["result"] == "human_agent"

    @pytest.mark.asyncio
    async def test_invalid_route_fallback(self):
        """测试无效路由回退到 FAQ"""
        mock_response = MagicMock()
        mock_response.content = "invalid_agent"

        with patch("app.agents.supervisor_agent.create_llm") as mock_llm:
            mock_llm.return_value.ainvoke = AsyncMock(return_value=mock_response)
            state = make_state("你好")
            result = await supervisor_agent(state)
            assert result["result"] == "faq_agent"


# ==================== FAQ Agent ====================

class TestFAQAgent:
    @pytest.mark.asyncio
    async def test_faq_without_tool_call(self):
        """测试 FAQ Agent 无工具调用场景"""
        mock_response = MagicMock()
        mock_response.content = "您好，我们的退换货政策是..."
        mock_response.tool_calls = None

        with patch("app.agents.faq_agent.create_llm") as mock_llm:
            mock_llm.return_value.bind_tools.return_value.ainvoke = AsyncMock(return_value=mock_response)
            mock_llm.return_value.ainvoke = AsyncMock(return_value=mock_response)
            state = make_state("退换货政策")
            result = await faq_agent(state)
            assert result["response"] == "您好，我们的退换货政策是..."
            assert result["result"] == "faq_agent"


# ==================== Order Agent ====================

class TestOrderAgent:
    @pytest.mark.asyncio
    async def test_order_query(self):
        """测试订单查询"""
        mock_response = MagicMock()
        mock_response.content = "查询订单 ORD-001..."
        mock_response.tool_calls = [
            {
                "name": "tool_query_order",
                "args": {"order_id": "ORD-001"},
            }
        ]
        mock_final = MagicMock()
        mock_final.content = "您的订单 ORD-001 状态为已发货..."

        with patch("app.agents.order_agent.create_llm") as mock_llm:
            mock_llm.return_value.bind_tools.return_value.ainvoke = AsyncMock(return_value=mock_response)
            mock_llm.return_value.ainvoke = AsyncMock(return_value=mock_final)
            state = make_state("查一下ORD-001")
            result = await order_agent(state)
            assert result["response"] == "您的订单 ORD-001 状态为已发货..."
            assert result["result"] == "order_agent"

    @pytest.mark.asyncio
    async def test_order_without_tool_call(self):
        """测试订单查询无工具调用"""
        mock_response = MagicMock()
        mock_response.content = "请提供您的订单号"
        mock_response.tool_calls = None

        with patch("app.agents.order_agent.create_llm") as mock_llm:
            mock_llm.return_value.bind_tools.return_value.ainvoke = AsyncMock(return_value=mock_response)
            state = make_state("你好")
            result = await order_agent(state)
            assert result["response"] == "请提供您的订单号"


# ==================== Refund Agent ====================

class TestRefundAgent:
    @pytest.mark.asyncio
    async def test_refund_create(self):
        """测试退款创建"""
        mock_response = MagicMock()
        mock_response.content = "创建退款..."
        mock_response.tool_calls = [
            {
                "name": "tool_create_refund",
                "args": {"order_id": "ORD-001", "user_id": "USR-001", "reason": "质量问题"},
            }
        ]
        mock_final = MagicMock()
        mock_final.content = "退款申请已创建成功!"

        with patch("app.agents.refund_agent.create_llm") as mock_llm:
            mock_llm.return_value.bind_tools.return_value.ainvoke = AsyncMock(return_value=mock_response)
            mock_llm.return_value.ainvoke = AsyncMock(return_value=mock_final)
            state = make_state("我要退款ORD-001，质量问题")
            result = await refund_agent(state)
            assert result["response"] == "退款申请已创建成功!"
            assert result["result"] == "refund_agent"


# ==================== Human Agent ====================

class TestHumanAgent:
    @pytest.mark.asyncio
    async def test_human_agent(self):
        """测试人工客服转接"""
        mock_response = MagicMock()
        mock_response.content = "正在为您转接人工客服，请稍候..."

        with patch("app.agents.human_agent.create_llm") as mock_llm:
            mock_llm.return_value.ainvoke = AsyncMock(return_value=mock_response)
            state = make_state("转人工")
            result = await human_agent(state)
            assert "人工客服" in result["response"]
            assert "客服摘要" in result["response"]
            assert result["result"] == "human_agent"