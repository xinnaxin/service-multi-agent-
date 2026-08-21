"""MySQL ORM 模型 - SQLAlchemy Declarative"""
from datetime import datetime
from sqlalchemy import (
    Column, BigInteger, String, Text, DateTime, Date, Integer,
    Numeric, ForeignKey, Index, Enum as SAEnum,
)
from sqlalchemy.orm import declarative_base, relationship
from sqlalchemy.sql import func

Base = declarative_base()


class UserModel(Base):
    """用户/管理员表"""
    __tablename__ = "users"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    user_id = Column(String(32), unique=True, nullable=False, index=True)
    username = Column(String(64), nullable=False)
    email = Column(String(128), nullable=True)
    phone = Column(String(20), nullable=True)
    role = Column(String(16), nullable=False, default="user")
    password = Column(String(256), nullable=True)
    is_active = Column(BigInteger, nullable=False, default=1)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    orders = relationship("OrderModel", back_populates="user")
    refunds = relationship("RefundModel", back_populates="user")


class ProductModel(Base):
    """商品表"""
    __tablename__ = "products"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    product_id = Column(String(32), unique=True, nullable=False, index=True)
    product_name = Column(String(256), nullable=False)
    category = Column(String(64), nullable=False)
    price = Column(Numeric(10, 2), nullable=False)
    description = Column(Text, nullable=True)
    size = Column(String(64), nullable=True)
    color = Column(String(128), nullable=True)
    stock = Column(Integer, nullable=False, default=0)
    image_url = Column(String(512), nullable=True)
    is_active = Column(Integer, nullable=False, default=1)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    orders = relationship("OrderModel", back_populates="product")


class OrderModel(Base):
    """订单表"""
    __tablename__ = "orders"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    order_id = Column(String(32), unique=True, nullable=False, index=True)
    user_id = Column(String(32), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True)
    product_id = Column(String(32), ForeignKey("products.product_id", ondelete="RESTRICT"), nullable=False, index=True)
    amount = Column(Numeric(10, 2), nullable=False)
    status = Column(String(20), nullable=False, default="pending")
    payment_status = Column(String(20), nullable=False, default="unpaid")
    payment_method = Column(String(32), nullable=True)
    tracking_number = Column(String(64), nullable=True)
    carrier = Column(String(32), nullable=True)
    address = Column(String(512), nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    user = relationship("UserModel", back_populates="orders")
    product = relationship("ProductModel", back_populates="orders")
    refunds = relationship("RefundModel", back_populates="order")
    tracking_log = relationship("TrackingLogModel", back_populates="order", uselist=False)


class RefundModel(Base):
    """退款表"""
    __tablename__ = "refunds"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    refund_id = Column(String(32), unique=True, nullable=False, index=True)
    order_id = Column(String(32), ForeignKey("orders.order_id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(32), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True)
    amount = Column(Numeric(10, 2), nullable=False)
    reason = Column(String(512), nullable=False)
    status = Column(String(20), nullable=False, default="pending")
    remarks = Column(String(512), nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    order = relationship("OrderModel", back_populates="refunds")
    user = relationship("UserModel", back_populates="refunds")


class TrackingLogModel(Base):
    """物流追踪表"""
    __tablename__ = "tracking_logs"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    order_id = Column(String(32), ForeignKey("orders.order_id", ondelete="CASCADE"), nullable=False, index=True)
    tracking_number = Column(String(64), nullable=False)
    carrier = Column(String(32), nullable=False)
    status = Column(String(64), nullable=False)
    location = Column(String(256), nullable=True)
    estimated_delivery = Column(Date, nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    order = relationship("OrderModel", back_populates="tracking_log")


class TrackingHistoryModel(Base):
    """物流历史节点表"""
    __tablename__ = "tracking_history"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    tracking_number = Column(String(64), nullable=False, index=True)
    status = Column(String(128), nullable=False)
    location = Column(String(256), nullable=True)
    event_time = Column(DateTime, nullable=False)


class ChatSessionModel(Base):
    """会话记录表"""
    __tablename__ = "chat_sessions"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    session_id = Column(String(64), nullable=False, index=True)
    user_id = Column(String(32), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(16), nullable=False)
    content = Column(Text, nullable=False)
    intent = Column(String(32), nullable=True)
    agent = Column(String(32), nullable=True)
    created_at = Column(DateTime, server_default=func.now(), index=True)