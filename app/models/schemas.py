"""Pydantic 数据模型 - 定义 API 请求/响应和 Agent 状态"""
from __future__ import annotations
from typing import TypedDict, Optional, Annotated, Sequence
from pydantic import BaseModel, Field
from enum import Enum
from datetime import datetime
import operator


# ==================== 枚举类型 ====================

class Intent(str, Enum):
    """用户意图分类"""
    FAQ = "faq"
    ORDER = "order"
    REFUND = "refund"
    HUMAN = "human"
    UNKNOWN = "unknown"


class AgentNode(str, Enum):
    """Agent 节点名称"""
    SUPERVISOR = "supervisor"
    FAQ_AGENT = "faq_agent"
    ORDER_AGENT = "order_agent"
    REFUND_AGENT = "refund_agent"
    HUMAN_AGENT = "human_agent"
    FINISH = "finish"


class OrderStatus(str, Enum):
    """订单状态"""
    PENDING = "pending"
    PAID = "paid"
    SHIPPED = "shipped"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"


class RefundStatus(str, Enum):
    """退款状态"""
    PENDING = "pending"
    PENDING_APPROVAL = "pending_approval"  # Human-in-the-Loop：大额退款等待人工审核
    APPROVED = "approved"
    PROCESSING = "processing"
    COMPLETED = "completed"
    REJECTED = "rejected"


# ==================== Agent 状态 ====================

class Message(BaseModel):
    """对话消息"""
    role: str = Field(description="消息角色: user / assistant / system")
    content: str = Field(description="消息内容")
    timestamp: str = Field(default_factory=lambda: datetime.now().isoformat())


class AgentState(TypedDict, total=False):
    """LangGraph Agent 统一状态

    三层记忆系统：
    - messages: 短期记忆（Redis 历史对话，最近10条）
    - working_context: 工作记忆快照（进程内存级，意图/工具结果缓存）
    - profile_context: 长期记忆摘要（用户画像文本，注入到 System Prompt）
    """
    user_input: str
    intent: str
    messages: Annotated[Sequence[Message], operator.add]
    result: str
    response: str
    # 三层记忆扩展
    session_id: str
    user_id: str
    profile_context: str  # 长期记忆：用户画像上下文文本


# ==================== API 请求/响应模型 ====================

class ChatRequest(BaseModel):
    """聊天请求"""
    session_id: str = Field(description="会话ID")
    message: str = Field(description="用户消息", min_length=1)
    user_id: Optional[str] = Field(default=None, description="用户ID（用于L2越权校验）")


class ChatResponse(BaseModel):
    """聊天响应"""
    session_id: str
    response: str
    intent: str
    agent: str


class OrderQueryRequest(BaseModel):
    """订单查询请求"""
    order_id: Optional[str] = Field(default=None, description="订单ID")
    user_id: Optional[str] = Field(default=None, description="用户ID")


class OrderInfo(BaseModel):
    """订单信息"""
    order_id: str
    user_id: str
    product_id: str
    product_name: str
    product_category: str = ""
    amount: float
    status: str
    created_at: str
    tracking_number: Optional[str] = None
    payment_status: str = "paid"
    payment_method: Optional[str] = None


class ProductInfo(BaseModel):
    """商品信息"""
    product_id: str
    product_name: str
    category: str
    price: float
    description: str = ""
    size: str = ""
    color: str = ""
    stock: int = 0


class RefundRequest(BaseModel):
    """退款请求"""
    order_id: str = Field(description="订单ID")
    reason: str = Field(description="退款原因")
    user_id: str = Field(description="用户ID")


class RefundApprovalRequest(BaseModel):
    """人工审核退款请求（HITL）"""
    refund_id: str = Field(description="退款单号")
    approved: bool = Field(description="是否通过（true=通过 false=拒绝）")
    remarks: Optional[str] = Field(default=None, description="审核备注")


class RefundInfo(BaseModel):
    """退款信息"""
    refund_id: str
    order_id: str
    user_id: str
    amount: float
    reason: str
    status: str
    created_at: str


class LoginRequest(BaseModel):
    """登录请求"""
    user_id: str = Field(description="用户ID")
    password: str = Field(default="", description="登录密码（用户与管理员均必填）")
    role: str = Field(default="user", description="角色: user/admin")


class LoginResponse(BaseModel):
    """登录响应"""
    user_id: str
    username: str
    role: str
    success: bool
    session_id: str = Field(default="", description="后端生成的会话ID")


class RAGDocument(BaseModel):
    """RAG 文档"""
    content: str
    metadata: dict = Field(default_factory=dict)
    source: Optional[str] = None


class RAGQueryRequest(BaseModel):
    """RAG 查询请求"""
    query: str = Field(description="查询文本")
    top_k: int = Field(default=5, description="返回文档数量")


class RAGQueryResponse(BaseModel):
    """RAG 查询响应"""
    query: str
    documents: list[RAGDocument]
    answer: Optional[str] = None


class HealthResponse(BaseModel):
    """健康检查响应"""
    status: str = "ok"
    version: str = "1.0.0"


# ==================== Redis 缓存相关模型 ====================

class CartItem(BaseModel):
    """购物车商品项"""
    product_id: str
    quantity: int


class CartUpdateRequest(BaseModel):
    """购物车更新请求"""
    user_id: str = Field(description="用户ID")
    product_id: str = Field(description="商品ID")
    quantity: int = Field(default=1, description="数量", ge=1)


class CartDeleteRequest(BaseModel):
    """购物车删除请求"""
    user_id: str = Field(description="用户ID")
    product_id: str = Field(description="商品ID")


class FlashInitRequest(BaseModel):
    """秒杀库存初始化请求"""
    product_id: str = Field(description="商品ID")
    stock: int = Field(description="秒杀库存数量", ge=1)


class FlashDeductRequest(BaseModel):
    """秒杀库存扣减请求"""
    product_id: str = Field(description="商品ID")
    quantity: int = Field(default=1, description="扣减数量", ge=1)


class FlashDeductResponse(BaseModel):
    """秒杀库存扣减响应"""
    success: bool
    remaining: int = 0
    message: str = ""


# ==================== Milvus 商品嵌入相关模型 ====================

class ProductSearchRequest(BaseModel):
    """拍照搜同款请求"""
    query: str = Field(description="搜索文本/图片描述", min_length=1)
    top_k: int = Field(default=10, description="返回数量", ge=1, le=50)
    category: Optional[str] = Field(default=None, description="分类过滤")
    min_price: Optional[float] = Field(default=None, description="最低价格")
    max_price: Optional[float] = Field(default=None, description="最高价格")


class RecommendRequest(BaseModel):
    """猜你喜欢推荐请求"""
    viewed_product_ids: list[str] = Field(default_factory=list, description="浏览过的商品ID")
    purchased_product_ids: Optional[list[str]] = Field(default=None, description="购买过的商品ID")
    top_k: int = Field(default=10, description="推荐数量", ge=1, le=50)


class SearchResultItem(BaseModel):
    """搜索结果项"""
    product_id: str
    score: float
    category: str = ""
    price: float = 0.0


class ProductIndexRequest(BaseModel):
    """商品索引请求"""
    product_ids: Optional[list[str]] = Field(default=None, description="指定商品ID列表，为空则索引全部")