---
kind: workflow
scope: WF-03
status: draft
origin: generated
source_paths: [server/main.py, server/models.py, server/registry.py, web/app.js, web/index.html]
symbols: [send_command, CommandRequest, CommandResponse, sendCommand, get_agent]
upstream: [business/index.md, contracts/api-reference.md]
downstream: [integrations/downstream/agent-executor.md, business/domain-models/runtime-dtos.md]
---

# `WF-03 · 命令下发同步链`

触发条件为前端在命令模态框提交；业务目标是把一条字符串命令转发到目标 Agent 的 `/execute` 端点并把下游响应包装成 `CommandResponse`。执行形态为**纯同步阻塞**：handler 内 `await httpx`，事件循环在最长 60 秒内被该请求占用，无队列、无任务 ID 持久化、无状态变更。

## 1. 符号级端到端执行调用树（End-to-End Symbolic Call Tree）

```text
Trigger: web/app.js:235 commandForm submit
  └─ web/app.js:64 sendCommand(agentId, command, timeout)
       └─ web/app.js:65 POST /api/agents/{agentId}/command
            body = {command, timeout, async_execute: false}  [web/app.js:68]
            └─ server/main.py:135 send_command(agent_id, command: CommandRequest)
                 ├─ server/models.py:73-77 CommandRequest 校验 command 必填、timeout 默认 60
                 ├─ server/main.py:138 registry.get(agent_id) -> server/registry.py:77-79
                 │    └─ [not found] server/main.py:140 raise HTTPException(404)
                 ├─ server/main.py:142 command_id = uuid4()[:8]
                 ├─ server/main.py:145 AsyncClient(timeout=command.timeout)
                 ├─ server/main.py:146-149 POST {agent.url}/execute json={"command": command.command}
                 │    ├─ [status==200] server/main.py:152 result = response.json()
                 │    │    └─ server/main.py:153-158 CommandResponse(status="success", result=result)
                 │    ├─ [status!=200] server/main.py:160-165 CommandResponse(status="error", error="HTTP {code}")
                 │    ├─ [TimeoutException] server/main.py:167-173 CommandResponse(status="timeout", error="Command execution timeout")
                 │    └─ [other Exception] server/main.py:174-180 CommandResponse(status="error", error=str(e))
                 └─ [return] HTTP 200 + CommandResponse（所有分支均为 200）
       └─ web/app.js:245-252 JSON.stringify(result) 写入 pre#commandOutput
```

## 2. 分阶段业务规则与分支判定表（Exact Code Rules & Thresholds）

| 阶段 | 负责函数（`路径:行号`） | 精确布尔条件 / 校验规则 / 阈值常量 | 命中分支行为 | 状态或数据副作用 |
|---|---|---|---|---|
| 入参校验 | `CommandRequest`（`server/models.py:73-77`） | `command: Field(...)` 必填；`timeout` 默认 60；`async_execute` 默认 false | 非法 → 422 | 无 |
| 资源存在性 | `send_command`（`server/main.py:138-140`） | `if not agent` | 抛 404 | 无 |
| 下游成功 | `send_command`（`server/main.py:151`） | `response.status_code == 200` | `status="success"`，`result=response.json()` | 无写盘 |
| 下游拒绝 | `send_command`（`server/main.py:159-165`） | `status_code != 200` | `status="error"`，`error="HTTP {code}"` | 无写盘 |
| 命令超时 | `send_command`（`server/main.py:167-173`） | `httpx.TimeoutException`，阈值 `command.timeout` | `status="timeout"` | 无写盘 |
| 通用异常 | `send_command`（`server/main.py:174-180`） | 含 JSON 解析失败在内任意 `Exception` | `status="error"`，`error=str(e)` | 无写盘 |
| 异步开关 | 无读取点 | `async_execute` 字段存在但从未被读取（`server/main.py:135-180`） | 永远同步等待 | 无 |
| 前端超时上限 | `web/index.html:105` | `min="1" max="300"` | 仅浏览器侧约束，服务端无上限校验 | 无 |

