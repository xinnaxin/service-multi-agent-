"""用户/管理员服务 - 认证、查询（MySQL 主存储 + 内存降级）"""
import logging
from typing import Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.database.models import UserModel
from app.database.connection import get_db

logger = logging.getLogger(__name__)

# MySQL 不可用时的内存降级数据（含默认密码）
_FALLBACK_USERS = {
    "USR-001": {"user_id": "USR-001", "username": "张三", "email": "zhangsan@example.com", "phone": "13800001001", "role": "user", "is_active": True, "created_at": None, "password": "123456"},
    "USR-002": {"user_id": "USR-002", "username": "李四", "email": "lisi@example.com", "phone": "13800001002", "role": "user", "is_active": True, "created_at": None, "password": "123456"},
    "USR-003": {"user_id": "USR-003", "username": "王五", "email": "wangwu@example.com", "phone": "13800001003", "role": "user", "is_active": True, "created_at": None, "password": "123456"},
    "admin": {"user_id": "admin", "username": "系统管理员", "email": "admin@example.com", "phone": None, "role": "admin", "is_active": True, "created_at": None, "password": "admin888"},
}
_FALLBACK_ADMIN_PASSWORD = "admin888"
_db_available = None  # None = 未检测, True = 可用, False = 不可用


async def _check_db() -> bool:
    """检测 MySQL 是否可用（带缓存）"""
    global _db_available
    if _db_available is not None:
        return _db_available
    try:
        session = await get_db()
        await session.execute(select(1))
        await session.close()
        _db_available = True
        logger.info("MySQL 连接可用，使用数据库认证")
    except Exception:
        _db_available = False
        logger.warning("MySQL 不可用，使用内存降级认证")
    return _db_available


async def get_user_by_id(user_id: str) -> Optional[dict]:
    """根据用户ID查询用户"""
    if await _check_db():
        session: AsyncSession = await get_db()
        try:
            result = await session.execute(
                select(UserModel).where(UserModel.user_id == user_id)
            )
            user = result.scalar_one_or_none()
            if user is None:
                return None
            return _user_to_dict(user)
        finally:
            await session.close()
    else:
        return _FALLBACK_USERS.get(user_id)


async def authenticate_user(user_id: str, password: str) -> Optional[dict]:
    """验证普通用户登录（user_id + 密码）"""
    user = await get_user_by_id(user_id)
    if user is None:
        return None
    if not user.get("is_active"):
        return None
    stored_pwd = user.get("password") or ""
    if not stored_pwd:
        # 数据库用户未设置密码时拒绝登录（降级内存用户必有 password）
        return None
    if stored_pwd != password:
        return None
    return user


async def authenticate_admin(user_id: str, password: str) -> Optional[dict]:
    """验证管理员登录"""
    if await _check_db():
        session: AsyncSession = await get_db()
        try:
            result = await session.execute(
                select(UserModel).where(
                    UserModel.user_id == user_id,
                    UserModel.role == "admin",
                    UserModel.is_active == 1,
                )
            )
            user = result.scalar_one_or_none()
            if user is None:
                return None
            if user.password and user.password == password:
                return _user_to_dict(user)
            return None
        finally:
            await session.close()
    else:
        # 内存降级
        user = _FALLBACK_USERS.get(user_id)
        if user and user["role"] == "admin" and password == _FALLBACK_ADMIN_PASSWORD:
            return user
        return None


async def get_all_users(role: str | None = None) -> list[dict]:
    """获取所有用户（管理员用）"""
    session: AsyncSession = await get_db()
    try:
        stmt = select(UserModel)
        if role:
            stmt = stmt.where(UserModel.role == role)
        result = await session.execute(stmt)
        return [_user_to_dict(u) for u in result.scalars().all()]
    finally:
        await session.close()


async def create_user(
    user_id: str,
    username: str,
    role: str = "user",
    password: str | None = None,
    email: str | None = None,
    phone: str | None = None,
) -> dict:
    """创建用户/管理员"""
    session: AsyncSession = await get_db()
    try:
        user = UserModel(
            user_id=user_id,
            username=username,
            role=role,
            password=password,
            email=email,
            phone=phone,
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)
        return _user_to_dict(user)
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


def _user_to_dict(user: UserModel) -> dict:
    return {
        "user_id": user.user_id,
        "username": user.username,
        "email": user.email,
        "phone": user.phone,
        "role": user.role,
        "password": user.password or "",
        "is_active": bool(user.is_active),
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }