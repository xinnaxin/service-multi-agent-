"""MCP 协议数据结构

定义工具描述、调用请求/响应、错误类型。
符合 MCP JSON-RPC 2.0 规范的简化版本。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, Field


class ToolDescriptor(BaseModel):
    """MCP 工具描述符 - 工具的元信息

    对应 MCP 协议中的 tools/list 响应项。
    """
    name: str = Field(description="工具唯一名称（如 tool_query_order）")
    description: str = Field(description="工具描述（供 LLM 理解用途）")
    parameters: dict[str, Any] = Field(
        default_factory=dict,
        description="JSON Schema 描述工具参数"
    )
    category: str = Field(default="general", description="工具分类（order/refund/faq/product）")
    version: str = Field(default="1.0.0", description="工具版本（支持热更新追踪）")
    agents: list[str] = Field(
        default_factory=list,
        description="允许调用此工具的 Agent 列表（白名单）"
    )


class ToolCallRequest(BaseModel):
    """MCP 工具调用请求

    对应 MCP 协议中的 tools/call 请求。
    """
    name: str = Field(description="要调用的工具名称")
    arguments: dict[str, Any] = Field(
        default_factory=dict,
        description="工具参数（键值对）"
    )
    # 上下文信息（用于追踪和权限校验）
    session_id: str = Field(default="", description="会话ID（用于追踪）")
    user_id: str = Field(default="", description="用户ID（用于越权校验）")
    agent_name: str = Field(default="", description="调用方 Agent 名称")
    request_id: str = Field(
        default="",
        description="请求追踪ID（关联 OpenTelemetry trace）"
    )


class ToolCallResponse(BaseModel):
    """MCP 工具调用响应

    对应 MCP 协议中的 tools/call 响应。
    """
    success: bool = Field(description="是否成功")
    result: str = Field(default="", description="工具返回结果（字符串）")
    error: Optional[str] = Field(default=None, description="错误信息（失败时）")
    duration_ms: float = Field(default=0.0, description="工具执行耗时（毫秒）")
    cached: bool = Field(default=False, description="是否命中缓存")
    tool_version: str = Field(default="", description="工具版本")
    timestamp: str = Field(
        default_factory=lambda: datetime.now().isoformat(),
        description="响应时间戳"
    )


class ToolListResponse(BaseModel):
    """工具列表响应"""
    tools: list[ToolDescriptor] = Field(default_factory=list)
    total: int = Field(default=0)


class MCPError(Exception):
    """MCP 协议错误"""

    def __init__(
        self,
        code: int,
        message: str,
        data: Optional[dict] = None,
    ):
        self.code = code
        self.message = message
        self.data = data or {}
        super().__init__(f"[MCP {code}] {message}")

    @classmethod
    def tool_not_found(cls, name: str) -> "MCPError":
        return cls(-32601, f"Tool not found: {name}")

    @classmethod
    def agent_not_authorized(cls, tool: str, agent: str) -> "MCPError":
        return cls(-32602, f"Agent '{agent}' not authorized to call tool '{tool}'")

    @classmethod
    def execution_failed(cls, tool: str, reason: str) -> "MCPError":
        return cls(-32603, f"Tool execution failed: {tool} - {reason}")

    @classmethod
    def timeout(cls, tool: str, timeout_s: float) -> "MCPError":
        return cls(-32604, f"Tool timeout: {tool} exceeded {timeout_s}s")
