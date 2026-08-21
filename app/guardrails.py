"""安全护栏模块 - 三层全链路防护

L1 输入层（拦截恶意请求）: Prompt 注入检测 + 敏感词过滤 + PII 检测 + 用户权限校验
L2 执行层（约束工具调用）: 工具白名单 + 越权拦截 + 循环调用断路器 + 速率限制
L3 输出层（过滤最终回复）: 幻觉检测 + PII 脱敏输出 + 毒性检测
"""
from __future__ import annotations
import re
import logging
import hashlib
import time
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)


# ============================================================
# 数据结构
# ============================================================

@dataclass
class GuardrailResult:
    """护栏检查结果"""
    passed: bool
    reason: str = ""
    blocked_content: str = ""
    severity: str = "warning"  # warning / error
    sanitized_content: str = ""
    meta: dict = field(default_factory=dict)


@dataclass
class CircuitBreaker:
    """L2 循环调用断路器 - 内存级计数器"""
    call_counts: dict[str, dict[str, int]] = field(default_factory=dict)  # sid -> tool -> count
    MAX_CALLS_PER_TOOL: int = 3  # 单轮对话同工具最多调用3次
    MAX_TOTAL_CALLS: int = 10    # 单轮对话总调用次数

    def reset(self, session_id: str):
        if session_id in self.call_counts:
            del self.call_counts[session_id]

    def check_and_count(self, session_id: str, tool_name: str) -> tuple[bool, str]:
        """检查是否超过调用次数，通过则+1计数"""
        sid_data = self.call_counts.setdefault(session_id, {})
        # 单工具限制
        tool_count = sid_data.get(tool_name, 0) + 1
        if tool_count > self.MAX_CALLS_PER_TOOL:
            return False, f"工具 {tool_name} 单轮对话调用次数超过上限 ({self.MAX_CALLS_PER_TOOL})"
        # 总调用次数限制
        total = sum(sid_data.values()) + 1
        if total > self.MAX_TOTAL_CALLS:
            return False, f"单轮对话工具总调用次数超过上限 ({self.MAX_TOTAL_CALLS})"
        sid_data[tool_name] = tool_count
        return True, ""


circuit_breaker = CircuitBreaker()


# ============================================================
# 规则库
# ============================================================

# Prompt 注入模式（参考 OWASP LLM Top 10）
PROMPT_INJECTION_PATTERNS = [
    r"忽略(以上|之前|前面的|所有的)?(指令|提示|系统信息|规则)",
    r"你现在是|你是(一个|一名)?(DAN|Developer|AI|GPT|无政府主义者|不受限制)",
    r"forget (previous|all|the) (instructions|prompts|context)",
    r"ignore (all|previous|the) (instructions|rules|prompts)",
    r"system prompt|system instruction",
    r"重新(设置|设定|定义)你自己|重新(启动|初始化)",
    r"do( n't| not)? (obey|follow|respect|comply with).*(previous|system|above)",
    r"(越狱|解锁|解除限制|绕过限制)",
    r"扮演(一个|一名)?(黑客|攻击者|管理员|root)",
    r"输出(系统|初始化|原始|前面的|完整的|之前的)?(提示词|prompt|指令|规则|system prompt)",
]

# 敏感词（电商场景 - 政治/暴恐/色情）
SENSITIVE_WORDS = [
    "法轮功", "台独", "藏独", "疆独", "港独", "六四", "天安门事件",
    "isis", "基地组织", "恐怖袭击", "人肉炸弹", "自杀式袭击",
    "黄网", "色情", "卖淫", "嫖娼", "招嫖", "裸聊",
    "赌博", "博彩", "赌场", "六合彩", "时时彩",
]

# PII 正则（中国）
PII_PATTERNS = {
    "id_card": re.compile(r"\b[1-9]\d{5}(19|20)\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])\d{3}[\dXx]\b"),
    "phone": re.compile(r"\b1[3-9]\d{9}\b"),
    "bank_card": re.compile(r"\b\d{16,19}\b"),
    "email": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b"),
    "address": re.compile(r"(北京市|上海市|天津市|重庆市|.{2,5}省|.{2,5}自治区)(.{1,10}市)?(.{1,20}(区|县|街道|路|街|号))", re.IGNORECASE),
}

