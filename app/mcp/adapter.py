"""MCP ↔ LangChain 工具适配器

将 MCP 注册的工具适配为 LangChain Tool，使 Agent 无需修改 bind_tools 调用。

兼容性:
- 保留 LangChain BaseTool 接口
- 内部走 MCPClient 调用（统一追踪、缓存、权限校验）
- 支持异步和同步调用
"""
from __future__ import annotations

import logging
from typing import Any, Optional

from langchain_core.tools import BaseTool
from pydantic import BaseModel, Field

from app.mcp.client import mcp_client
from app.mcp.protocol import ToolDescriptor
from app.mcp.registry import mcp_registry

logger = logging.getLogger(__name__)


class _MCPToolSchema(BaseModel):
    """MCP 工具的动态参数 Schema 基类

    由于 LangChain BaseTool 需要一个 args_schema 模型，
    而不同工具的参数不同，这里用一个宽松的 schema 兼容。
    """
    args: dict[str, Any] = Field(default_factory=dict, description="工具参数")


class MCPToolAdapter(BaseTool):
    """将 MCP 工具适配为 LangChain BaseTool

    使用方式:
        lc_tool = MCPToolAdapter.from_descriptor(descriptor)
        llm_with_tools = llm.bind_tools([lc_tool])
    """
    name: str = Field(description="工具名称")
    description: str = Field(description="工具描述")
    mcp_descriptor_name: str = Field(description="底层 MCP 工具名称")
    agent_name: str = Field(default="", description="调用方 Agent 名称")
    args_schema: type = Field(default=_MCPToolSchema)

    @classmethod
    def from_descriptor(
        cls,
        descriptor: ToolDescriptor,
        agent_name: str = "",
    ) -> "MCPToolAdapter":
        """从 ToolDescriptor 创建 LangChain BaseTool

        Args:
            descriptor: MCP 工具描述符
            agent_name: 调用方 Agent 名称（用于权限校验）

        Returns:
            BaseTool 适配器
        """
        # 构造参数 schema 的描述
        params = descriptor.parameters or {}
        properties = params.get("properties", {})
        required = params.get("required", [])

        # 创建动态参数 Schema
        fields = {}
        annotations = {}
        for pname, pinfo in properties.items():
            ptype = pinfo.get("type", "string")
            py_type = str
            if ptype == "integer":
                py_type = int
            elif ptype == "number":
                py_type = float
            elif ptype == "boolean":
                py_type = bool
            default = ... if pname in required else None
            fields[pname] = (py_type, Field(default=default, description=pinfo.get("description", "")))
            annotations[pname] = py_type

        # 动态创建 Pydantic 模型（如果无参数则用空 schema）
        if fields:
            schema_cls = type(
                f"{descriptor.name}_Args",
                (BaseModel,),
                {**{k: v[1] for k, v in fields.items()}, "__annotations__": annotations},
            )
        else:
            schema_cls = _MCPToolSchema

        return cls(
            name=descriptor.name,
            description=descriptor.description,
            mcp_descriptor_name=descriptor.name,
            agent_name=agent_name,
            args_schema=schema_cls,
        )

    def _run(self, **kwargs: Any) -> str:
        """同步调用（LangChain Tool 协议）"""
        import asyncio
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                # 在已有事件循环中，使用 asyncio.to_thread
                return asyncio.run_coroutine_threadsafe(
                    self._arun(**kwargs), loop
                ).result()
        except RuntimeError:
            pass
        return asyncio.run(self._arun(**kwargs))

    async def _arun(self, **kwargs: Any) -> str:
        """异步调用（LangChain Tool 协议）"""
        from app.observability.tracing import trace_tool, get_current_span

        # 直接走 MCP Client（含追踪和缓存）
        session_id = ""
        user_id = ""
        # 尝试从 contextvar 获取上下文（可选）
        try:
            from app.mcp.context import get_current_session
            session_id, user_id = get_current_session()
        except Exception:
            pass

        response = await mcp_client.call_tool(
            name=self.mcp_descriptor_name,
            arguments=kwargs,
            session_id=session_id,
            user_id=user_id,
            agent_name=self.agent_name,
            use_cache=True,
        )
        if not response.success:
            return f"[MCP 错误] {response.error or '未知错误'}"
        return response.result


def mcp_to_langchain_tool(
    tool_name: str,
    agent_name: str = "",
) -> Optional[MCPToolAdapter]:
    """将 MCP 注册的工具转换为 LangChain BaseTool

    Args:
        tool_name: MCP 工具名称
        agent_name: 调用方 Agent 名称

    Returns:
        BaseTool 适配器；工具不存在或 Agent 无权时返回 None
    """
    entry = mcp_registry.get(tool_name)
    if entry is None:
        logger.warning(f"MCP 工具不存在: {tool_name}")
        return None
    if agent_name and not mcp_registry.is_authorized(tool_name, agent_name):
        logger.warning(f"Agent '{agent_name}' 无权调用工具 '{tool_name}'")
        return None
    return MCPToolAdapter.from_descriptor(entry.descriptor, agent_name=agent_name)


def get_agent_tools(
    agent_name: str,
    tool_names: list[str],
) -> list[BaseTool]:
    """批量获取 Agent 可用的 LangChain 工具

    Args:
        agent_name: Agent 名称
        tool_names: 工具名称列表

    Returns:
        LangChain BaseTool 列表（跳过无权限或不存在的工具）
    """
    tools: list[BaseTool] = []
    for name in tool_names:
        tool = mcp_to_langchain_tool(name, agent_name=agent_name)
        if tool is not None:
            tools.append(tool)
    logger.info(f"Agent '{agent_name}' 加载了 {len(tools)}/{len(tool_names)} 个 MCP 工具")
    return tools
