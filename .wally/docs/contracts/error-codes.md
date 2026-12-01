---
kind: error-dict
scope: error-codes
status: draft
origin: generated
source_paths: [server/main.py, server/monitor.py, server/registry.py, agent/client.py]
symbols: [HTTPException, check_agent, send_command, register, get_agent_health, _monitor_loop]
upstream: [contracts/api-reference.md, integrations/index.md]
downstream: [operations/runbook-and-observability.md]
---

# 错误码、异常传播与降级标识字典

本仓无自定义异常类、无统一错误码枚举、无全局异常处理器。仅存在两类 HTTP 错误（404、Pydantic 422）与多条以字符串字面量表达的「软失败」状态；绝大多数下游故障被吞成 HTTP 200 响应体字段。

## 1. 异常捕获与协议状态映射规则

| 边界位置（`路径:行号`） | 捕获的内部异常类型 | 映射后的对外状态码 / 错误结构 | 是否阻断写盘或重试 |
|---|---|---|---|
| `server/main.py:95`、`104`、`112`、`123`、`140` | 资源未命中（`if not agent`，底层 `server/registry.py:77-79`） | `HTTPException(404, detail="Agent not found")` | 阻断当前请求，不写盘 |
| `server/registry.py:108-115` | 探活状态写入 | 无 HTTP 错误，仅改内存状态字段 | 不写盘、不重试 |
| Pydantic 路由参数解析 | `RequestValidationError` | FastAPI 自动 `422`，无自定义 handler | 阻断进入 handler |
| `server/monitor.py:38-46` | `httpx.TimeoutException` / `httpx.ConnectError` / `Exception` | 不抛 HTTP 异常，转成 `AgentStatus.OFFLINE/ERROR` + `HealthStatus.error` 字符串 | 不重试；状态仅写内存 |
| `server/main.py:167-180` | `httpx.TimeoutException` / `Exception` | 不抛 HTTP 异常，转成 `CommandResponse.status="timeout"/"error"` + `error` 字符串，HTTP 仍为 200 | 无重试 |
| `agent/client.py:61-63`、`84-85`、`98-99` | 任意 `Exception` | 仅 `print` 错误，函数返回 `False` 或 `None` | 无重试；注册失败后 `start` 继续启动心跳 |

---

## 2. 对外接口与领域层错误全表

| 错误码 / 异常类型 / 关键错误前缀 | 状态码 | 产出函数与精确源码行 | 精确触发条件 | 调用方或排障处置动作 |
|---|---|---|---|---|
| `Agent not found` | `404` | `get_agent`（`server/main.py:95`）、`update_agent`（`server/main.py:104`）、`delete_agent`（`server/main.py:112`）、`get_agent_health`（`server/main.py:123`）、`send_command`（`server/main.py:140`） | `registry.get/delete` 返回假值 | 先 `GET /api/agents` 确认 ID 存在 |
| Pydantic 422 | `422` | FastAPI 自动（`server/main.py:84`、`99`、`135` 的 body 模型） | 必填字段缺失、枚举值非法、类型不匹配 | 检查 `AgentCreate`/`AgentUpdate`/`CommandRequest` 字段（`server/models.py`） |
| `HTTP {code}`（`HealthStatus.error`） | 200 | `check_agent`（`server/monitor.py:36`） | 下游 `/health` 返回非 200 | 查外部 Agent 服务状态 |
| `Connection timeout` | 200 | `check_agent`（`server/monitor.py:40`） | `httpx.TimeoutException` | 核对 `monitoring.timeout_seconds`（`server/main.py:58`） |
| `Connection failed` | 200 | `check_agent`（`server/monitor.py:43`） | `httpx.ConnectError` | 核对 `Agent.url` 是否可达 |
| `Agent is disabled` | 200 | `_disabled_agent`（`server/monitor.py:77`） | `agent.enabled == false`（`server/monitor.py:65`） | 用 `PUT /api/agents/{id}` 置 `enabled=true` |
| `HTTP {code}`（`CommandResponse.error`） | 200 | `send_command`（`server/main.py:164`） | 下游 `/execute` 非 200 | 读取 `CommandResponse.result` 或 `error` |
| `Command execution timeout` | 200 | `send_command`（`server/main.py:172`） | `httpx.TimeoutException` | 调大 `CommandRequest.timeout`（上限前端为 300，`web/index.html:105`） |
| `str(e)`（通用异常） | 200 | `send_command`（`server/main.py:179`）、`check_agent`（`server/monitor.py:46`） | 含 JSON 解析失败在内的任意异常 | 查看异常字符串原文 |
| `Registration failed: {code}` | 客户端打印 | `AgentClient.register`（`agent/client.py:58`） | 注册响应非 200 | 核对 `--server` 与 `--name` |
| `Registration error: {e}` | 客户端打印 | `AgentClient.register`（`agent/client.py:62`） | 注册请求抛异常 | 核对网络与服务端存活 |
| `Heartbeat error: {e}` / `Status report error: {e}` | 客户端打印 | `agent/client.py:85`、`agent/client.py:99` | 心跳或状态上报异常 | 非致命，心跳循环继续 |
| `Monitor error: {e}` | 服务端 stdout | `HealthMonitor._monitor_loop`（`server/monitor.py:86`） | `check_all` 内部未捕获异常 | 守护循环在 `sleep(interval)` 后继续 |

