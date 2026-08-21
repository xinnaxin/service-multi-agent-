"""OpenTelemetry 全链路追踪核心模块

架构:
- 应用启动时调用 setup_tracing() 初始化 TracerProvider
- 通过 OTLP (gRPC/HTTP) 导出到 Jaeger
- 优雅降级：未安装 opentelemetry 时所有 API 静默返回 no-op

Span 层级:
    chat.request (root)
    ├── guardrail.L1_input_check
    ├── agent.supervisor (意图路由)
    │   └── llm.invoke (model, tokens)
    ├── agent.<name> (子 Agent 处理)
    │   ├── llm.invoke
    │   └── tool.<name>
    └── guardrail.L3_output_check
"""
from __future__ import annotations

import logging
import functools
import time
from contextlib import contextmanager
from typing import Any, Callable, Optional

logger = logging.getLogger(__name__)

# 尝试导入 OpenTelemetry SDK（缺失时降级为 no-op）
try:
    from opentelemetry import trace
    from opentelemetry.sdk.resources import Resource, SERVICE_NAME
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.trace import Span, SpanKind, Status, StatusCode
    _OTEL_AVAILABLE = True
except ImportError:
    _OTEL_AVAILABLE = False
    logger.warning("opentelemetry 未安装，追踪功能降级为 no-op")

# 全局 Tracer 实例（不可用时为 None）
tracer: Optional[Any] = None
_initialized: bool = False


def setup_tracing(
    service_name: str = "service-agent",
    otlp_endpoint: Optional[str] = None,
    enabled: bool = True,
) -> bool:
    """初始化 OpenTelemetry TracerProvider

    Args:
        service_name: 服务名称（在 Jaeger 中显示的服务标识）
        otlp_endpoint: OTLP HTTP 端点（如 http://localhost:4318/v1/traces）
        enabled: 是否启用追踪

    Returns:
        True 表示初始化成功并启用；False 表示降级模式
    """
    global tracer, _initialized

    if _initialized:
        return tracer is not None

    _initialized = True

    if not enabled or not _OTEL_AVAILABLE:
        logger.info("OpenTelemetry 追踪未启用（降级模式）")
        return False

    try:
        resource = Resource.create({
            SERVICE_NAME: service_name,
            "service.version": "1.0.0",
            "deployment.environment": "development",
        })

        provider = TracerProvider(resource=resource)

        # OTLP HTTP 导出器（默认连接本地 Jaeger）
        endpoint = otlp_endpoint or "http://localhost:4318/v1/traces"
        exporter = OTLPSpanExporter(endpoint=endpoint)
        processor = BatchSpanProcessor(
            exporter,
            max_queue_size=512,
            max_export_batch_size=64,
            export_timeout_millis=5000,
        )
        provider.add_span_processor(processor)
        trace.set_tracer_provider(provider)

        tracer = trace.get_tracer(__name__)
        logger.info(f"OpenTelemetry 追踪已启用 → OTLP: {endpoint}, service: {service_name}")
        return True
    except Exception as e:
        logger.warning(f"OpenTelemetry 初始化失败（降级为 no-op）: {e}")
        tracer = None
        return False


def shutdown_tracing() -> None:
    """优雅关闭追踪器（应用退出时调用）"""
    global tracer
    if not _OTEL_AVAILABLE or tracer is None:
        return
    try:
        provider = trace.get_tracer_provider()
        if hasattr(provider, "force_flush"):
            provider.force_flush(timeout_millis=5000)
        if hasattr(provider, "shutdown"):
            provider.shutdown()
        logger.info("OpenTelemetry 追踪已关闭")
    except Exception as e:
        logger.warning(f"关闭 OpenTelemetry 异常: {e}")
    finally:
        tracer = None


def get_current_span() -> Optional[Any]:
    """获取当前活跃的 Span（用于附加属性）"""
    if not _OTEL_AVAILABLE or tracer is None:
        return None
    try:
        return trace.get_current_span()
    except Exception:
        return None


def add_span_event(name: str, attributes: Optional[dict] = None) -> None:
    """向当前 Span 添加事件"""
    span = get_current_span()
    if span is not None:
        try:
            span.add_event(name, attributes=attributes or {})
        except Exception:
            pass


def record_llm_tokens(
    span: Any,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    total_tokens: int = 0,
    model: str = "",
) -> None:
    """记录 LLM Token 消耗到 Span

    Args:
        span: OpenTelemetry Span 对象
        prompt_tokens: 提示词 token 数
        completion_tokens: 生成 token 数
        total_tokens: 总 token 数
        model: 模型名称
    """
    if span is None or not _OTEL_AVAILABLE:
        return
    try:
        span.set_attribute("llm.model", model)
        span.set_attribute("llm.tokens.prompt", prompt_tokens)
        span.set_attribute("llm.tokens.completion", completion_tokens)
        span.set_attribute("llm.tokens.total", total_tokens or (prompt_tokens + completion_tokens))
    except Exception:
        pass


def _set_attrs(span: Any, attrs: dict) -> None:
    """批量设置 Span 属性"""
    if span is None or not _OTEL_AVAILABLE:
        return
    for k, v in attrs.items():
        try:
            if v is None:
                continue
            span.set_attribute(k, str(v) if not isinstance(v, (int, float, bool)) else v)
        except Exception:
            pass


