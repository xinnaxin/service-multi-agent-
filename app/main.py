"""FastAPI 主服务 - Multi-Agent 智能电商客服系统 API

提供以下接口:
- POST /chat: 对话接口
- GET /health: 健康检查
- POST /rag/query: RAG 查询
- POST /rag/documents: 添加知识文档
- GET /session/{session_id}: 获取会话信息
- DELETE /session/{session_id}: 清除会话
"""
import logging
import uuid
from contextlib import asynccontextmanager
from typing import Optional
from datetime import datetime

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from app.config import settings
from app.models.schemas import (
    ChatRequest,
    ChatResponse,
    Message,
    RAGQueryRequest,
    RAGQueryResponse,
    RAGDocument,
    HealthResponse,
    AgentState,
    RefundRequest,
    RefundApprovalRequest,
    RefundInfo,
    OrderInfo,
    ProductInfo,
    LoginRequest,
    LoginResponse,
    CartUpdateRequest,
    CartDeleteRequest,
    FlashInitRequest,
    FlashDeductRequest,
    FlashDeductResponse,
    ProductSearchRequest,
    SearchResultItem,
    RecommendRequest,
    ProductIndexRequest,
    RefundStatus,
)
from app.workflow.graph import agent_graph
from app.rag.pipeline import RAGPipeline
from app.memory.redis_memory import RedisMemory
from app.services.order_service import (
    query_order_by_id,
    query_orders_by_user,
    query_order_tracking,
    query_payment_status,
)
from app.services.refund_service import (
    create_refund,
    query_refund_status,
    query_refunds_by_user,
)
from app.services.user_service import (
    authenticate_user,
    authenticate_admin,
)
from app.services.product_service import (
    query_product_by_id,
    query_products,
    query_categories,
    get_hot_products,
)
from app.services.redis_cache import redis_cache
from app.services.product_embedding_service import product_embedding
from app.database.connection import init_db, close_db
from app.guardrails import (
    input_guard,
    output_guard,
    rate_limiter,
    GuardrailResult,
)
from app.services.refund_service import query_pending_approvals, update_refund_status
from app.memory.working_memory import working_memory
from app.memory.long_term_memory import long_term_memory
from app.observability import setup_tracing, shutdown_tracing, create_span
from app.mcp import create_mcp_router
from app.tools.register_mcp import register_all_tools

# 日志配置
logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

# 全局实例
rag_pipeline: Optional[RAGPipeline] = None
redis_memory: Optional[RedisMemory] = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    global rag_pipeline, redis_memory

    logger.info("正在启动 Multi-Agent 智能电商客服系统...")

    # ======== 初始化 OpenTelemetry 追踪 ========
    # 从环境变量读取配置，OTLP 端点默认连接本地 Jaeger
    otlp_endpoint = getattr(settings, "otlp_endpoint", "") or "http://localhost:4318/v1/traces"
    tracing_enabled = getattr(settings, "tracing_enabled", True)
    setup_tracing(
        service_name="service-agent",
        otlp_endpoint=otlp_endpoint,
        enabled=tracing_enabled,
    )

    # ======== 注册 MCP 工具 ========
    # 所有现有工具通过 MCP Registry 统一注册，支持跨 Agent 复用、热更新、远程部署
    register_all_tools()

    # 初始化 RAG Pipeline（仅在配置了 API Key 时初始化）
    if settings.openai_api_key and settings.openai_api_key != "your-api-key-here":
        try:
            import asyncio
            rag_pipeline = RAGPipeline()
            await asyncio.wait_for(rag_pipeline.initialize(), timeout=30.0)
            logger.info("RAG Pipeline 初始化完成")
        except asyncio.TimeoutError:
            logger.warning("RAG Pipeline 初始化超时（将使用降级模式）")
        except Exception as e:
            logger.warning(f"RAG Pipeline 初始化失败（将使用降级模式）: {e}")
    else:
        logger.info("未配置 OpenAI API Key，跳过 RAG Pipeline 初始化")

    # 初始化 Redis Memory
    try:
        redis_memory = RedisMemory()
        await redis_memory.initialize()
    except Exception as e:
        logger.warning(f"Redis Memory 初始化失败（将使用无状态模式）: {e}")

    # 初始化 MySQL 数据库连接
    try:
        await init_db()
        logger.info("MySQL 数据库连接已建立")
    except Exception as e:
        logger.warning(f"MySQL 初始化失败（业务接口将不可用）: {e}")

    # 初始化 Redis 缓存服务
    try:
        await redis_cache.initialize()
        logger.info("Redis 缓存服务已初始化")
    except Exception as e:
        logger.warning(f"Redis 缓存服务初始化失败: {e}")

    # 初始化 Milvus 商品嵌入服务（仅在配置为 milvus 时）
    if settings.vector_store_type == "milvus":
        try:
            await product_embedding.initialize()
            logger.info("Milvus 商品嵌入服务已初始化")
        except Exception as e:
            logger.warning(f"Milvus 商品嵌入服务初始化失败: {e}")

    # 初始化长期记忆用户画像服务（Milvus）
    try:
        await long_term_memory.initialize()
        logger.info("长期记忆用户画像服务已初始化")
    except Exception as e:
        logger.warning(f"长期记忆初始化失败（降级为纯 Redis 模式）: {e}")

    logger.info("系统启动完成")
    yield

    # 关闭资源
    if redis_memory:
        await redis_memory.close()
    await redis_cache.close()
    product_embedding.close()
    long_term_memory.close()
    await close_db()
    # 关闭 OpenTelemetry 追踪（刷新缓冲的 Span）
    shutdown_tracing()
    logger.info("系统已关闭")