---

## 3. 下游错误码 → 本仓错误翻译矩阵（Downstream Error Translation）

| 下游系统 | 下游原始错误码 / HTTP 状态 | 本仓拦截位置（`路径:行号`） | 翻译后的本仓错误码 / 降级返回值 |
|---|---|---|---|
| `agent-executor` `/health` | `200` | `server/monitor.py:31` | `AgentStatus.ONLINE`，`error=None` |
| `agent-executor` `/health` | 非 `200` | `server/monitor.py:34-36` | `AgentStatus.ERROR`，`error="HTTP {code}"` |
| `agent-executor` `/health` | `httpx.TimeoutException` | `server/monitor.py:38-40` | `AgentStatus.OFFLINE`，`error="Connection timeout"` |
| `agent-executor` `/health` | `httpx.ConnectError` | `server/monitor.py:41-43` | `AgentStatus.OFFLINE`，`error="Connection failed"` |
| `agent-executor` `/execute` | `200` | `server/main.py:151-158` | `CommandResponse.status="success"`，`result=response.json()` |
| `agent-executor` `/execute` | 非 `200` | `server/main.py:159-165` | `CommandResponse.status="error"`，`error="HTTP {code}"` |
| `agent-executor` `/execute` | `httpx.TimeoutException` | `server/main.py:167-173` | `CommandResponse.status="timeout"`，`error="Command execution timeout"` |
| `manager-api` `/api/agents` | 非 `200` | `agent/client.py:57-59` | 打印 `Registration failed`，返回 `False` |

---

## 4. 后台异步任务失败与优雅降级标识表

本仓无 `degraded`、`reason` 等结构化降级字段；降级以字符串字面量与状态枚举表达。

| 标识字符串字面量 | 产出位置（`路径:行号`） | 触发条件 | 系统自动兜底行为 |
|---|---|---|---|
| `"Agent is disabled"` | `server/monitor.py:77` | `enabled=false` | 返回 `OFFLINE` 且不发网络请求 |
| `"Connection timeout"` / `"Connection failed"` | `server/monitor.py:40`、`server/monitor.py:43` | 探活网络异常 | 标记 `OFFLINE`，不阻断其他 Agent 探活 |
| `"Command execution timeout"` | `server/main.py:172` | 命令超时 | 返回 `status="timeout"`，不写盘、不重试 |
| `"Failed to register, will retry..."` | `agent/client.py:129` | 注册返回 `False` | **仅打印提示，实际不重试**，随后仍启动心跳循环 |
| `"Executed: "` | `agent/client.py:110` | `execute_command` 被调用（当前无调用点） | 返回模拟成功响应，不代表真实命令执行 |

---

## 5. 共变耦合与修改清单（Agent Co-Change Playbook）

1. 新增错误字面量：改产出处 → 同步本页第 2/4 节 → 核对前端消费（`web/app.js:136-145` 状态映射、`web/app.js:245-252` 命令结果渲染）→ 更新 [排障 Runbook](../operations/runbook-and-observability.md)。
2. 引入统一异常体系：需新增全局 `@app.exception_handler`（当前 `server/main.py:68-73` 无注册点），并逐一迁移 `server/main.py` 的 5 处显式 404 与 `server/monitor.py` 的状态转换。
3. **软失败陷阱**：命令与探活的业务失败都返回 HTTP 200，调用方只看 `response.ok` 会误判成功（`web/app.js:70-73`）；新调用方必须解析 `status` 字段。
4. **无单测兜底**：本仓无测试目录，错误分支改动需按 [构建启动与单测验证手册](../operations/dev-and-test.md) 手工构造下游异常验证。

下游字典契约见 [agent-executor 下游契约](../integrations/downstream/agent-executor.md) 与 [manager-api 下游契约](../integrations/downstream/manager-api.md)。
