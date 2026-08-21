# 灵犀客服 - Multi-Agent 智能电商客服系统

基于 LangGraph + RAG + LLM 的 Multi-Agent 智能电商客服系统，采用 FastAPI 构建后端 API，提供白色简约风格前端界面。集成三层安全护栏、Human-in-the-Loop 人工审核、OpenTelemetry 全链路追踪、MCP 标准工具协议。

## 系统架构

```
                          ┌─────────────────────────────────────────────┐
                          │           OpenTelemetry 全链路追踪            │
                          │     (Agent / Tool / LLM / Guardrail Span)    │
                          └──────────────────────┬──────────────────────┘
                                                 │
User → FastAPI → L0 限流 → L1 输入护栏 → Supervisor Agent (意图路由)
                                                 │
                    ┌────────────┬───────────────┼───────────────┬────────────┐
                    ▼            ▼               ▼               ▼            ▼
              FAQ Agent    Order Agent    Refund Agent    Human Agent   MCP 工具
              (RAG 知识库)  (订单/物流/商品) (退款/HITL)     (转人工)    Registry
                    │            │               │                            │
                    │      L2 执行层护栏 (工具白名单 + 越权拦截 + 断路器)     │
                    │            │               │                            │
                    └────────────┴───────────────┴────────────────────────────┘
                                                 │
                                          L3 输出护栏 (幻觉/PII/毒性)
                                                 │
                                            Response → User
                                                 │
                    ┌────────────────────────┴────────────────────────┐
                    │                                                  │
              三层记忆系统                                          数据存储
              ├ Working Memory (ContextVar)                    ├ MySQL (订单/用户/退款)
              ├ Redis Session (会话历史)                         ├ Redis (缓存/会话/秒杀)
              └ Long-term Memory (Milvus 用户画像)              └ Milvus (向量/RAG/商品嵌入)
```

## 核心特性

| 特性 | 说明 |
|------|------|
| **Multi-Agent 工作流** | LangGraph StateGraph 编排，Supervisor 智能路由到 FAQ/Order/Refund/Human Agent |
| **三层安全护栏** | L1 输入层（Prompt 注入/敏感词/PII）+ L2 执行层（工具白名单/越权/断路器）+ L3 输出层（幻觉/毒性） |
| **Human-in-the-Loop** | 退款金额 ≥ 500 元自动进入 `pending_approval`，管理员审批后才执行 |
| **OpenTelemetry 追踪** | Jaeger 可视化每次请求经过的 Agent、工具、LLM 调用，记录耗时与 Token 消耗 |
| **MCP 标准工具协议** | 工具通过 Registry 统一注册，支持跨 Agent 复用、权限控制、热更新、远程部署 |
| **三层记忆系统** | 工作记忆（ContextVar）+ 会话记忆（Redis 7天）+ 长期记忆（Milvus 用户画像）+ 用户历史持久化（Redis 30天跨会话） |
| **RAG 知识库** | Milvus 向量检索 + BM25 重排序，FAQ 关键词秒级命中（<100ms） |
| **密码登录** | user_id + 密码校验，后端生成 session_id，移除会话 ID 登录方式 |
| **订单状态中文化** | 14 种状态完整中文映射（待付款/已发货/运输中/已签收等） |

## 技术栈

| 层级 | 技术 |
|------|------|
| 框架 | FastAPI 0.115 + Uvicorn 0.34 |
| 工作流 | LangGraph 0.2.60 StateGraph |
| 对话模型 | DeepSeek V4 Flash |
| 意图路由 | 关键词快速路由（跳过 LLM）+ LLM 路由（max_tokens=10） |
| 嵌入模型 | 千问 text-embedding-v2 (1536 维) |
| 关系数据库 | MySQL 8.0 + SQLAlchemy 2.0 (async) |
| 向量数据库 | Milvus 2.4.8（RAG + 用户画像 + 商品嵌入） |
| 缓存 | Redis 7（会话/商品缓存/购物车/秒杀库存） |
| 链路追踪 | OpenTelemetry 1.29 + Jaeger 1.60 |
| 工具协议 | MCP (Model Context Protocol) 自研适配层 |
| 容器化 | Docker Compose |
| 前端 | 原生 HTML/CSS/JS（白色简约风格） |