def trace_agent(agent_name: str):
    """Agent 执行追踪装饰器（异步函数）

    自动创建 `agent.<name>` Span，记录：
    - agent.name
    - agent.duration_ms
    - session_id, user_id, intent（从 state 读取）
    - error（异常时）

    使用方式:
        @trace_agent("order_agent")
        async def order_agent(state): ...
    """
    def decorator(func: Callable):
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            if not _OTEL_AVAILABLE or tracer is None:
                return await func(*args, **kwargs)

            # 从 state 提取上下文（Agent 第一个参数是 state dict）
            state = args[0] if args else kwargs.get("state", {})
            session_id = state.get("session_id", "unknown") if isinstance(state, dict) else "unknown"
            user_id = state.get("user_id", "") if isinstance(state, dict) else ""
            intent = state.get("intent", "") if isinstance(state, dict) else ""

            span_name = f"agent.{agent_name}"
            with tracer.start_as_current_span(span_name, kind=SpanKind.INTERNAL) as span:
                _set_attrs(span, {
                    "agent.name": agent_name,
                    "session.id": session_id,
                    "user.id": user_id,
                    "agent.intent": intent,
                })
                t0 = time.perf_counter()
                try:
                    result = await func(*args, **kwargs)
                    duration_ms = (time.perf_counter() - t0) * 1000
                    span.set_attribute("agent.duration_ms", round(duration_ms, 2))
                    span.set_status(Status(StatusCode.OK))
                    return result
                except Exception as e:
                    duration_ms = (time.perf_counter() - t0) * 1000
                    span.set_attribute("agent.duration_ms", round(duration_ms, 2))
                    span.set_attribute("error.type", type(e).__name__)
                    span.set_attribute("error.message", str(e))
                    span.record_exception(e)
                    span.set_status(Status(StatusCode.ERROR, str(e)))
                    raise
        return wrapper
    return decorator


def trace_tool(tool_name: str):
    """工具调用追踪装饰器（异步函数）

    自动创建 `tool.<name>` Span，记录：
    - tool.name
    - tool.args (JSON 字符串)
    - tool.result_length
    - tool.duration_ms
    - tool.cached (是否命中工作记忆缓存)
    - tool.guard_blocked (是否被护栏拦截)
    """
    def decorator(func: Callable):
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            if not _OTEL_AVAILABLE or tracer is None:
                return await func(*args, **kwargs)

            span_name = f"tool.{tool_name}"
            with tracer.start_as_current_span(span_name, kind=SpanKind.CLIENT) as span:
                _set_attrs(span, {
                    "tool.name": tool_name,
                    "tool.args": str(kwargs or args)[:500],
                })
                t0 = time.perf_counter()
                try:
                    result = await func(*args, **kwargs)
                    duration_ms = (time.perf_counter() - t0) * 1000
                    span.set_attribute("tool.duration_ms", round(duration_ms, 2))
                    if isinstance(result, str):
                        span.set_attribute("tool.result_length", len(result))
                    span.set_status(Status(StatusCode.OK))
                    return result
                except Exception as e:
                    duration_ms = (time.perf_counter() - t0) * 1000
                    span.set_attribute("tool.duration_ms", round(duration_ms, 2))
                    span.set_attribute("error.type", type(e).__name__)
                    span.record_exception(e)
                    span.set_status(Status(StatusCode.ERROR, str(e)))
                    raise
        return wrapper
    return decorator


def trace_llm(operation: str = "invoke"):
    """LLM 调用追踪装饰器（异步函数）

    自动创建 `llm.<operation>` Span，记录：
    - llm.operation
    - llm.model
    - llm.tokens.prompt / llm.tokens.completion / llm.tokens.total
    - llm.duration_ms

    装饰的函数应返回 LangChain AIMessage（含 usage_metadata）
    """
    def decorator(func: Callable):
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            if not _OTEL_AVAILABLE or tracer is None:
                return await func(*args, **kwargs)

            span_name = f"llm.{operation}"
            with tracer.start_as_current_span(span_name, kind=SpanKind.CLIENT) as span:
                t0 = time.perf_counter()
                try:
                    result = await func(*args, **kwargs)
                    duration_ms = (time.perf_counter() - t0) * 1000
                    span.set_attribute("llm.duration_ms", round(duration_ms, 2))

                    # 提取 Token 使用情况（LangChain AIMessage.usage_metadata）
                    usage = getattr(result, "usage_metadata", None)
                    if usage:
                        record_llm_tokens(
                            span,
                            prompt_tokens=usage.get("input_tokens", 0),
                            completion_tokens=usage.get("output_tokens", 0),
                            total_tokens=usage.get("total_tokens", 0),
                            model=str(getattr(result, "response_metadata", {}).get("model", "")),
                        )
                    else:
                        # 兼容 OpenAI 原生响应
                        usage = getattr(result, "usage", None)
                        if usage:
                            record_llm_tokens(
                                span,
                                prompt_tokens=getattr(usage, "prompt_tokens", 0),
                                completion_tokens=getattr(usage, "completion_tokens", 0),
                                total_tokens=getattr(usage, "total_tokens", 0),
                            )
                    span.set_status(Status(StatusCode.OK))
                    return result
                except Exception as e:
                    duration_ms = (time.perf_counter() - t0) * 1000
                    span.set_attribute("llm.duration_ms", round(duration_ms, 2))
                    span.set_attribute("error.type", type(e).__name__)
                    span.record_exception(e)
                    span.set_status(Status(StatusCode.ERROR, str(e)))
                    raise
        return wrapper
    return decorator


@contextmanager
def create_span(name: str, kind: Optional[Any] = None, attributes: Optional[dict] = None):
    """上下文管理器：创建任意 Span

    使用方式:
        with create_span("guardrail.L1_input_check", attributes={"session.id": sid}):
            ...
    """
    if not _OTEL_AVAILABLE or tracer is None:
        yield None
        return
    with tracer.start_as_current_span(name, kind=kind or SpanKind.INTERNAL) as span:
        if attributes:
            _set_attrs(span, attributes)
        yield span
