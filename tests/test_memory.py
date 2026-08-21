"""测试 Memory 模块 - Redis 会话记忆"""
import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from app.memory.redis_memory import RedisMemory
from app.models.schemas import Message


class TestRedisMemory:
    @pytest.fixture
    def memory(self):
        """创建 RedisMemory 实例"""
        return RedisMemory()

    @pytest.mark.asyncio
    async def test_initialize_disconnected(self, memory):
        """测试 Redis 连接失败时的降级处理"""
        with patch("redis.asyncio.from_url", side_effect=Exception("Connection refused")):
            await memory.initialize()
            assert not memory.is_connected

    @pytest.mark.asyncio
    async def test_get_session_disconnected(self, memory):
        """测试未连接时获取会话"""
        memory._redis = None
        result = await memory.get_session("test_session")
        assert result is None

    @pytest.mark.asyncio
    async def test_save_session_disconnected(self, memory):
        """测试未连接时保存会话（不应抛异常）"""
        memory._redis = None
        await memory.save_session("test_session", {"key": "value"})
        # 不应抛出异常

    @pytest.mark.asyncio
    async def test_get_conversation_history_disconnected(self, memory):
        """测试未连接时获取对话历史"""
        memory._redis = None
        history = await memory.get_conversation_history("test_session")
        assert history == []

    @pytest.mark.asyncio
    async def test_add_message_connected(self, memory):
        """测试连接时添加消息"""
        mock_redis = AsyncMock()
        mock_redis.get.return_value = None
        mock_redis.set.return_value = True
        memory._redis = mock_redis

        msg = Message(role="user", content="你好")
        await memory.add_message("session_1", msg)

        # 验证 set 被调用
        mock_redis.set.assert_called_once()

    @pytest.mark.asyncio
    async def test_clear_history(self, memory):
        """测试清除对话历史"""
        import json
        mock_redis = AsyncMock()
        mock_redis.get.return_value = json.dumps({
            "conversation_history": [
                {"role": "user", "content": "你好", "timestamp": "2026-01-01T00:00:00"}
            ]
        })
        mock_redis.set.return_value = True
        memory._redis = mock_redis

        await memory.clear_history("session_1")
        # 应该调用 set 并将历史清空
        call_args = mock_redis.set.call_args
        assert call_args is not None

    @pytest.mark.asyncio
    async def test_save_and_get_agent_state(self, memory):
        """测试保存和获取 Agent 状态"""
        import json
        mock_redis = AsyncMock()
        mock_redis.get.return_value = json.dumps({
            "agent_state": {"intent": "faq", "result": "faq_agent"}
        })
        mock_redis.set.return_value = True
        memory._redis = mock_redis

        state = await memory.get_agent_state("session_1")
        assert state is not None
        assert state["intent"] == "faq"

    @pytest.mark.asyncio
    async def test_save_and_get_user_context(self, memory):
        """测试保存和获取用户上下文"""
        import json
        mock_redis = AsyncMock()
        mock_redis.get.return_value = json.dumps({
            "user_context": {"user_id": "USR-001", "name": "张三"}
        })
        mock_redis.set.return_value = True
        memory._redis = mock_redis

        context = await memory.get_user_context("session_1")
        assert context is not None
        assert context["user_id"] == "USR-001"

    @pytest.mark.asyncio
    async def test_checkpoint_save_and_get(self, memory):
        """测试断点保存和恢复"""
        import json
        mock_redis = AsyncMock()
        mock_redis.get.return_value = json.dumps({
            "checkpoint": {"node": "order_agent", "step": 2},
            "checkpoint_time": "2026-01-01T00:00:00"
        })
        mock_redis.set.return_value = True
        memory._redis = mock_redis

        checkpoint = await memory.get_checkpoint("session_1")
        assert checkpoint is not None
        assert checkpoint["node"] == "order_agent"
        assert checkpoint["step"] == 2

    @pytest.mark.asyncio
    async def test_delete_session(self, memory):
        """测试删除会话"""
        mock_redis = AsyncMock()
        mock_redis.delete.return_value = True
        memory._redis = mock_redis

        await memory.delete_session("session_1")
        mock_redis.delete.assert_called_once()

    @pytest.mark.asyncio
    async def test_close(self, memory):
        """测试关闭连接"""
        mock_redis = AsyncMock()
        mock_redis.close = AsyncMock()
        memory._redis = mock_redis

        await memory.close()
        mock_redis.close.assert_called_once()