## 项目结构

```
service_agent/
├── app/
│   ├── agents/                   # 智能体模块
│   │   ├── supervisor_agent.py   # 主管 Agent（意图识别 + 路由 + 关键词快速命中）
│   │   ├── faq_agent.py          # FAQ Agent（RAG + 本地关键词秒级命中）
│   │   ├── order_agent.py        # 订单 Agent（MCP 工具 + 并行执行）
│   │   ├── refund_agent.py       # 退款 Agent（HITL 大额审核触发）
│   │   └── human_agent.py        # 人工 Agent（转人工）
│   ├── database/                 # 数据库模块
│   │   ├── connection.py         # SQLAlchemy async 连接池
│   │   └── models.py             # ORM 模型
│   ├── guardrails.py             # 三层安全护栏（L1 输入/L2 执行/L3 输出）
│   ├── llm_factory.py            # LLM 工厂（对话模型 + 快速路由模型）
│   ├── mcp/                      # MCP 标准工具协议
│   │   ├── protocol.py           # MCP 协议数据结构（ToolDescriptor/Request/Response）
│   │   ├── registry.py           # 工具注册中心（元信息 + 权限 + 热更新）
│   │   ├── server.py             # MCP HTTP Server（/mcp/tools/list, /mcp/tools/call）
│   │   ├── client.py             # MCP Client（统一调用 + 追踪 + 缓存 + 超时）
│   │   ├── adapter.py            # MCP → LangChain Tool 适配器
│   │   └── context.py            # ContextVar 传递 session/user
│   ├── memory/                   # 三层记忆系统
│   │   ├── working_memory.py     # 工作记忆（ContextVar，意图缓存 + 工具结果缓存）
│   │   ├── redis_memory.py       # 会话记忆（Redis，对话历史）
│   │   └── long_term_memory.py   # 长期记忆（Milvus，用户画像 + 交互记录）
│   ├── models/
│   │   └── schemas.py            # Pydantic 请求/响应模型 + 状态中文映射
│   ├── observability/            # OpenTelemetry 全链路追踪
│   │   └── tracing.py            # Tracer + trace_agent/trace_tool/trace_llm 装饰器
│   ├── rag/                      # RAG 检索增强
│   │   ├── pipeline.py           # RAG Pipeline 编排
│   │   ├── milvus_store.py       # Milvus 向量存储
│   │   ├── embedding.py          # 千问 Embedding（DashScope 原生 API）
│   │   ├── retriever.py          # 检索器
│   │   ├── reranker.py           # BM25 重排序器
│   │   └── loader.py / splitter.py
│   ├── services/                 # 业务服务
│   │   ├── user_service.py       # 用户认证（MySQL + 内存降级 + 密码校验）
│   │   ├── order_service.py      # 订单服务
│   │   ├── refund_service.py     # 退款服务（含 HITL pending_approval）
│   │   ├── product_service.py    # 商品服务
│   │   ├── product_embedding_service.py  # 商品向量嵌入（拍照搜同款/猜你喜欢）
│   │   └── redis_cache.py        # Redis 缓存（商品/购物车/秒杀）
│   ├── tools/                    # 工具函数（注册到 MCP Registry）
│   │   ├── order_tools.py        # 订单查询工具
│   │   ├── product_tools.py      # 商品查询工具
│   │   ├── refund_tools.py       # 退款工具
│   │   ├── faq_tools.py          # FAQ 知识库工具
│   │   └── register_mcp.py       # 工具统一注册到 MCP
│   ├── workflow/
│   │   └── graph.py              # LangGraph 状态图定义
│   ├── config.py                 # 全局配置（pydantic-settings）
│   └── main.py                   # FastAPI 入口
├── frontend/                     # 前端页面（白色简约风格）
│   ├── index.html
│   ├── css/style.css
│   └── js/app.js
├── migrations/
│   └── 001_init.sql              # 数据库建表 + 预置用户/订单数据
├── tests/                        # 测试代码
│   ├── test_agents.py
│   ├── test_api.py
│   ├── test_memory.py
│   ├── test_rag.py
│   └── test_tools.py
├── docker-compose.yml            # Docker 容器编排（MySQL/Redis/Milvus/Jaeger）
├── requirements.txt              # Python 依赖
├── .env                          # 环境变量配置
└── README.md
```