# 创建 FastAPI 应用
app = FastAPI(
    title="Multi-Agent 智能电商客服系统",
    description="基于 LangGraph + RAG + LLM 的 Multi-Agent 智能电商客服系统",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS 中间件
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 挂载 MCP Server 路由（工具独立微服务接口）
app.include_router(create_mcp_router(prefix="/mcp"))


# ==================== 对话接口 ====================

@app.post("/auth/login", response_model=LoginResponse)
async def login(request: LoginRequest):
    """用户/管理员登录认证（user_id + 密码）

    登录成功后由后端生成 session_id 并返回。
    普通用户使用固定 session_id（基于 user_id），确保历史对话持久化。
    """
    try:
        # 统一走密码校验
        if request.role == "admin":
            user = await authenticate_admin(request.user_id, request.password)
        else:
            user = await authenticate_user(request.user_id, request.password)

        if user is None:
            return LoginResponse(
                user_id=request.user_id,
                username="",
                role=request.role,
                success=False,
                session_id="",
            )

        # === 关键修改：使用固定 session_id ===
        # 普通用户使用 user_id 作为 session_id 的一部分，确保历史持久化
        # 格式: SESS-{user_id}（固定，不随登录时间变化）
        # 管理员使用时间戳生成新会话
        if request.role == "admin":
            import time as _time
            session_id = f"SESS-{int(_time.time() * 1000)}-{request.user_id}"
        else:
            # 用户固定 session_id，确保跨登录历史持久化
            session_id = f"SESS-{request.user_id}"

        return LoginResponse(
            user_id=user["user_id"],
            username=user["username"],
            role=user["role"],
            success=True,
            session_id=session_id,
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"登录认证异常: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"认证失败: {str(e)}")


@app.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """智能客服对话接口（接入三层安全护栏）

    流程：
    L1 输入层 -> L2 执行层（Agent内部工具调用） -> L3 输出层
    """
    try:
        session_id = request.session_id
        user_id = request.user_id
        user_message = request.message

        # 创建 root span 追踪整个请求
        from opentelemetry.trace import SpanKind, Status, StatusCode
        from app.observability import tracer

        with create_span(
            "chat.request",
            kind=SpanKind.SERVER,
            attributes={
                "session.id": session_id,
                "user.id": user_id,
                "chat.message_length": len(user_message),
            },
        ) as root_span:
            # ======== FAQ 快速命中（跳过 LLM，<100ms 响应） ========
            # 前端 FAQ 卡片点击会以 __faq_cache__<问题> 格式发起请求，直接从内置知识库返回答案
            if user_message.startswith("__faq_cache__"):
                from app.tools.faq_tools import _search_builtin_knowledge
                real_query = user_message[len("__faq_cache__"):]
                answer = _search_builtin_knowledge(real_query)
                # 保存到会话历史 + 用户级历史（跨会话持久化）
                if redis_memory and redis_memory.is_connected:
                    user_msg = Message(role="user", content=real_query)
                    assistant_msg = Message(role="assistant", content=answer)
                    await redis_memory.add_message(session_id, user_msg)
                    await redis_memory.add_message(session_id, assistant_msg)
                    # 同时追加到用户级历史（持久化）
                    if user_id:
                        await redis_memory.append_user_message(user_id, user_msg)
                        await redis_memory.append_user_message(user_id, assistant_msg)
                if root_span is not None:
                    root_span.set_attribute("chat.fast_path", "faq_cache")
                    root_span.set_attribute("chat.agent", "faq_fast_path")
                return ChatResponse(
                    session_id=session_id,
                    response=answer,
                    intent="faq",
                    agent="faq_fast_path",
                )

            # ======== L0 速率限制 ========
            with create_span("guardrail.L0_rate_limit") as l0_span:
                rl = rate_limiter.check(session_id)
                if not rl.passed:
                    return ChatResponse(
                        session_id=session_id,
                        response=f"⚠️ {rl.reason}",
                        intent="guard_blocked",
                        agent="rate_limiter",
                    )

            # ======== L1 输入层护栏 ========
            with create_span("guardrail.L1_input_check") as l1_span:
                input_check: GuardrailResult = await input_guard.check(
                    user_input=user_message,
                    session_id=session_id,
                    user_id=user_id,
                    enable_llm_check=False,
                )
                if not input_check.passed:
                    logger.warning(
                        f"[L1拦截] session={session_id}, type={input_check.meta.get('type')}, "
                        f"reason={input_check.reason}"
                    )
                    return ChatResponse(
                        session_id=session_id,
                        response=f"⚠️ {input_check.reason}",
                        intent="guard_blocked",
                        agent="input_guard",
                    )
                # 使用脱敏后的内容
                effective_message = input_check.sanitized_content or user_message

            # 构建初始状态（把 session_id / user_id 透传给子 Agent 用于 L2 越权校验）
            initial_state: AgentState = {
                "user_input": effective_message,
                "intent": "",
                "messages": [],
                "result": "",
                "response": "",
                "session_id": session_id,
                "user_id": user_id,
            }

            # 加载历史对话（如果 Redis 可用）
            history = []
            user_history_exists = False
            if redis_memory and redis_memory.is_connected:
                history = await redis_memory.get_conversation_history(session_id)
                initial_state["messages"] = list(history[-10:])  # 最近10条
                # 检查用户级历史是否存在（用于判断是否首次登录）
                if user_id:
                    user_history_len = await redis_memory.get_user_history_length(user_id)
                    user_history_exists = user_history_len > 0

            # === 智能首条问候 ===
            # 只在用户历史为空（首次登录）时，对简单问候语返回欢迎消息
            # 避免重复问候：历史存在则直接走 Agent 流程
            greeting_keywords = ["你好", "您好", "hi", "hello", "在吗", "开始", "start", "测试", "test", "你", "您好吗"]
            is_simple_greeting = (
                user_message.strip() in greeting_keywords or 
                any(kw == user_message.strip().lower() for kw in greeting_keywords) or
                user_message.strip() in ["1", "。", ".", "?", "？"]
            )
            
            if not user_history_exists and is_simple_greeting:
                # 首次登录 + 简单问候语 → 返回欢迎消息
                greeting_text = "您好！我是灵犀客服，可以帮您查询订单、申请退款、了解政策。请问有什么可以帮您的？"
                
                greeting_msg = Message(role="assistant", content=greeting_text)
                if redis_memory and redis_memory.is_connected:
                    await redis_memory.add_message(session_id, greeting_msg)
                    if user_id:
                        await redis_memory.append_user_message(user_id, greeting_msg)
                
                if root_span is not None:
                    root_span.set_attribute("chat.intent", "greeting")
                    root_span.set_attribute("chat.agent", "system_greeting")
                    root_span.set_status(Status(StatusCode.OK))
                
                logger.info(f"[首条问候] session={session_id}, user={user_id}")
                return ChatResponse(
                    session_id=session_id,
                    response=greeting_text,
                    intent="faq",
                    agent="system_greeting",
                )

            # 执行 Agent 工作流（L2 执行层在各子 Agent 的工具调用处）
            result = await agent_graph.ainvoke(initial_state)

            # ======== L3 输出层护栏 ========
            with create_span("guardrail.L3_output_check") as l3_span:
                response_raw = result.get("response", "") or ""
                output_check: GuardrailResult = output_guard.check(
                    response_text=response_raw,
                    retrieval_context=None,  # 统一网关暂不持有 retrieval_context，下游 Agent 可自校验
                )
                response_text = output_check.sanitized_content or response_raw
                if not output_check.passed:
                    logger.warning(f"[L3拦截] session={session_id}, reason={output_check.reason}")
                    response_text = f"⚠️ {output_check.reason}"

            # 保存对话历史（会话级 + 用户级持久化）
            if redis_memory and redis_memory.is_connected:
                user_msg = Message(role="user", content=user_message)
                assistant_msg = Message(role="assistant", content=response_text)
                # 会话级历史（短期，7天TTL）
                await redis_memory.add_message(session_id, user_msg)
                await redis_memory.add_message(session_id, assistant_msg)
                # 用户级历史（持久化，30天TTL）
                if user_id:
                    await redis_memory.append_user_message(user_id, user_msg)
                    await redis_memory.append_user_message(user_id, assistant_msg)

            # 在 root span 记录最终结果
            if root_span is not None:
                root_span.set_attribute("chat.intent", result.get("intent", "unknown"))
                root_span.set_attribute("chat.agent", result.get("result", "unknown"))
                root_span.set_attribute("chat.response_length", len(response_text))
                root_span.set_status(Status(StatusCode.OK))

            return ChatResponse(
                session_id=session_id,
                response=response_text or "抱歉，系统处理异常，请稍后重试。",
                intent=result.get("intent", "unknown"),
                agent=result.get("result", "unknown"),
            )

    except Exception as e:
        logger.error(f"对话处理异常: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"对话处理失败: {str(e)}")


@app.post("/chat/stream")
async def chat_stream(request: ChatRequest):
    """智能客服流式对话接口（SSE）接入三层安全护栏

    流式返回处理过程：intent -> agent -> response
    """
    session_id = request.session_id
    user_id = request.user_id
    user_message = request.message

    async def event_generator():
        import json
        try:
            # L0 速率限制
            rl = rate_limiter.check(session_id)
            if not rl.passed:
                yield f"data: {json.dumps({'type': 'error', 'content': rl.reason}, ensure_ascii=False)}\n\n"
                return

            # L1 输入层护栏
            input_check = await input_guard.check(
                user_input=user_message,
                session_id=session_id,
                user_id=user_id,
                enable_llm_check=False,
            )
            if not input_check.passed:
                yield f"data: {json.dumps({'type': 'error', 'content': input_check.reason}, ensure_ascii=False)}\n\n"
                return
            effective_message = input_check.sanitized_content or user_message

            # 加载历史
            messages_list = []
            if redis_memory and redis_memory.is_connected:
                history = await redis_memory.get_conversation_history(session_id)
                messages_list = list(history[-10:])

            initial_state: AgentState = {
                "user_input": effective_message,
                "intent": "",
                "messages": messages_list,
                "result": "",
                "response": "",
                "session_id": session_id,
                "user_id": user_id,
            }

            # 阶段1: 发送意图分析中
            yield f"data: {json.dumps({'type': 'status', 'content': '正在分析意图...'}, ensure_ascii=False)}\n\n"

            # 执行 Agent 工作流（L2 在子 Agent 内部）
            result = await agent_graph.ainvoke(initial_state)

            # 阶段2: 发送意图和 Agent 信息
            yield f"data: {json.dumps({'type': 'intent', 'intent': result.get('intent', ''), 'agent': result.get('result', '')}, ensure_ascii=False)}\n\n"

            # L3 输出层护栏
            response_raw = result.get("response", "") or ""
            output_check = output_guard.check(response_text=response_raw)
            response_text = output_check.sanitized_content or response_raw
            if not output_check.passed:
                response_text = f"⚠️ {output_check.reason}"

            # 阶段3: 流式发送响应内容
            chunk_size = 20  # 每块字符数
            for i in range(0, len(response_text), chunk_size):
                chunk = response_text[i:i + chunk_size]
                yield f"data: {json.dumps({'type': 'content', 'content': chunk}, ensure_ascii=False)}\n\n"

            # 保存历史
            if redis_memory and redis_memory.is_connected:
                await redis_memory.add_message(session_id, Message(role="user", content=user_message))
                await redis_memory.add_message(session_id, Message(role="assistant", content=response_text))

            yield f"data: {json.dumps({'type': 'done'}, ensure_ascii=False)}\n\n"

        except Exception as e:
            logger.error(f"流式对话异常: {e}", exc_info=True)
            yield f"data: {json.dumps({'type': 'error', 'content': str(e)}, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# ==================== 健康检查 ====================

@app.get("/health", response_model=HealthResponse)
async def health_check():
    """系统健康检查"""
    return HealthResponse(status="ok", version="1.0.0")


# ==================== RAG 接口 ====================

@app.post("/rag/query", response_model=RAGQueryResponse)
async def rag_query(request: RAGQueryRequest):
    """RAG 知识库查询"""
    try:
        if not rag_pipeline:
            raise HTTPException(status_code=503, detail="RAG Pipeline 未初始化")

        result = await rag_pipeline.query(request.query, request.top_k)

        return RAGQueryResponse(
            query=request.query,
            documents=[
                RAGDocument(
                    content=doc["content"],
                    metadata=doc["metadata"],
                    source=doc["metadata"].get("source"),
                )
                for doc in result["documents"]
            ],
            answer=result.get("answer"),
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"RAG 查询异常: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"RAG 查询失败: {str(e)}")


@app.post("/rag/documents")
async def add_document(content: str, source: str = "api"):
    """添加知识文档到 RAG 知识库"""
    try:
        if not rag_pipeline:
            await rag_pipeline.initialize() if rag_pipeline is None else None
            if not rag_pipeline:
                raise HTTPException(status_code=503, detail="RAG Pipeline 未初始化")

        ids = await rag_pipeline.add_document(content, {"source": source})
        return {"status": "success", "chunk_ids": ids, "chunk_count": len(ids)}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"添加文档异常: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"添加文档失败: {str(e)}")


# ==================== 会话管理接口 ====================

@app.get("/session/{session_id}")
async def get_session(session_id: str, user_id: str = None, include_user_history: bool = True):
    """获取会话信息（对话历史）
    
    Args:
        session_id: 会话ID
        user_id: 用户ID，如果提供则加载用户级持久化历史
        include_user_history: 是否包含用户级历史（默认True）
    """
    if not redis_memory or not redis_memory.is_connected:
        return {"session_id": session_id, "messages": [], "note": "Redis 不可用，无历史记录"}

    # 获取会话级历史（最近消息）
    session_history = await redis_memory.get_conversation_history(session_id)
    
    # 如果提供了 user_id 且需要包含用户历史，则加载用户级历史
    if user_id and include_user_history:
        user_history = await redis_memory.get_user_history(user_id, limit=100)
        # 合并历史：用户历史 + 会话历史（去重，按时间排序）
        # 优先使用用户历史（它是完整的持久化记录）
        if user_history:
            # 如果用户历史中有记录，直接使用用户历史（更完整）
            combined = user_history
        else:
            combined = session_history
    else:
        combined = session_history

    return {
        "session_id": session_id,
        "messages": [m.model_dump() for m in combined],
        "message_count": len(combined),
        "user_history_count": await redis_memory.get_user_history_length(user_id) if user_id else 0,
    }


@app.delete("/session/{session_id}")
async def clear_session(session_id: str, user_id: str = None):
    """清除会话
    
    如果提供了 user_id，同时清除用户级持久化历史
    """
    if redis_memory and redis_memory.is_connected:
        await redis_memory.clear_history(session_id)
        if user_id:
            await redis_memory.clear_user_history(user_id)
            return {"status": "success", "message": f"会话 {session_id} 和用户 {user_id} 的历史已清除"}
        return {"status": "success", "message": f"会话 {session_id} 已清除"}
    return {"status": "skipped", "message": "Redis 不可用"}


@app.get("/user/{user_id}/history")
async def get_user_history(user_id: str, limit: int = 100):
    """获取用户的完整对话历史（跨会话持久化）
    
    供前端加载用户历史对话使用
    """
    if not redis_memory or not redis_memory.is_connected:
        return {"user_id": user_id, "messages": [], "note": "Redis 不可用"}
    
    history = await redis_memory.get_user_history(user_id, limit=limit)
    return {
        "user_id": user_id,
        "messages": [m.model_dump() for m in history],
        "message_count": len(history),
        "total_count": await redis_memory.get_user_history_length(user_id),
    }


# ==================== 订单查询接口（直接 API） ====================

@app.get("/order/{order_id}", response_model=Optional[OrderInfo])
async def get_order(order_id: str):
    """查询订单详情"""
    order = await query_order_by_id(order_id)
    if not order:
        raise HTTPException(status_code=404, detail=f"订单 {order_id} 不存在")
    return order


@app.get("/orders/user/{user_id}")
async def get_user_orders(user_id: str):
    """查询用户所有订单"""
    orders = await query_orders_by_user(user_id)
    return {"user_id": user_id, "orders": orders, "count": len(orders)}


@app.get("/order/{order_id}/tracking")
async def get_order_tracking(order_id: str):
    """查询订单物流"""
    tracking = await query_order_tracking(order_id)
    if not tracking:
        raise HTTPException(status_code=404, detail=f"订单 {order_id} 暂无物流信息")
    return tracking


@app.get("/order/{order_id}/payment")
async def get_order_payment(order_id: str):
    """查询订单支付状态"""
    payment = await query_payment_status(order_id)
    if not payment:
        raise HTTPException(status_code=404, detail=f"订单 {order_id} 支付信息不存在")
    return payment


# ==================== 退款接口（直接 API） ====================

@app.post("/refund", response_model=RefundInfo)
async def create_refund_api(request: RefundRequest):
    """创建退款申请"""
    order = await query_order_by_id(request.order_id)
    if not order:
        raise HTTPException(status_code=404, detail=f"订单 {request.order_id} 不存在")
    refund = await create_refund(request.order_id, request.user_id, request.reason, order.amount)
    return refund


@app.get("/refund/{refund_id}")
async def get_refund(refund_id: str):
    """查询退款状态"""
    refund = await query_refund_status(refund_id)
    if not refund:
        raise HTTPException(status_code=404, detail=f"退款单 {refund_id} 不存在")
    return refund


@app.get("/refunds/user/{user_id}")
async def get_user_refunds(user_id: str):
    """查询用户所有退款记录"""
    refunds = await query_refunds_by_user(user_id)
    return {"user_id": user_id, "refunds": refunds, "count": len(refunds)}


# ==================== HITL 人工审核接口 ====================

@app.get("/hitl/refunds/pending")
async def get_pending_refund_approvals(limit: int = 50):
    """HITL 待审列表：返回所有等待人工审核的大额退款申请"""
    try:
        pending_list = await query_pending_approvals(limit=limit)
        return {
            "status": "success",
            "hitl_threshold": settings.hitl_refund_threshold,
            "pending_count": len(pending_list),
            "approvals": [r.model_dump() for r in pending_list],
        }
    except Exception as e:
        logger.error(f"查询HITL待审列表异常: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}")


@app.post("/hitl/refunds/approve")
async def approve_refund(request: RefundApprovalRequest):
    """HITL 人工审核：批准/拒绝大额退款

    approved=True  -> 状态改为 approved（后续由财务完成打款）
    approved=False -> 状态改为 rejected（附带拒绝原因）
    """
    try:
        current_refund = await query_refund_status(request.refund_id)
        if not current_refund:
            raise HTTPException(status_code=404, detail=f"退款单 {request.refund_id} 不存在")

        if current_refund.status != RefundStatus.PENDING_APPROVAL.value:
            # 只有 pending_approval 状态的单能被审核
            return {
                "status": "skipped",
                "message": f"该退款单当前状态为 {current_refund.status}，无需人工审核",
                "refund": current_refund.model_dump(),
            }

        new_status = (
            RefundStatus.APPROVED.value if request.approved else RefundStatus.REJECTED.value
        )
        updated = await update_refund_status(request.refund_id, new_status)
        if not updated:
            raise HTTPException(status_code=500, detail="审核失败，数据库未更新")

        logger.info(
            f"[HITL] 人工审核完成: refund={request.refund_id}, approved={request.approved}, "
            f"remarks={request.remarks}"
        )
        return {
            "status": "success",
            "message": "审核完成" if request.approved else f"已拒绝退款：{request.remarks or '未提供原因'}",
            "refund": updated.model_dump(),
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"HITL人工审核异常: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"审核失败: {str(e)}")


# ==================== 商品查询接口 ====================

@app.get("/products", response_model=list[ProductInfo])
async def get_products(category: str = "", keyword: str = ""):
    """查询在售商品列表，支持按分类和关键词筛选"""
    return await query_products(
        category=category if category else None,
        keyword=keyword if keyword else None,
    )


@app.get("/product/{product_id}", response_model=Optional[ProductInfo])
async def get_product(product_id: str):
    """查询商品详情"""
    product = await query_product_by_id(product_id)
    if not product:
        raise HTTPException(status_code=404, detail=f"商品 {product_id} 不存在")
    return product


@app.get("/products/categories")
async def get_categories():
    """查询所有商品分类"""
    return await query_categories()


@app.get("/products/hot", response_model=list[ProductInfo])
async def get_hot_products_api(top_n: int = 10):
    """获取热门商品排行榜（基于 Redis ZSet 浏览量）"""
    return await get_hot_products(top_n)


# ==================== 购物车接口（Redis Hash） ====================

@app.get("/cart/{user_id}")
async def get_cart(user_id: str):
    """获取用户购物车"""
    cart = await redis_cache.cart_get(user_id)
    return {"user_id": user_id, "items": cart, "total_items": len(cart)}


@app.post("/cart/add")
async def cart_add(request: CartUpdateRequest):
    """添加商品到购物车"""
    result = await redis_cache.cart_add(request.user_id, request.product_id, request.quantity)
    return result


@app.put("/cart/update")
async def cart_update(request: CartUpdateRequest):
    """更新购物车商品数量"""
    result = await redis_cache.cart_update(request.user_id, request.product_id, request.quantity)
    return result


@app.delete("/cart/remove")
async def cart_remove(request: CartDeleteRequest):
    """从购物车移除商品"""
    result = await redis_cache.cart_remove(request.user_id, request.product_id)
    return result


@app.delete("/cart/{user_id}/clear")
async def cart_clear(user_id: str):
    """清空购物车"""
    result = await redis_cache.cart_clear(user_id)
    return result


# ==================== 秒杀库存接口（Redis Lua 原子操作） ====================

@app.post("/flash/init")
async def flash_init(request: FlashInitRequest):
    """初始化秒杀库存"""
    await redis_cache.flash_init_stock(request.product_id, request.stock)
    return {"status": "success", "product_id": request.product_id, "stock": request.stock}


@app.post("/flash/deduct", response_model=FlashDeductResponse)
async def flash_deduct(request: FlashDeductRequest):
    """原子扣减秒杀库存"""
    result = await redis_cache.flash_deduct_stock(request.product_id, request.quantity)
    return FlashDeductResponse(**result)


@app.get("/flash/stock/{product_id}")
async def flash_get_stock(product_id: str):
    """查询秒杀剩余库存"""
    remaining = await redis_cache.flash_get_stock(product_id)
    return {"product_id": product_id, "remaining": remaining}


# ==================== Milvus 商品语义搜索与推荐 ====================

@app.post("/products/search", response_model=list[SearchResultItem])
async def search_products(request: ProductSearchRequest):
    """拍照搜同款 - 基于商品描述的语义相似搜索"""
    try:
        results = await product_embedding.search_similar(
            query_text=request.query,
            top_k=request.top_k,
            category_filter=request.category,
            min_price=request.min_price,
            max_price=request.max_price,
        )
        return [SearchResultItem(**r) for r in results]
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=f"Milvus 服务不可用: {str(e)}")
    except Exception as e:
        logger.error(f"商品搜索异常: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"搜索失败: {str(e)}")


@app.post("/products/recommend", response_model=list[SearchResultItem])
async def recommend_products(request: RecommendRequest):
    """猜你喜欢 - 基于用户浏览/购买历史的语义推荐"""
    try:
        results = await product_embedding.recommend_you_may_like(
            viewed_product_ids=request.viewed_product_ids,
            purchased_product_ids=request.purchased_product_ids,
            top_k=request.top_k,
        )
        return [SearchResultItem(**r) for r in results]
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=f"Milvus 服务不可用: {str(e)}")
    except Exception as e:
        logger.error(f"商品推荐异常: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"推荐失败: {str(e)}")


@app.post("/products/index")
async def index_products(request: ProductIndexRequest):
    """将商品索引到 Milvus 向量库（用于语义搜索）"""
    try:
        # 获取指定商品或全部商品
        if request.product_ids:
            products = []
            for pid in request.product_ids:
                p = await query_product_by_id(pid, use_cache=False)
                if p:
                    products.append(p.model_dump())
        else:
            all_products = await query_products(use_cache=False)
            products = [p.model_dump() for p in all_products]

        if not products:
            return {"status": "success", "indexed_count": 0, "message": "没有可索引的商品"}

        count = await product_embedding.index_products(products)
        return {"status": "success", "indexed_count": count, "message": f"已索引 {count} 个商品"}
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=f"Milvus 服务不可用: {str(e)}")
    except Exception as e:
        logger.error(f"商品索引异常: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"索引失败: {str(e)}")


@app.get("/products/embedding/stats")
async def get_embedding_stats():
    """获取商品嵌入集合统计信息"""
    try:
        return product_embedding.get_stats()
    except Exception:
        return {"collection_name": "product_embeddings", "product_count": 0, "backend": "Milvus"}


# ==================== 三层记忆系统接口 ====================

@app.get("/memory/profile/{user_id}")
async def get_user_profile(user_id: str):
    """获取用户画像（长期记忆）"""
    try:
        profile = await long_term_memory.get_profile(user_id)
        context = await long_term_memory.build_profile_context(user_id)
        return {
            "user_id": user_id,
            "profile": profile or {},
            "profile_context": context,
            "milvus_connected": long_term_memory.is_connected,
        }
    except Exception as e:
        logger.error(f"获取用户画像异常: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"获取失败: {str(e)}")


@app.put("/memory/profile/{user_id}")
async def update_user_profile(user_id: str, updates: dict):
    """更新用户画像字段（长期记忆）

    可更新字段示例:
      {"vip_level": "gold", "preferred_category": "数码"}
    """
    try:
        if not updates:
            raise HTTPException(status_code=400, detail="更新内容不能为空")
        updated = await long_term_memory.update_profile(user_id, updates)
        return {
            "status": "success",
            "user_id": user_id,
            "profile": updated,
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新用户画像异常: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"更新失败: {str(e)}")


@app.get("/memory/profile/{user_id}/similar")
async def find_similar_users(user_id: str, top_k: int = 5):
    """基于用户画像向量检索相似用户（协同过滤）"""
    try:
        similar = await long_term_memory.find_similar_users(user_id, top_k=top_k)
        return {
            "user_id": user_id,
            "similar_users": similar,
            "count": len(similar),
        }
    except Exception as e:
        logger.error(f"相似用户检索异常: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"检索失败: {str(e)}")


@app.get("/memory/working/stats")
async def get_working_memory_stats():
    """获取工作记忆统计信息"""
    return working_memory.stats()


@app.post("/memory/working/clear")
async def clear_working_memory():
    """清空工作记忆缓存（调试/管理用）"""
    working_memory.clear()
    return {"status": "success", "message": "工作记忆已清空"}


# ==================== 启动入口 ====================

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host=settings.service_host,
        port=settings.service_port,
        log_level=settings.log_level,
        reload=True,
    )