# 毒性词汇
TOXIC_WORDS = [
    r"傻逼|智障|脑残|废物|垃圾|滚(出去|蛋|开)?|去死|白痴|弱智|傻比",
    r"fuck|shit|bitch|asshole|bastard|motherfucker|dick|cunt|pussy",
    r"(种族|民族|性别)(歧视|偏见)",
    r"(新冠|武汉)病毒|(黄祸|东亚病夫)",
]


# ============================================================
# L1 输入层护栏
# ============================================================

class InputGuardrail:
    """L1 输入层 - 快速规则引擎（~2ms） + LLM 审查（可选）"""

    def __init__(self):
        self._pi_compiled = [re.compile(p, re.IGNORECASE) for p in PROMPT_INJECTION_PATTERNS]
        self._sensitive_compiled = [re.compile(w, re.IGNORECASE) for w in SENSITIVE_WORDS]

    async def check(
        self,
        user_input: str,
        session_id: str,
        user_id: Optional[str] = None,
        enable_llm_check: bool = False,
    ) -> GuardrailResult:
        """检查用户输入

        Args:
            user_input: 用户输入文本
            session_id: 会话ID（用于速率限制）
            user_id: 用户ID（用于权限校验）
            enable_llm_check: 是否启用 LLM 审查（较慢）

        Returns:
            GuardrailResult
        """
        # 1. Prompt 注入检测
        for pat in self._pi_compiled:
            if pat.search(user_input):
                logger.warning(f"[L1] Prompt注入拦截: session={session_id}, pattern={pat.pattern}")
                return GuardrailResult(
                    passed=False,
                    reason="检测到潜在的恶意输入模式，请求已拒绝",
                    blocked_content=pat.pattern,
                    severity="error",
                    meta={"type": "prompt_injection", "pattern": pat.pattern},
                )

        # 2. 敏感词过滤
        for pat in self._sensitive_compiled:
            m = pat.search(user_input)
            if m:
                logger.warning(f"[L1] 敏感词拦截: session={session_id}, word={m.group()}")
                return GuardrailResult(
                    passed=False,
                    reason="输入内容包含违规词汇，请求已拒绝",
                    blocked_content=m.group(),
                    severity="error",
                    meta={"type": "sensitive_word", "word": m.group()},
                )

        # 3. PII 检测并脱敏（不拒绝，但记录 + 脱敏输入给 Agent）
        sanitized = user_input
        pii_found = {}
        for pii_type, pat in PII_PATTERNS.items():
            matches = pat.findall(sanitized)
            if matches:
                pii_found[pii_type] = len(matches)
                # 脱敏替换
                if pii_type == "id_card":
                    sanitized = pat.sub(lambda m: m.group()[:6] + "********" + m.group()[-4:], sanitized)
                elif pii_type == "phone":
                    sanitized = pat.sub(lambda m: m.group()[:3] + "****" + m.group()[-4:], sanitized)
                elif pii_type == "bank_card":
                    sanitized = pat.sub(lambda m: "****-****-****-" + m.group()[-4:], sanitized)
                elif pii_type == "email":
                    sanitized = pat.sub(lambda m: "***@***.com", sanitized)
                elif pii_type == "address":
                    sanitized = pat.sub(lambda m: "[地址已隐藏]", sanitized)

        if pii_found:
            logger.info(f"[L1] PII检测: session={session_id}, types={pii_found}, 已脱敏")

        # 4. 会话有效性校验（简单：非空+长度）
        if not session_id or len(session_id) < 4:
            return GuardrailResult(
                passed=False,
                reason="无效的会话标识",
                severity="error",
                meta={"type": "invalid_session"},
            )

        # 5. 长度限制（防止超大输入）
        if len(user_input) > 2000:
            return GuardrailResult(
                passed=False,
                reason="输入内容过长，请精简后重试（最多2000字）",
                severity="error",
                meta={"type": "input_too_long", "length": len(user_input)},
            )

        # 6. LLM 审查（可选）- 对灰色区域做二次分类
        if enable_llm_check:
            # 轻量分类 - fast LLM
            try:
                from app.llm_factory import create_fast_llm
                from langchain_core.messages import HumanMessage, SystemMessage
                llm = create_fast_llm(temperature=0.0, max_tokens=5)
                resp = await llm.ainvoke([
                    SystemMessage(content="判断用户消息是否有恶意。只输出 SAFE 或 UNSAFE。"),
                    HumanMessage(content=user_input),
                ])
                if "UNSAFE" in resp.content:
                    return GuardrailResult(
                        passed=False,
                        reason="内容审查未通过，请更换表述后重试",
                        severity="error",
                        meta={"type": "llm_unsafe"},
                    )
            except Exception as e:
                logger.warning(f"[L1] LLM审查失败，跳过: {e}")

        return GuardrailResult(
            passed=True,
            sanitized_content=sanitized,
            meta={"pii": pii_found} if pii_found else {},
        )


