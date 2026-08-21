"""MCP 调用上下文管理

使用 contextvars 在异步调用链中传递 session_id 和 user_id，
使 MCP 工具调用时无需显式传参。
"""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from typing import Optional

_session_var: ContextVar[str] = ContextVar("mcp_session_id", default="")
_user_var: ContextVar[str] = ContextVar("mcp_user_id", default="")


def set_current_session(session_id: str, user_id: str) -> None:
    """设置当前调用的 session_id 和 user_id"""
    _session_var.set(session_id)
    _user_var.set(user_id)


def get_current_session() -> tuple[str, str]:
    """获取当前调用的 session_id 和 user_id"""
    return _session_var.get(), _user_var.get()


@contextmanager
def mcp_context(session_id: str, user_id: str):
    """上下文管理器：临时设置 session 和 user

    使用方式:
        with mcp_context("SESS-123", "USR-001"):
            await agent.ainvoke(state)
    """
    token_s = _session_var.set(session_id)
    token_u = _user_var.set(user_id)
    try:
        yield
    finally:
        _session_var.reset(token_s)
        _user_var.reset(token_u)
