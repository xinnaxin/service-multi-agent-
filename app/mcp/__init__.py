"""MCP (Model Context Protocol) 标准工具协议

借鉴 HuoYe24 和 bcefghj 的方案：工具独立部署为微服务，支持跨 Agent 复用和热更新。

模块结构:
- protocol: MCP 协议数据结构
- registry: 工具注册中心（运行时发现、热更新）
- server: MCP Server (HTTP 暴露 tools/list, tools/call)
- client: MCP Client (统一调用入口，带超时/重试/缓存)
- adapter: 将 MCP 工具适配为 LangChain Tool (兼容现有 Agent)
"""
from app.mcp.protocol import (
    ToolDescriptor,
    ToolCallRequest,
    ToolCallResponse,
    ToolListResponse,
    MCPError,
)
from app.mcp.registry import mcp_registry, MCPRegistry
from app.mcp.client import mcp_client, MCPClient
from app.mcp.adapter import mcp_to_langchain_tool, get_agent_tools
from app.mcp.server import create_mcp_router

__all__ = [
    "ToolDescriptor",
    "ToolCallRequest",
    "ToolCallResponse",
    "ToolListResponse",
    "MCPError",
    "mcp_registry",
    "MCPRegistry",
    "mcp_client",
    "MCPClient",
    "mcp_to_langchain_tool",
    "get_agent_tools",
    "create_mcp_router",
]