## 快速开始

### 1. 环境要求

- Python 3.10+
- Docker & Docker Compose
- DeepSeek API Key（对话模型）
- 千问 DashScope API Key（Embedding 模型）

### 2. 配置环境变量

编辑 `.env` 文件：

```env
# LLM 配置（对话模型）
OPENAI_API_KEY=sk-your-deepseek-key
OPENAI_BASE_URL=https://api.deepseek.com/v1
LLM_MODEL=deepseek-v4-flash
FAST_LLM_MODEL=                   # 意图识别快速模型（为空则用 LLM_MODEL）

# Embedding 配置（向量模型）
EMBEDDING_API_KEY=sk-your-dashscope-key
EMBEDDING_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
EMBEDDING_MODEL=text-embedding-v2

# MySQL 配置
MYSQL_HOST=localhost
MYSQL_PORT=3307
MYSQL_USER=root
MYSQL_PASSWORD=root123
MYSQL_DATABASE=service_agent

# Redis 配置
REDIS_HOST=localhost
REDIS_PORT=6379

# 向量存储
VECTOR_STORE_TYPE=milvus
MILVUS_HOST=localhost
MILVUS_PORT=19531

# HITL 人工审核阈值
HITL_REFUND_THRESHOLD=500.00

# OpenTelemetry 追踪
TRACING_ENABLED=true
OTLP_ENDPOINT=http://localhost:4318/v1/traces

# MCP 配置（为空则本地 in-process 调用）
MCP_SERVER_URL=
MCP_TIMEOUT=30.0
```

### 3. 启动基础设施

```bash
# 启动 MySQL + Redis + Milvus + Jaeger
docker-compose up -d mysql redis milvus jaeger
```

MySQL 容器启动时自动执行 `migrations/001_init.sql` 建表并插入预置数据。

### 4. 安装 Python 依赖

```bash
pip install -r requirements.txt
```

### 5. 启动后端服务

```bash
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

- API 文档：http://localhost:8000/docs
- 健康检查：http://localhost:8000/health
- MCP 工具列表：http://localhost:8000/mcp/tools/list

### 6. 启动前端页面

```bash
cd frontend
python -m http.server 3000
```

浏览器访问：http://localhost:3000

### 7. 查看 Jaeger 追踪

浏览器访问：http://localhost:16686

选择 Service `service-agent` → Find Traces，可查看每次请求的完整调用链。

## 登录账号

| 角色 | 账号 | 密码 | 说明 |
|------|------|------|------|
| 管理员 | `admin` | `admin888` | 系统概览、知识库管理、HITL 退款审核、用户画像 |
| 用户 | `USR-001` | `123456` | 张三，11 笔订单 |
| 用户 | `USR-002` | `123456` | 李四，8 笔订单 |
| 用户 | `USR-003` | `123456` | 王五，7 笔订单 |

> 登录采用 user_id + 密码校验，后端生成 session_id 返回。

## API 接口

### 认证

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/auth/login` | 用户/管理员登录（user_id + 密码） |

### 智能对话

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/chat` | 智能客服对话（Multi-Agent + 三层护栏 + 追踪） |
| POST | `/chat/stream` | 流式对话（SSE） |

### 订单

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/order/{order_id}` | 查询订单详情 |
| GET | `/orders/user/{user_id}` | 查询用户所有订单 |
| GET | `/order/{order_id}/tracking` | 查询订单物流（中文状态） |
| GET | `/order/{order_id}/payment` | 查询订单支付状态 |