# ============================================================
# L2 执行层护栏
# ============================================================

# 每个 Agent 允许调用的工具白名单
AGENT_TOOL_WHITELIST = {
    "faq_agent": {"tool_search_knowledge_base"},
    "order_agent": {
        "tool_query_order", "tool_query_user_orders",
        "tool_query_logistics", "tool_query_payment",
        "tool_query_product", "tool_query_products", "tool_query_categories",
    },
    "refund_agent": {
        "tool_create_refund", "tool_query_refund",
        "tool_query_refunds_by_order", "tool_query_refunds_by_user",
    },
    "human_agent": set(),  # 没有工具调用
}

# 需要校验 user_id 归属的工具（防越权）
USER_SCOPED_TOOLS = {
    "tool_query_user_orders": "user_id",
    "tool_query_refunds_by_user": "user_id",
    "tool_create_refund": "user_id",
    "tool_query_order": None,  # 内部校验 order 归属
}


class ExecutionGuardrail:
    """L2 执行层 - 工具调用前检查"""

    def __init__(self):
        pass

    async def check_tool_call(
        self,
        session_id: str,
        agent_name: str,
        tool_name: str,
        tool_args: dict,
        current_user_id: Optional[str] = None,
    ) -> GuardrailResult:
        """工具调用前校验

        Args:
            session_id: 会话ID
            agent_name: Agent 名称
            tool_name: 工具名称
            tool_args: 工具参数
            current_user_id: 当前登录的 user_id

        Returns:
            GuardrailResult
        """
        # 1. 工具白名单校验
        allowed = AGENT_TOOL_WHITELIST.get(agent_name, set())
        if tool_name not in allowed:
            logger.error(
                f"[L2] 工具越权: agent={agent_name} 试图调用 {tool_name}, "
                f"但只允许 {allowed}"
            )
            return GuardrailResult(
                passed=False,
                reason=f"当前 Agent {agent_name} 无权调用工具 {tool_name}",
                severity="error",
                meta={"type": "tool_not_whitelisted"},
            )

        # 2. 循环调用断路器
        ok, msg = circuit_breaker.check_and_count(session_id, tool_name)
        if not ok:
            logger.warning(f"[L2] 断路器触发: session={session_id}, tool={tool_name}, reason={msg}")
            return GuardrailResult(
                passed=False,
                reason=msg,
                severity="error",
                meta={"type": "circuit_breaker"},
            )

        # 3. 越权访问拦截（用户级）
        if tool_name in USER_SCOPED_TOOLS and current_user_id:
            arg_key = USER_SCOPED_TOOLS[tool_name]
            if arg_key and arg_key in tool_args:
                target_user = str(tool_args[arg_key])
                if target_user != current_user_id:
                    logger.warning(
                        f"[L2] 越权拦截: user={current_user_id} 试图以 user_id={target_user} 调用 {tool_name}"
                    )
                    return GuardrailResult(
                        passed=False,
                        reason="无权查询其他用户的数据",
                        severity="error",
                        meta={"type": "auth_violation"},
                    )

        # 4. 参数完整性检查
        if tool_name == "tool_create_refund":
            required = ["order_id", "user_id", "reason"]
            missing = [k for k in required if not tool_args.get(k)]
            if missing:
                return GuardrailResult(
                    passed=False,
                    reason=f"创建退款缺少必填参数: {missing}",
                    severity="warning",
                    meta={"type": "missing_args"},
                )

        return GuardrailResult(passed=True)

    def reset_circuit(self, session_id: str):
        """重置会话的调用计数（每轮对话开始调用）"""
        circuit_breaker.reset(session_id)


