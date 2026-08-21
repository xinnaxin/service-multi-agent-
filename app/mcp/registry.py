"""MCP 工具注册中心

借鉴 HuoYe24/bcefghj 方案：工具统一注册，运行时发现，支持热更新。

特性:
- 装饰器 @mcp_registry.tool 注册工具
- 支持工具分类（order/refund/faq/product）
- 支持工具白名单（agents 字段控制哪些 Agent 可调用）
- 支持热更新：register/unregister 在运行时生效
- 兼容 LangChain @tool 装饰器（同步导出为 LangChain Tool）
"""
from __future__ import annotations

import inspect
import logging
from typing import Any, Callable, Optional

from app.mcp.protocol import ToolDescriptor

logger = logging.getLogger(__name__)


class _ToolEntry:
    """工具注册项（内部使用）"""

    def __init__(
        self,
        descriptor: ToolDescriptor,
        func: Callable,
    ):
        self.descriptor = descriptor
        self.func = func
        # 参数签名（用于参数校验和 JSON Schema 生成）
        self.signature = inspect.signature(func) if callable(func) else None


class MCPRegistry:
    """MCP 工具注册中心

    全局单例，所有工具注册到此处。
    Agent 通过 MCPClient 从此处发现和调用工具。
    """

    _instance: Optional["MCPRegistry"] = None

    def __new__(cls) -> "MCPRegistry":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._tools: dict[str, _ToolEntry] = {}
            cls._instance._initialized = False
        return cls._instance

    def register(
        self,
        name: str,
        func: Callable,
        description: str = "",
        category: str = "general",
        agents: Optional[list[str]] = None,
        version: str = "1.0.0",
        parameters: Optional[dict] = None,
        override: bool = False,
    ) -> ToolDescriptor:
        """注册一个工具

        Args:
            name: 工具名称
            func: 工具函数（async 或 sync）
            description: 工具描述
            category: 工具分类
            agents: 允许调用的 Agent 白名单
            version: 工具版本
            parameters: JSON Schema 参数描述（为空时自动从函数签名生成）
            override: 是否覆盖已存在的同名工具（热更新场景）

        Returns:
            工具描述符
        """
        if not override and name in self._tools:
            logger.debug(f"工具 {name} 已注册，跳过（override=False）")
            return self._tools[name].descriptor

        # 自动从 docstring 提取描述
        if not description:
            # LangChain Tool 对象：优先用 .description
            if hasattr(func, "description") and func.description:
                description = func.description[:200]
            elif getattr(func, "__doc__", None):
                # 提取 docstring 第一段
                description = inspect.cleandoc(func.__doc__).split("\n\n")[0][:200]

        # 自动从函数签名生成 JSON Schema
        if parameters is None:
            parameters = self._generate_schema(func)

        descriptor = ToolDescriptor(
            name=name,
            description=description,
            parameters=parameters,
            category=category,
            version=version,
            agents=agents or [],
        )

        self._tools[name] = _ToolEntry(descriptor, func)
        logger.info(f"MCP 工具已注册: {name} (category={category}, version={version})")
        return descriptor

    def tool(
        self,
        name: Optional[str] = None,
        category: str = "general",
        agents: Optional[list[str]] = None,
        version: str = "1.0.0",
    ):
        """装饰器：注册函数为 MCP 工具

        使用方式:
            @mcp_registry.tool(name="tool_query_order", category="order", agents=["order_agent"])
            async def tool_query_order(order_id: str) -> str:
                ...

        兼容 LangChain @tool 装饰器：被装饰的函数仍可作为普通函数调用。
        """
        def decorator(func: Callable) -> Callable:
            tool_name = name or func.__name__
            self.register(
                name=tool_name,
                func=func,
                category=category,
                agents=agents or [],
                version=version,
            )
            return func
        return decorator

    def unregister(self, name: str) -> bool:
        """注销工具（热更新场景）

        Args:
            name: 工具名称

        Returns:
            True 表示成功注销
        """
        if name in self._tools:
            del self._tools[name]
            logger.info(f"MCP 工具已注销: {name}")
            return True
        return False

    def get(self, name: str) -> Optional[_ToolEntry]:
        """获取工具注册项"""
        return self._tools.get(name)

    def list_tools(
        self,
        category: Optional[str] = None,
        agent: Optional[str] = None,
    ) -> list[ToolDescriptor]:
        """列出工具（支持按分类、Agent 过滤）

        Args:
            category: 按分类过滤（为空则全部）
            agent: 按 Agent 白名单过滤（为空则全部）

        Returns:
            工具描述符列表
        """
        result = []
        for entry in self._tools.values():
            if category and entry.descriptor.category != category:
                continue
            if agent and entry.descriptor.agents and agent not in entry.descriptor.agents:
                continue
            result.append(entry.descriptor)
        return result

    def is_authorized(self, tool_name: str, agent_name: str) -> bool:
        """检查 Agent 是否有权调用工具

        Args:
            tool_name: 工具名称
            agent_name: Agent 名称

        Returns:
            True 表示有权调用
        """
        entry = self._tools.get(tool_name)
        if entry is None:
            return False
        # agents 为空表示对所有 Agent 开放
        if not entry.descriptor.agents:
            return True
        return agent_name in entry.descriptor.agents

    def _generate_schema(self, func: Callable) -> dict:
        """从函数签名生成简单的 JSON Schema

        支持普通函数和 LangChain BaseTool/StructuredTool 对象。
        """
        # 处理 LangChain Tool 对象（@tool 装饰后的 StructuredTool）
        if hasattr(func, "args_schema") and hasattr(func, "name"):
            try:
                schema_cls = func.args_schema
                if schema_cls and hasattr(schema_cls, "model_json_schema"):
                    return schema_cls.model_json_schema()
            except Exception:
                pass
            return {"type": "object", "properties": {}}

        # 普通函数：从签名生成
        try:
            sig = inspect.signature(func)
            properties = {}
            required = []
            for pname, param in sig.parameters.items():
                if pname in ("self",):
                    continue
                ptype = "string"
                if param.annotation != inspect.Parameter.empty:
                    ann = param.annotation
                    if ann in (int, float):
                        ptype = "number" if ann is float else "integer"
                    elif ann is bool:
                        ptype = "boolean"
                properties[pname] = {"type": ptype}
                if param.default == inspect.Parameter.empty:
                    required.append(pname)
            schema = {
                "type": "object",
                "properties": properties,
            }
            if required:
                schema["required"] = required
            return schema
        except Exception as e:
            func_name = getattr(func, "__name__", getattr(func, "name", str(func)))
            logger.warning(f"生成 {func_name} 的 JSON Schema 失败: {e}")
            return {"type": "object", "properties": {}}

    def stats(self) -> dict:
        """统计信息"""
        categories = {}
        for entry in self._tools.values():
            cat = entry.descriptor.category
            categories[cat] = categories.get(cat, 0) + 1
        return {
            "total_tools": len(self._tools),
            "categories": categories,
        }


# 全局单例
mcp_registry = MCPRegistry()