### 退款 & HITL 人工审核

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/refund` | 创建退款（≥500 元自动进入 pending_approval） |
| GET | `/refund/{refund_id}` | 查询退款状态 |
| GET | `/refunds/user/{user_id}` | 查询用户退款记录 |
| GET | `/hitl/refunds/pending` | 管理员：待审核退款列表 |
| POST | `/hitl/refunds/approve` | 管理员：批准/拒绝退款 |

### 商品 & 购物车 & 秒杀

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/products` | 查询在售商品（支持分类/关键词筛选） |
| GET | `/product/{product_id}` | 查询商品详情 |
| GET | `/products/categories` | 查询所有分类 |
| GET | `/products/hot` | 热门商品排行榜（Redis ZSet） |
| GET | `/cart/{user_id}` | 获取购物车 |
| POST | `/cart/add` | 添加到购物车 |
| POST | `/flash/init` | 初始化秒杀库存 |
| POST | `/flash/deduct` | 原子扣减秒杀库存 |
| GET | `/flash/stock/{product_id}` | 查询秒杀剩余库存 |

### RAG 知识库

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/rag/query` | 知识库检索查询 |
| POST | `/rag/documents` | 添加知识文档 |

### MCP 工具协议

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/mcp/tools/list` | 列出所有 MCP 工具（支持 `?agent=` 过滤） |
| POST | `/mcp/tools/call` | 直接调用 MCP 工具 |

### 会话 & 健康

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/session/{session_id}` | 获取会话历史（支持 `?user_id=` 加载用户级持久化历史） |
| DELETE | `/session/{session_id}` | 清除会话（支持 `?user_id=` 同时清除用户级历史） |
| GET | `/user/{user_id}/history` | 获取用户完整对话历史（跨会话持久化） |
| GET | `/health` | 健康检查 |

## OpenTelemetry 全链路追踪

每次请求生成完整的调用链 Span，导出到 Jaeger 可视化：

```
chat.request (根 span, 记录 session.id / user.id / response_length)
├── guardrail.L0_rate_limit        ← 限流护栏
├── guardrail.L1_input_check       ← 输入护栏（Prompt 注入/敏感词/PII）
├── agent.supervisor               ← 意图路由 Agent
│   └── llm.intent_route           ← LLM 路由（tokens, max_tokens=10）
├── agent.<name>                   ← 子 Agent（order/refund/faq/human）
│   ├── llm.intent_and_tools       ← LLM 决策调用哪个工具（tokens）
│   ├── tool.<name>                ← MCP 工具调用（duration, args, result_length）
│   └── llm.format_response        ← LLM 格式化输出（tokens）
└── guardrail.L3_output_check      ← 输出护栏（幻觉/PII 脱敏/毒性）
```

**Span 属性记录**：
- Agent：`agent.name`, `agent.duration_ms`, `session.id`, `user.id`, `agent.intent`
- LLM：`llm.model`, `llm.tokens.prompt`, `llm.tokens.completion`, `llm.tokens.total`, `llm.duration_ms`
- Tool：`tool.name`, `tool.args`, `tool.duration_ms`, `tool.result_length`, `tool.cached`
- Guardrail：护栏检查结果与拦截原因

**查看方式**：打开 http://localhost:16686 → Service 选 `service-agent` → Find Traces

## MCP 标准工具协议

工具通过 Registry 统一注册，Agent 通过 MCPClient 调用，支持：

- **跨 Agent 复用**：同一工具可绑定多个 Agent（通过 `agents` 字段控制权限）
- **热更新**：运行时动态注册/注销工具，无需重启
- **远程部署**：配置 `MCP_SERVER_URL` 后切换为 HTTP 远程调用模式
- **自动追踪**：每次工具调用自动创建 OpenTelemetry Span
- **工作记忆缓存**：查询类工具结果自动缓存，命中跳过执行

当前注册的 12 个工具：

| 分类 | 工具 | 绑定 Agent |
|------|------|-----------|
| order | tool_query_order, tool_query_user_orders, tool_query_logistics, tool_query_payment | order_agent |
| refund | tool_create_refund, tool_query_refund, tool_query_refunds_by_order, tool_query_refunds_by_user | refund_agent |
| product | tool_query_product, tool_query_products, tool_query_categories | order_agent |
| faq | tool_search_knowledge_base | faq_agent |

## 三层安全护栏

| 层级 | 位置 | 防护内容 |
|------|------|----------|
| **L0** | 请求入口 | 速率限制（60s 内最多 15 次请求） |
| **L1** | 输入层 | Prompt 注入检测、敏感词过滤、PII 检测脱敏、用户权限校验 |
| **L2** | 执行层 | 工具白名单、越权拦截（user_id 归属校验）、循环调用断路器（单工具≤3次，总≤10次） |
| **L3** | 输出层 | 幻觉检测、PII 兜底脱敏、毒性检测 |

## HITL 人工审核流程

```
用户申请退款 (amount >= 500)
        │
        ▼
退款状态 = pending_approval  ← 自动触发 HITL
        │
        ▼
管理员查看 GET /hitl/refunds/pending
        │
        ├── 批准 → POST /hitl/refunds/approve (approved=true)  → status=processing
        └── 拒绝 → POST /hitl/refunds/approve (approved=false) → status=rejected
```

## 降级策略

| 组件 | 不可用时 | 降级行为 |
|------|----------|----------|
| MySQL | 连接失败 | 切换到内存认证数据 |
| Redis | 连接失败 | 无状态对话模式 |
| Milvus | 未启动 | RAG 不可用，纯 LLM 对话 |
| RAG Pipeline | 初始化失败 | 纯 LLM 对话 |
| OpenTelemetry | 未安装/未启用 | 追踪降级为 no-op，不影响业务 |
| MCP 远程 Server | 连接失败 | 降级为本地 in-process 调用 |

## 对话历史持久化

系统支持**用户级对话历史跨会话持久化**，用户退出后重新登录，历史对话自动恢复：

```
登录 → 后端生成固定 session_id (SESS-{user_id})
          │
          ▼
加载历史 → GET /session/{session_id}?user_id=xxx&include_user_history=true
          │                    │
          ▼                    ▼
会话级历史 (7天 TTL)    用户级历史 (30天 TTL, Redis List)
          │                    │
          └───────合并──────────┘
                    │
                    ▼
            前端自动恢复历史对话
```

- **会话级历史**：`session:{session_id}` 存储，7 天 TTL，用于短期上下文管理
- **用户级历史**：`user_history:{user_id}` Redis List 存储，30 天 TTL，跨会话持久化
- **智能首条问候**：仅在用户历史为空（首次登录）且输入简单问候语时触发，避免重复问候
- **双重写入**：每条消息同时写入会话级和用户级历史，确保数据不丢失

## 运行测试

```bash
# 单元测试
pytest tests/ -v

# 自测脚本（需启动后端服务）
python _selftest.py
```

## Docker 完整部署

```bash
docker-compose up -d
```

启动所有服务：MySQL、Redis、Milvus（含 etcd + MinIO）、Jaeger、应用服务。

| 服务 | 端口 | 说明 |
|------|------|------|
| 后端 API | 8000 | FastAPI 服务 |
| 前端 | 3000 | 静态页面（需 `python -m http.server 3000`） |
| MySQL | 3307 | 数据库（容器映射 3307→3306） |
| Redis | 6379 | 缓存 |
| Milvus | 19531 | 向量数据库 |
| Jaeger UI | 16686 | 链路追踪可视化 |
| OTLP | 4318 | OpenTelemetry 数据接收 |
