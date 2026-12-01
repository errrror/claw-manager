---
kind: component
scope: manager-http-api
status: draft
origin: generated
source_paths: [server/main.py, server/models.py, web/app.js]
symbols: [app, lifespan, load_config, list_agents, create_agent, get_agent, update_agent, delete_agent, get_agent_health, get_all_health, send_command, get_stats]
upstream: [contracts/api-reference.md]
downstream: [integrations/downstream/agent-executor.md, architecture/data-and-adapter.md]
---

# `manager-http-api`（FastAPI 接入组件）

基于 FastAPI 0.109.0 的单文件接入层，`app` 实例创建于 `server/main.py:68-73`，挂载 12 条路由，无 APIRouter、无中间件、无鉴权依赖、无全局异常处理器。所有 handler 为 `async def`，但内部只有探活与命令两条链包含 `await` 网络 IO。

## 1. 请求处理洋葱链（Dispatch Call Tree）

```text
Incoming Request (HTTP/1.1 :8080)
  ├─ [1. 框架解析] Pydantic response_model / body model 校验 -> 非法返回 422
  ├─ [2. auth/acl] 未实现：无中间件、无 Depends、无 Header 提取
  ├─ [3. 资源存在性] registry.get(id) -> 未命中 raise HTTPException(404)
  ├─ [4. 执行] 协程直出（CRUD/统计）| await httpx 下游探活/命令（阻塞事件循环）
  └─ [5. error-map] 未实现全局 handler：下游异常在 handler 内部吞成 200 响应体字段
```

## 2. 路由分组与并发执行模型表

| 路由组前缀 | 端点数 | 鉴权依赖 | 并发 / IO 模型 | 关联读缓存失效动作 | 下游模块 |
|---|---|---|---|---|---|
| `/api/agents` | 5 | 无 | 同步协程，直接读写进程内字典；写操作触发 YAML 全量落盘 | 无缓存层，无需失效 | [注册表组件](data-and-adapter.md) |
| `/api/agents/{id}/health` | 1 | 无 | `await HealthMonitor.get_health` → `httpx.AsyncClient.get`，阻塞当前请求直到下游返回或超时 | 状态仅写内存 | [巡检 Worker](async-job-worker.md)、[agent-executor 契约](../integrations/downstream/agent-executor.md) |
| `/api/health` | 1 | 无 | `asyncio.gather` 并发扇出全部启用 Agent 的探活 | 状态仅写内存 | [巡检 Worker](async-job-worker.md) |
| `/api/agents/{id}/command` | 1 | 无 | `await httpx.AsyncClient.post`，最长阻塞 `command.timeout`（默认 60s）；`async_execute` 未实现 | 无 | [agent-executor 契约](../integrations/downstream/agent-executor.md) |
| `/api/stats` | 1 | 无 | 同步聚合内存字典 | 无 | [注册表组件](data-and-adapter.md) |
| 静态资源 `/`、`/style.css`、`/app.js` | 3 | 无 | `FileResponse` 直出；`/style.css` 目标文件缺失 | 无 | [前端组件](ui-and-cli.md) |

## 3. 应用生命周期与启动装配树

```text
server/main.py:221 if __name__ == "__main__" -> uvicorn.run(host="0.0.0.0", port=8080)
  └─ server/main.py:45 lifespan(app) [asynccontextmanager]
       ├─ [1. config] server/main.py:36 load_config() -> 读 config.yaml
       ├─ [2. registry] server/main.py:52 AgentRegistry(config.yaml) -> 载入 agents[]
       ├─ [3. monitor] server/main.py:54-59 HealthMonitor(interval, timeout)
       ├─ [4. start] server/main.py:60 monitor.start() -> asyncio.create_task(_monitor_loop)
       ├─ [yield] 处理请求
       └─ [5. shutdown] server/main.py:65 monitor.stop() -> cancel 守护任务
```

- **模块导入副作用**：`server/main.py:20` 执行 `sys.path.insert(0, parent)` 以支持直接运行脚本；`start_time` 在模块导入时置位（`server/main.py:31`），故 uptime 从导入起算而非首次请求。
- **包导出**：`server/__init__.py:5-8` 重导出 `app` 与四个核心类，`__all__` 见 `server/__init__.py:10`。

## 4. 核心源码文件与符号表

| 源码文件 | 核心符号（`行号`） | 职责边界 |
|---|---|---|
| `server/main.py` | `app`（`:68`）、`lifespan`（`:45`）、`load_config`（`:36`）、9 个 API handler（`:78-196`）、3 个静态 handler（`:201-216`） | 路由注册、参数校验、下游调用编排、错误包装 |
| `server/models.py` | `AgentCreate`（`:38`）、`AgentUpdate`（`:43`）、`CommandRequest`（`:73`）、`CommandResponse`（`:80`）、`SystemStats`（`:90`） | 入/出向 Schema，唯一校验层 |
| `web/app.js` | `fetchAgents`（`:9`）、`createAgent`（`:25`）、`sendCommand`（`:64`）、`checkHealth`（`:76`） | 前端调用方，10 秒轮询（`web/app.js:262`） |

## 5. 上下游调用关系

- **上游调用方**：原生前端 `web/app.js`（`API_BASE='/api'`，`web/app.js:3`）、被管端 `AgentClient`（`agent/client.py:41`、`83`、`95`）、任意无鉴权 HTTP 客户端。
- **下游被调模块**：仓内 [注册表与底座](data-and-adapter.md)、[巡检 Worker](async-job-worker.md)；外部封装见 [集成总览](../integrations/index.md)。

## 6. 共变耦合与新增接口清单（Agent Co-Change Playbook）

1. 定义请求/响应 Schema：`server/models.py`（当前无 `model_validator`）。
2. 注册路由并绑定鉴权依赖：`server/main.py`（新增阻塞 IO **必须**用 `asyncio.to_thread` 卸载，当前 `send_command` 的 60s `await` 会卡死事件循环）。
3. 检查是否需要写后失效：当前无缓存层；若引入缓存，写端点 `create_agent`/`update_agent`/`delete_agent` 都要接入失效函数。
4. 同步异常映射：`server/main.py` 无全局 handler，新增错误需显式 `HTTPException` 或在 handler 内包装。
5. 更新 [入向接口契约全集](../contracts/api-reference.md) 并用 `curl` 或前端手工冒烟（本仓无自动化测试）。

完整端点参数字典见 [入向接口契约全集](../contracts/api-reference.md)；错误语义见 [错误码字典](../contracts/error-codes.md)。
