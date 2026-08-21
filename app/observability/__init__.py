"""可观测性模块 - OpenTelemetry 全链路追踪

提供:
- Tracer 初始化（OTLP 导出至 Jaeger）
- 便捷的 Span 创建工具（同步/异步装饰器）
- LLM Token 消耗记录
- Agent / Tool / Guardrail 全链路 Span
"""
from app.observability.tracing import (
    tracer,
    setup_tracing,
    shutdown_tracing,
    trace_agent,
    trace_tool,
    trace_llm,
    record_llm_tokens,
    get_current_span,
    add_span_event,
    create_span,
)

__all__ = [
    "tracer",
    "setup_tracing",
    "shutdown_tracing",
    "trace_agent",
    "trace_tool",
    "trace_llm",
    "record_llm_tokens",
    "get_current_span",
    "add_span_event",
    "create_span",
]
