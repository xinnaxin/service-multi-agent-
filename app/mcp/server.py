"""MCP Server - HTTP 接口

借鉴 bcefghj 方案：工具独立部署为微服务。
MCP Server 通过 FastAPI Router 暴露标准接口：

- GET  /mcp/tools/list     列出工具
- POST /mcp/tools/call     调用工具
- GET  /mcp/health          健康检查
- GET  /mcp/stats           统计信息

可独立部署为微服务，或挂载到主应用。
"""
from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from app.mcp.client import mcp_client
from app.mcp.protocol import (
    ToolCallRequest,
    ToolCallResponse,
    ToolListResponse,
    MCPError,
)
from app.mcp.registry import mcp_registry

logger = logging.getLogger(__name__)


def create_mcp_router(prefix: str = "/mcp") -> APIRouter:
    """创建 MCP Server 路由

    Args:
        prefix: URL 前缀（默认 /mcp）

    Returns:
        FastAPI APIRouter
    """
    router = APIRouter(prefix=prefix, tags=["MCP"])

    @router.get("/health")
    async def health():
        """MCP 服务健康检查"""
        return {"status": "ok", "mode": "in-process"}

    @router.get("/tools/list", response_model=ToolListResponse)
    async def list_tools(
        category: Optional[str] = Query(None, description="按分类过滤"),
        agent: Optional[str] = Query(None, description="按 Agent 白名单过滤"),
    ):
        """列出可用工具"""
        tools = await mcp_client.list_tools(category=category, agent=agent)
        return ToolListResponse(tools=tools, total=len(tools))

    @router.post("/tools/call", response_model=ToolCallResponse)
    async def call_tool(request: ToolCallRequest):
        """调用工具"""
        try:
            response = await mcp_client.call_tool(
                name=request.name,
                arguments=request.arguments,
                session_id=request.session_id,
                user_id=request.user_id,
                agent_name=request.agent_name,
            )
            return response
        except MCPError as e:
            raise HTTPException(status_code=400, detail=e.message)
        except Exception as e:
            logger.error(f"MCP 工具调用异常: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail=str(e))

    @router.get("/stats")
    async def stats():
        """工具统计信息"""
        return mcp_registry.stats()

    return router
