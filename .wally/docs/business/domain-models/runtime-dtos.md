---
kind: domain-model
scope: runtime-dtos
status: draft
origin: generated
source_paths: [server/models.py, server/main.py, server/monitor.py, web/app.js]
symbols: [AgentCreate, AgentUpdate, HealthStatus, CommandRequest, CommandResponse, SystemStats, list_agents, get_stats]
upstream: [business/domain-models/index.md, contracts/api-reference.md]
downstream: [architecture/api-service.md]
---

# 运行期 DTO 字段字典

本页覆盖不落盘的瞬态模型：`AgentCreate`/`AgentUpdate` 入参、`HealthStatus` 探活结果、`CommandRequest`/`CommandResponse` 命令契约、`SystemStats` 统计响应。全部定义于 `server/models.py`，无 Pydantic `model_validator`，仅依赖字段类型强转。

## 1. 入参 DTO 精确字段字典

| 模型 / 使用路由 | 字段 | 类型 | 必填 / 默认值 | 约束与生效情况 | 定义锚点 |
|---|---|---|---|---|---|
| `AgentCreate` → `POST /api/agents`（`server/main.py:84`） | `name` | `str` | 必填 | 无服务端长度校验；前端 `required`（`web/index.html:62`） | `server/models.py:30` |
| `AgentCreate` | `type` | `AgentType` | `openclaw` | 四值枚举，非法值由 Pydantic 返回 422 | `server/models.py:20-25` |
| `AgentCreate` | `url` | `str` | 必填 | 无 URL 合法性校验 | `server/models.py:32` |
| `AgentCreate` | `api_key`、`enabled`、`metadata` | `str`、`bool`、`dict` | `""`、`true`、`{}` | 原样进入 `Agent` 并落盘 | `server/models.py:33-35` |
| `AgentUpdate` → `PUT /api/agents/{agent_id}`（`server/main.py:99`） | `name`、`type`、`url`、`api_key`、`enabled`、`metadata` | 各自 `Optional` | 全部 `None` | `model_dump(exclude_unset=True)` 只覆盖显式传入键（`server/registry.py:91-94`） | `server/models.py:43-50` |
| `CommandRequest` → `POST /api/agents/{agent_id}/command`（`server/main.py:135`） | `command` | `str` | 必填 | 直接作为下游 `/execute` 请求体 | `server/models.py:75`、`server/main.py:148` |
| `CommandRequest` | `timeout` | `int` | `60` | 同时作为 `httpx.AsyncClient` 超时（`server/main.py:145`）；前端上限 300 秒仅浏览器侧（`web/index.html:105`） | `server/models.py:76` |
| `CommandRequest` | `async_execute` | `bool` | `false` | **声明但未被读取**：`send_command` 全程同步，前端固定传 `false`（`web/app.js:68`） | `server/models.py:77`、`server/main.py:135-180` |

## 2. 出参 DTO 精确字段字典

| 模型 | 字段 | 类型 | 实际取值来源 | 定义锚点 |
|---|---|---|---|---|
| `HealthStatus` | `agent_id` | `str` | 入参 Agent 的 `id` | `server/models.py:66`、`server/monitor.py:54` |
| `HealthStatus` | `status` | `AgentStatus` | `check_agent` 的判定结果或 `_disabled_agent` 的 `OFFLINE` | `server/models.py:67`、`server/monitor.py:31-46` |
| `HealthStatus` | `response_time_ms` | `float \| None` | `(utcnow - start_time).total_seconds() * 1000`；禁用 Agent 分支不填，为 `None` | `server/models.py:68`、`server/monitor.py:48` |
| `HealthStatus` | `error` | `str \| None` | 探活异常字符串，在线时为 `None` | `server/models.py:69`、`server/monitor.py:36-46` |
| `HealthStatus` | `timestamp` | `datetime` | 构造时 `utcnow` | `server/models.py:70` |
| `CommandResponse` | `agent_id`、`command_id` | `str` | 路径入参与 `uuid4()[:8]`（`server/main.py:142`） | `server/models.py:82-83` |
| `CommandResponse` | `status` | `str` | 仅四种字面量：`success`、`error`、`timeout`、`error`（`server/main.py:156-179`） | `server/models.py:84` |
| `CommandResponse` | `result` | `Any \| None` | 下游 `/execute` 的 `response.json()` 原样透传；非 200 时不填 | `server/models.py:85`、`server/main.py:152-157` |
| `CommandResponse` | `error` | `str \| None` | `HTTP ` 加状态码、`Command execution timeout` 或 `str(e)` | `server/models.py:86`、`server/main.py:164-179` |
| `CommandResponse` | `execution_time_ms` | `float \| None` | **声明但从未赋值**，服务端所有响应恒为 `None` | `server/models.py:87` |
| `SystemStats` | `total_agents` / `online_agents` / `offline_agents` / `busy_agents` / `error_agents` | `int` | `AgentRegistry.get_stats` 计数；`busy_agents` 恒为 0 | `server/models.py:92-96`、`server/registry.py:119-128` |
| `SystemStats` | `uptime_seconds` | `float` | `time.time() - start_time`，自模块导入起算（`server/main.py:31`、`server/main.py:195`） | `server/models.py:97` |

## 3. DTO → 前端消费映射

| 前端函数 | 消费字段 | 行为 |
|---|---|---|
| `fetchAgents` / `renderAgents`（`web/app.js:9-15`、`web/app.js:102-134`） | `id`、`name`、`type`、`url`、`status`、`health_check_count`、`metadata.description`、`api_key` | 卡片渲染；`escapeHtml` 防注入（`web/app.js:147-152`） |
| `fetchStats` / `updateStats`（`web/app.js:17-23`、`web/app.js:86-92`） | `total_agents`、`online_agents`、`offline_agents`、`error_agents`、`uptime_seconds` | 五个统计卡；`busy_agents` 未在 UI 展示 |
| `checkAgentHealth`（`web/app.js:190-197`） | `status`、`response_time_ms`、`error` | `alert` 弹出探活详情 |
| 命令表单提交（`web/app.js:235-253`） | `status`、`result`、`error` | JSON 字符串写入 `pre#commandOutput` |

## 4. 字段增删改共变清单（Agent Co-Change Playbook）

1. 改动 `AgentCreate`/`AgentUpdate` → 同步前端表单 `agentForm` 提交体（`web/app.js:210-219`）与编辑回填（`web/app.js:161-173`）。
2. 启用 `async_execute` 或 `execution_time_ms` → 需同时改 `send_command` 的编排（`server/main.py:135-180`）、前端提交体（`web/app.js:68`）与结果渲染（`web/app.js:245-252`）。
3. 新增 `HealthStatus` 字段 → 同步 `check_agent` 构造（`server/monitor.py:53-59`）、`_disabled_agent` 构造（`server/monitor.py:74-78`）与前端弹窗（`web/app.js:193`）。
4. 新增 `SystemStats` 字段 → 同步 `get_stats`（`server/main.py:189-196`）、前端统计卡 DOM（`web/index.html:16-37`）与 `updateStats`（`web/app.js:86-92`）。

实体主模型的逐字段定义见 [Agent 实体字段字典](agent.md)，端点级 Schema 见 [入向接口契约全集](../../contracts/api-reference.md)。
