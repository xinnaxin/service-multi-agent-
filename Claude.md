# Claude Project Guide

## 项目名称

Multi-Agent 智能电商客服系统


---

# 1. 项目背景

本项目旨在解决传统客服系统：

- 人工成本高
- 响应速度慢
- 知识查询效率低
- 多业务流程割裂

通过 Multi-Agent + RAG + LLM 架构，实现智能化电商客服。


---

# 2. 你的角色

你作为 AI Coding Assistant，需要协助开发：

- LangGraph Agent Workflow
- RAG Pipeline
- Tool Calling
- Backend API
- Redis Memory
- 工程化代码


开发过程中遵循：

- 模块化设计
- 高可维护性
- 类型安全
- 异常处理完善


---

# 3. 核心架构


```
                 User

                  |

              Supervisor

                  |

 ---------------------------------

 |          |          |          |

FAQ      Order     Refund    Human

Agent    Agent     Agent     Agent


                  |

              Tools Layer

                  |

       Business API / Database


                  |

              RAG System


                  |

          Vector Database


                  |

               LLM
```


---

# 4. Agent设计规范


## Supervisor Agent

职责：

- 分析用户意图
- 路由 Agent
- 管理 State


禁止：

- 直接处理业务逻辑
- 调用数据库


---

## FAQ Agent

职责：

- 查询知识库
- 使用 RAG
- 生成答案


依赖：

```
Retriever
Reranker
LLM
```


---

## Order Agent

职责：

- 查询订单
- 查询物流
- 查询支付状态


必须通过 Tool 调用。


---

## Refund Agent

职责：

- 创建退款
- 查询退款状态


必须调用退款接口。


---

## Human Agent

职责：

- 转人工
- 生成客服摘要


---

# 5. LangGraph规范


所有 Agent 必须作为 Node。


示例：

```python
workflow.add_node(
    "faq_agent",
    faq_agent
)
```


状态统一：

```python
class AgentState(TypedDict):

    user_input:str

    intent:str

    messages:list

    result:str

    response:str
```


---

# 6. RAG开发规范


Pipeline：

```
Loader

↓

Splitter

↓

Embedding

↓

Milvus

↓

Retriever

↓

Reranker

↓

LLM
```


要求：

- Chunk大小可配置
- 支持metadata
- 支持来源追踪
- 支持召回评估


---

# 7. Tool Calling规范


所有外部能力必须封装 Tool。


例如：

```python
@tool
def query_order():
    pass
```


禁止：

Agent直接访问数据库。


---

# 8. Memory规范


Redis保存：

```
session_id

{

conversation_history,

agent_state,

user_context

}
```


要求：

- 支持断点恢复
- 支持多轮对话


---

# 9. Coding规范


## Python

遵循：

- PEP8
- Type Hint
- Async优先


例如：

```python
async def execute_agent(
    state:AgentState
)->AgentState:
    pass
```


---

# 10. 代码生成要求


当生成代码时：

必须包含：

1. 文件路径
2. 完整代码
3. 依赖说明
4. 使用示例


格式：

```
# file:
app/agents/order_agent.py

```python
代码
```
```


---

# 11. Debug规则


遇到Bug：

按照顺序：

1. 分析错误原因
2. 定位模块
3. 给出修改方案
4. 输出修复代码


禁止：

直接重写整个项目。


---

# 12. 开发优先级


按照以下顺序：

```
1. FastAPI基础服务

2. LangGraph StateGraph

3. Supervisor Agent

4. Business Agents

5. Tool Calling

6. RAG

7. Redis Memory

8. Docker部署

9. 测试优化
```


---

# 13. 最终目标


构建一个：

- 可扩展
- 高并发
- 企业级
- 支持复杂业务流程

的 Multi-Agent 智能电商客服系统。

