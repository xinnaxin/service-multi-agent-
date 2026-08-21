"""MCP Client - 统一的工具调用入口

特性:
- 本地 in-process 调用（默认，性能无损）
- 远程 HTTP 调用（可选，连接独立部署的 MCP Server）
- 自动 OpenTelemetry 追踪
- 工作记忆缓存集成
- 超时和错误处理
"""
from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Optional

import httpx

from app.config import settings
from app.mcp.protocol import (
    ToolCallRequest,
    ToolCallResponse,
    ToolDescriptor,
    MCPError,
)
from app.mcp.registry import mcp_registry
from app.observability.tracing import (
    trace_tool,
    get_current_span,
    add_span_event,
    create_span,
)
from opentelemetry.trace import SpanKind

logger = logging.getLogger(__name__)


class MCPClient:
    """MCP 工具调用客户端

    统一入口：Agent 通过 MCPClient 调用工具，无需关心工具是本地还是远程。
    """

    _instance: Optional["MCPClient"] = None

    def __new__(cls) -> "MCPClient":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._remote_url = None
            cls._instance._http_client = None
            cls._instance._timeout = 30.0
        return cls._instance

    def configure(
        self,
        remote_url: Optional[str] = None,
        timeout: float = 30.0,
    ) -> None:
        """配置 MCP Client

        Args:
            remote_url: 远程 MCP Server URL（为空则本地调用）
            timeout: 远程调用超时（秒）
        """
        self._remote_url = remote_url
        self._timeout = timeout
        if remote_url:
            self._http_client = httpx.AsyncClient(
                base_url=remote_url,
                timeout=timeout,
            )
            logger.info(f"MCP Client 配置为远程模式: {remote_url}")
        else:
            logger.info("MCP Client 配置为本地 in-process 模式")

    async def close(self) -> None:
        """关闭资源"""
        if self._http_client:
            await self._http_client.aclose()

    async def list_tools(
        self,
        category: Optional[str] = None,
        agent: Optional[str] = None,
    ) -> list[ToolDescriptor]:
        """列出可用工具"""
        if self._remote_url:
            return await self._remote_list_tools(category, agent)
        return mcp_registry.list_tools(category=category, agent=agent)

    async def call_tool(
        self,
        name: str,
        arguments: dict[str, Any],
        session_id: str = "",
        user_id: str = "",
        agent_name: str = "",
        use_cache: bool = True,
    ) -> ToolCallResponse:
        """调用工具（自动追踪 + 缓存 + 权限校验）

        Args:
            name: 工具名称
            arguments: 工具参数
            session_id: 会话ID（用于追踪和缓存键）
            user_id: 用户ID（用于越权校验）
            agent_name: 调用方 Agent 名称
            use_cache: 是否使用工作记忆缓存

        Returns:
            ToolCallResponse
        """
        # 构造请求
        request = ToolCallRequest(
            name=name,
            arguments=arguments,
            session_id=session_id,
            user_id=user_id,
            agent_name=agent_name,
        )

        # 远程模式
        if self._remote_url:
            return await self._remote_call_tool(request)

        # 本地模式
        return await self._local_call_tool(request, use_cache=use_cache)

    async def _local_call_tool(
        self,
        request: ToolCallRequest,
        use_cache: bool = True,
    ) -> ToolCallResponse:
        """本地 in-process 调用工具"""
        import time as _time
        from app.memory.working_memory import working_memory

        name = request.name
        args = request.arguments

        # 1. 工作记忆缓存（仅查询类工具缓存）
        if use_cache:
            cached = working_memory.get_tool_result(name, args)
            if cached is not None:
                add_span_event("tool.cache_hit", {"tool.name": name})
                return ToolCallResponse(
                    success=True,
                    result=cached,
                    duration_ms=0.1,
                    cached=True,
                )

        # 2. 从注册中心获取工具
        entry = mcp_registry.get(name)
        if entry is None:
            raise MCPError.tool_not_found(name)

        # 3. Agent 权限校验
        if request.agent_name and not mcp_registry.is_authorized(name, request.agent_name):
            raise MCPError.agent_not_authorized(name, request.agent_name)

        # 4. 执行（带 OpenTelemetry 追踪 span）
        with create_span(
            f"tool.{name}",
            kind=SpanKind.CLIENT,
            attributes={
                "tool.name": name,
                "tool.args": str(args)[:500],
                "tool.agent": request.agent_name,
                "tool.session_id": request.session_id,
                "tool.cached": False,
            },
        ) as span:
            t0 = _time.perf_counter()
            try:
                func = entry.func
                result = None

                # LangChain BaseTool/StructuredTool 对象：使用 .ainvoke / .invoke
                if hasattr(func, "ainvoke") or hasattr(func, "invoke"):
                    if asyncio.iscoroutinefunction(getattr(func, "ainvoke", None)):
                        result = await func.ainvoke(args)
                    elif hasattr(func, "ainvoke"):
                        # LangChain Tool 的 ainvoke 不是 coroutine，但仍可 await
                        result = await func.ainvoke(args)
                    else:
                        result = await asyncio.to_thread(func.invoke, args)
                # 普通异步函数
                elif asyncio.iscoroutinefunction(func):
                    result = await func(**args)
                # 普通同步函数
                else:
                    result = await asyncio.to_thread(func, **args)

                duration_ms = (_time.perf_counter() - t0) * 1000
                if span is not None:
                    span.set_attribute("tool.duration_ms", round(duration_ms, 2))
                    if isinstance(result, str):
                        span.set_attribute("tool.result_length", len(result))

                result_str = str(result)

                # 5. 写入工作记忆缓存
                if use_cache:
                    working_memory.set_tool_result(name, args, result_str)

                return ToolCallResponse(
                    success=True,
                    result=result_str,
                    duration_ms=round(duration_ms, 2),
                    cached=False,
                    tool_version=entry.descriptor.version,
                )
            except MCPError:
                raise
            except Exception as e:
                duration_ms = (_time.perf_counter() - t0) * 1000
                if span is not None:
                    span.set_attribute("tool.duration_ms", round(duration_ms, 2))
                    span.set_attribute("error.type", type(e).__name__)
                    span.record_exception(e)
                logger.error(f"MCP 工具 {name} 执行失败: {e}", exc_info=True)
                return ToolCallResponse(
                    success=False,
                    error=str(e),
                    duration_ms=round(duration_ms, 2),
                    tool_version=entry.descriptor.version if entry else "",
                )

    async def _remote_call_tool(self, request: ToolCallRequest) -> ToolCallResponse:
        """远程 HTTP 调用工具（连接独立部署的 MCP Server）"""
        if not self._http_client:
            raise MCPError(-32603, "MCP Client not configured for remote mode")

        try:
            resp = await self._http_client.post(
                "/tools/call",
                json=request.model_dump(),
            )
            resp.raise_for_status()
            return ToolCallResponse.model_validate(resp.json())
        except httpx.TimeoutException:
            raise MCPError.timeout(request.name, self._timeout)
        except httpx.HTTPStatusError as e:
            raise MCPError(
                -32603,
                f"Remote MCP HTTP {e.response.status_code}: {e.response.text[:200]}",
            )
        except Exception as e:
            raise MCPError(-32603, f"Remote MCP call failed: {e}")

    async def _remote_list_tools(
        self,
        category: Optional[str],
        agent: Optional[str],
    ) -> list[ToolDescriptor]:
        """远程获取工具列表"""
        if not self._http_client:
            return mcp_registry.list_tools(category, agent)
        try:
            params = {}
            if category:
                params["category"] = category
            if agent:
                params["agent"] = agent
            resp = await self._http_client.get("/tools/list", params=params)
            resp.raise_for_status()
            data = resp.json()
            return [ToolDescriptor.model_validate(t) for t in data.get("tools", [])]
        except Exception as e:
            logger.warning(f"远程获取工具列表失败，降级为本地: {e}")
            return mcp_registry.list_tools(category, agent)


# 全局单例
mcp_client = MCPClient()


def configure_mcp_client() -> None:
    """从配置初始化 MCP Client"""
    remote_url = getattr(settings, "mcp_server_url", "") or ""
    timeout = float(getattr(settings, "mcp_timeout", 30.0))
    mcp_client.configure(
        remote_url=remote_url if remote_url else None,
        timeout=timeout,
    )