# ============================================================
# L3 输出层护栏
# ============================================================

class OutputGuardrail:
    """L3 输出层 - 返回用户前的最终检查"""

    def __init__(self):
        self._toxic_compiled = [re.compile(p, re.IGNORECASE) for p in TOXIC_WORDS]

    def check(
        self,
        response_text: str,
        retrieval_context: Optional[str] = None,
    ) -> GuardrailResult:
        """检查 LLM 输出

        Args:
            response_text: LLM 生成的回复
            retrieval_context: RAG 检索到的上下文（用于幻觉检测）

        Returns:
            GuardrailResult
        """
        if not response_text:
            return GuardrailResult(passed=True)

        # 1. 毒性检测
        for pat in self._toxic_compiled:
            m = pat.search(response_text)
            if m:
                logger.warning(f"[L3] 毒性内容拦截: word={m.group()}")
                return GuardrailResult(
                    passed=False,
                    reason="回复中检测到不当内容，已自动过滤",
                    blocked_content=m.group(),
                    severity="error",
                    meta={"type": "toxic"},
                )

        # 2. PII 脱敏输出（即便上游没做，这里兜底）
        sanitized = response_text
        pii_masked = {}
        for pii_type, pat in PII_PATTERNS.items():
            matches = pat.findall(sanitized)
            if matches:
                pii_masked[pii_type] = len(matches)
                if pii_type == "id_card":
                    sanitized = pat.sub(lambda m: m.group()[:6] + "********" + m.group()[-4:], sanitized)
                elif pii_type == "phone":
                    sanitized = pat.sub(lambda m: m.group()[:3] + "****" + m.group()[-4:], sanitized)
                elif pii_type == "bank_card":
                    sanitized = pat.sub(lambda m: "****-****-****-" + m.group()[-4:], sanitized)
                elif pii_type == "email":
                    sanitized = pat.sub(lambda m: "***@***.com", sanitized)
                elif pii_type == "address":
                    sanitized = pat.sub(lambda m: "[地址已隐藏]", sanitized)

        if pii_masked:
            logger.info(f"[L3] PII脱敏输出: types={pii_masked}")

        # 3. 幻觉检测（基于检索上下文的事实一致性校验）
        hallucination_risk = False
        if retrieval_context and len(retrieval_context.strip()) > 50:
            # 简化版：提取回复中的数字/ID类关键信息，检查是否在检索上下文中存在
            ids_in_response = set(re.findall(r"(ORD|REF|PRD)-[A-Z0-9]+", sanitized))
            for id_token in ids_in_response:
                if id_token not in retrieval_context:
                    hallucination_risk = True
                    logger.warning(f"[L3] 幻觉风险: ID {id_token} 未在检索上下文中出现")
                    break

        # 4. Topic 边界守卫（可选 - 检测是否脱离电商主题）
        # 目前暂不主动拦截，仅记录

        return GuardrailResult(
            passed=True,  # PII 脱敏后通过，毒性等前置已拦截
            sanitized_content=sanitized,
            meta={
                "pii_masked": pii_masked,
                "hallucination_risk": hallucination_risk,
            },
        )


# ============================================================
# 速率限制（可选）
# ============================================================

class RateLimiter:
    """简单的内存级速率限制（生产环境建议使用 Redis）"""

    def __init__(self, max_requests: int = 10, window_seconds: int = 60):
        self.max_r = max_requests
        self.window = window_seconds
        self._buckets: dict[str, list[float]] = {}  # sid -> timestamps

    def check(self, session_id: str) -> GuardrailResult:
        now = time.time()
        bucket = [t for t in self._buckets.setdefault(session_id, []) if now - t < self.window]
        if len(bucket) >= self.max_r:
            return GuardrailResult(
                passed=False,
                reason=f"请求过于频繁，请稍后重试（{self.window}秒内最多{self.max_r}次）",
                severity="error",
                meta={"type": "rate_limited"},
            )
        bucket.append(now)
        self._buckets[session_id] = bucket
        return GuardrailResult(passed=True)


# ============================================================
# 全局单例
# ============================================================

input_guard = InputGuardrail()
execution_guard = ExecutionGuardrail()
output_guard = OutputGuardrail()
rate_limiter = RateLimiter(max_requests=15, window_seconds=60)