## 3. 实体状态机与合法迁移约束

本流程**不产生有状态实体**：`Agent.status` 在命令链中不被修改（`send_command` 不调用 `update_status`，`server/main.py:135-180`），`CommandResponse` 是一次性响应 DTO，无持久化、无 ID 索引（`command_id` 仅出现在响应中，`server/main.py:142`）。

```mermaid
stateDiagram-v2
    [*] --> queued: 前端提交 commandForm
    queued --> awaiting: httpx POST /execute
    awaiting --> success: HTTP 200
    awaiting --> error: 非 200 / 其他异常
    awaiting --> timeout: TimeoutException
    success --> [*]: 返回 CommandResponse
    error --> [*]: 返回 CommandResponse（HTTP 仍为 200）
    timeout --> [*]: 返回 CommandResponse（HTTP 仍为 200）
```

- **不可违反的约束**：下游 `/execute` 的响应体整体透传为 `result`（`server/main.py:152-157`），不做字段筛选；因此响应结构完全由外部 Agent 决定，本仓无契约约束。

## 4. 幂等、并发互斥与异常补偿回滚表

| 边界 / 故障场景 | 源码检测条件（`路径:行号`） | 保护/回滚/降级动作 |
|---|---|---|
| 重复提交同一命令 | 无去重（`command_id` 每次新生成，`server/main.py:142`） | 不幂等：两次提交产生两个 ID，下游收到两次请求 |
| 下游超时 | `httpx.TimeoutException`（`server/main.py:167`） | 返回 `status="timeout"`，**不重试、不回滚**，下游可能已部分执行 |
| 下游返回非 JSON | `response.json()` 抛异常（`server/main.py:152`） | 落入通用 `except`，`status="error"`，`error=str(e)` |
| 事件循环阻塞 | `await` 阻塞最长 60s（`server/main.py:145`） | 无 `to_thread`、无 202 队列；期间其他请求仍由同一事件循环处理但网络等待本身异步，**真正阻塞点是 `response.json()` 与同步代码**，需评估长命令场景 |
| 前端误判成功 | `web/app.js:70` 仅检查 `response.ok` | 业务失败仍以 HTTP 200 返回，前端把 `status="error"` 的响应当成成功渲染；修复需读 `result.status` |
| 无 Agent 实例 | `registry.get` 返回 None（`server/main.py:138`） | 404，前端 `sendCommand` 抛 `Command failed`（`web/app.js:73`） |

## 5. 共变耦合与修改清单（Agent Co-Change Playbook）

1. 修改命令请求字典：改 `server/main.py:148` 的 `json` → 同步 `CommandRequest`（`server/models.py:73-77`）→ 前端提交体（`web/app.js:64-69`、`web/app.js:235-240`）→ [agent-executor 契约](../integrations/downstream/agent-executor.md)。
2. 启用 `async_execute`：需改 `send_command` 编排为投递后台任务并返回 202 + task_id（当前无任务基础设施），同步前端结果渲染（`web/app.js:245-252`）与 [运行期 DTO 字段字典](domain-models/runtime-dtos.md)。
3. 填充 `execution_time_ms`：该字段声明于 `server/models.py:87` 但从未赋值；启用需在 `send_command` 起止打点。
4. 修复前端判定：`web/app.js:70-73` 必须解析 `result.status`，不能只看 `response.ok`。
5. 必跑验证：启动服务后发一条正常命令与一条指向不可达 Agent 的命令，确认 `success`/`error`/`timeout` 三态；本仓无自动化测试，命令见 [构建启动与单测验证手册](../operations/dev-and-test.md)。

流程总表见 [业务能力与核心流程总清单](index.md)；下游解包规则见 [agent-executor 下游契约](../integrations/downstream/agent-executor.md)。
