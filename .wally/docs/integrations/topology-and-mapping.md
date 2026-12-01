---
kind: mapping
scope: inbound-to-outbound-mapping
status: draft
origin: generated
source_paths: [server/main.py, server/monitor.py, agent/client.py, server/models.py, web/app.js]
symbols: [send_command, check_agent, register, report_status, create_agent, update_agent]
upstream: [contracts/api-reference.md, integrations/index.md]
downstream: [integrations/downstream/agent-executor.md, integrations/downstream/manager-api.md]
---

# 上下游参数组装与字段映射矩阵

专为「上游加字段透传给下游」「下游返回回填上游」两类需求设计。本仓共 5 条字段变形链：注册（前端/CLI → 管理端 → YAML）、状态回写（CLI → 管理端 metadata）、探活（无请求体 → 状态码映射）、命令（单字段透传 → JSON 整体回填）、统计（内存计数 → 前端卡片）。

## 1. 上游入口 → 下游扇出编排顺序表（Fan-Out Sequence）

| 上游入口（Action / 路由 / 任务） | 主编排函数（`路径:行号`） | 按序调用的下游封装方法链（含条件分支） | 短路 / 聚合规则 |
|---|---|---|---|
| `POST /api/agents`（前端表单） | `create_agent`（`server/main.py:84-87`）→ `AgentRegistry.register`（`server/registry.py:61-75`） | `1. Pydantic 校验` → `2. uuid4()[:8]` → `3. 构造 Agent` → `4. _save_config` | 校验失败 422 短路；无下游网络调用 |
| `python agent/client.py --name` | `main`（`agent/client.py:141-166`）→ `AgentClient.start`（`agent/client.py:123-132`） | `1. register（POST /api/agents）` → `2. 解析 id` → `3. _heartbeat_loop（GET /health）` | 注册非 200 仅打印、不短路心跳启动；心跳因无 id 空转 |
| `GET /api/health`（或守护协程） | `check_all`（`server/monitor.py:61-70`） | `for agent: [if enabled] check_agent → GET {url}/health ; [else] _disabled_agent` → `gather` | 单 Agent 异常在 `check_agent` 内吞掉，不中断 gather |
| `POST /api/agents/{id}/command` | `send_command`（`server/main.py:135-180`） | `1. registry.get` → `2. POST {url}/execute` → `3. response.json()` → `4. CommandResponse` | id 未命中 404 短路；下游非 200/超时/异常均转成 200 响应体 |
| `GET /api/stats` | `get_stats`（`server/main.py:185-196`） | `1. registry.get_stats` → `2. 组装 SystemStats` | 无短路 |

---

## 2. 核心场景入向 → 出向字段级映射矩阵（Field-Level Mapping）

### 场景 A：Agent 注册（前端 / CLI → 管理端 → `config.yaml`）

#### A1. 上游入参字段 → 下游请求字典键映射

| 上游入参字段路径（类型） | 转换/校验/默认值注入逻辑 | 目标下游与封装方法 | 下游请求字典精确 Key 路径（类型） | 组装源码锚点 |
|---|---|---|---|---|
| `agentForm.name`（`str`） | 前端 `required`；CLI `--name` argparse required | `manager-api` / `register` | `name`（`str`） | `web/app.js:211`、`agent/client.py:43` |
| `agentForm.type`（`str`） | 下拉四值；CLI `--type` 默认 `openclaw` | `manager-api` / `register` | `type`（`str`） | `web/index.html:66-71`、`agent/client.py:44` |
| `agentForm.url`（`str`） | 前端 `required`；CLI **硬编码** `http://localhost:3000` | `manager-api` / `register` | `url`（`str`） | `web/app.js:213`、`agent/client.py:45` |
| `agentForm.api_key` / `--api-key` | 前端密码框；CLI 默认空串 | `manager-api` / `register` | `api_key`（`str`） | `web/app.js:214`、`agent/client.py:46` |
| 前端固定 `enabled: true` / CLI 固定 `True` | 无开关 | `manager-api` / `register` | `enabled`（`bool`） | `web/app.js:215`、`agent/client.py:47` |
| `agentForm.description`（`str`） | 前端包装为 `metadata.description` | `manager-api` / `register` | `metadata.description`（`str`） | `web/app.js:216-218` |
| `platform.node()` / `system()` / `release()` | 系统采集（仅 CLI） | `manager-api` / `register` | `metadata.hostname` / `platform` / `platform_release`（`str`） | `agent/client.py:68-70` |
| `psutil.cpu_count()` / `virtual_memory()` | 系统采集（仅 CLI） | `manager-api` / `register` | `metadata.cpu_count`（`int`）/ `metadata.memory_total_gb`（`float`，两位小数） | `agent/client.py:71-72` |
| `platform.python_version()` | 系统采集（仅 CLI） | `manager-api` / `register` | `metadata.python_version`（`str`） | `agent/client.py:73` |
| 服务端 `uuid4()[:8]` | 自动生成，忽略入参 id | `config.yaml` 持久化 | `agents[].id`（`str`） | `server/registry.py:64`、`server/registry.py:46` |
| `Agent.type`（`AgentType`） | `agent.type.value if hasattr(...)` | `config.yaml` 持久化 | `agents[].type`（`str`） | `server/registry.py:48` |

#### A2. 下游返回字典 → 本仓对象 / 上游出参回填映射

| 下游返回键路径（类型） | 判空 / 兜底 / 格式转换逻辑 | 回填目标字段路径（类型） | 解包源码锚点 |
|---|---|---|---|
| `response.status_code`（`int`） | 仅 `== 200` 进入解包 | CLI 返回 `True`；否则 `False` + 打印 | `agent/client.py:52-59` |
| `data.id`（`str`） | **直接索引，无 KeyError 保护** | `AgentClient.agent_id`（`str`） | `agent/client.py:54` |
| 服务端 `Agent` 全量 | response_model 序列化 | 前端 `agents[]` 数组状态 | `server/main.py:78-81`、`web/app.js:12` |

### 场景 B：命令下发（前端 → 管理端 → Agent → 前端）

#### B1. 上游入参字段 → 下游请求字典键映射

| 上游入参字段路径（类型） | 转换/校验/默认值注入逻辑 | 目标下游与封装方法 | 下游请求字典精确 Key 路径（类型） | 组装源码锚点 |
|---|---|---|---|---|
| `commandText`（`str`） | `textarea required`，无转义、无长度限制 | `agent-executor` / `send_command` | `command`（`str`） | `web/app.js:239`、`server/main.py:148` |
| `commandTimeout`（`int`） | `parseInt`，HTML `min=1 max=300`；Pydantic 默认 60 | `httpx.AsyncClient` 构造参数 | `timeout`（`int`，非请求体键） | `web/app.js:240`、`server/main.py:145` |
| `async_execute`（`bool`） | 前端固定 `false`；服务端**不读取** | 无 | 不产生任何下游键 | `web/app.js:68`、`server/models.py:77` |
| `path.agent_id`（`str`） | 注册表查找取 `Agent.url` | `agent-executor` / `send_command` | URL 路径前缀 `{agent.url}` | `server/main.py:138`、`server/main.py:147` |
| 上游隐式注入 | 无租户、无请求 ID、无 `api_key` 透传 | 全部下游公共字段 | **无公共字段** | `server/main.py:145-149` |

#### B2. 下游返回字典 → 本仓对象 / 上游出参回填映射

| 下游返回键路径（类型） | 判空 / 兜底 / 格式转换逻辑 | 回填目标字段路径（类型） | 解包源码锚点 |
|---|---|---|---|
| `response.status_code`（`int`） | `== 200` → success；非 200 → error + `HTTP {code}` | `CommandResponse.status` / `error` | `server/main.py:151-165` |
| `response.json()` 全量 | **不提取子键、不校验结构**，整体透传 | `CommandResponse.result`（`Any`） | `server/main.py:152-157` |
| `CommandResponse` 全量 | `JSON.stringify(result, null, 2)` | `pre#commandOutput` 文本 | `web/app.js:247` |

### 场景 C：探活（无请求体 → 状态码映射）

| 上游入参字段路径 | 下游请求字典键 | 下游返回键 | 回填目标 | 组装/解包锚点 |
|---|---|---|---|---|
| `Agent.url`（`str`） | URL 路径 `{url}/health`，无请求体、无 Header | `response.status_code`（`int`） | `HealthStatus.status`（`AgentStatus`）+ `error`（`str`） | `server/monitor.py:29`、`server/monitor.py:31-46` |
| 计时起点 `utcnow`（`datetime`） | 不发送 | 本地计算耗时 | `HealthStatus.response_time_ms`（`float`） | `server/monitor.py:24`、`server/monitor.py:48` |

### 场景 D：状态回写（未挂载）

| 上游入参字段路径 | 转换逻辑 | 目标下游字典 Key | 副作用 |
|---|---|---|---|
| `report_status(status, message)`（`agent/client.py:87`） | 原样包装，无枚举校验 | `metadata.status`（`str`）、`metadata.message`（`str`） | 服务端 `AgentRegistry.update` 整体替换 `metadata`，抹掉系统信息（`server/registry.py:91-97`） |

---

## 3. 通用字典拼装模式

- **公共信封构造器**：**无**。四个出向方法各自内联组装字典，没有统一 envelope；`register` 的六键结构（`agent/client.py:42-49`）与 `send_command` 的单键结构（`server/main.py:148`）互不相干。
- **分批拉取 / 并发汇聚器**：`HealthMonitor.check_all` 使用 `asyncio.gather` 无上限并发（`server/monitor.py:70`）；无分批逻辑。
- **字段变形收敛点**：所有上游 → 下游变形都发生在 handler 或客户端封装方法内部，无独立 converter 层；新增字段只能就地改字典拼装代码。

## 4. 共变修改清单（Co-Change Checklist）

- **新增透传字段标准改动链（Agent Checklist）**：
  1. 入向 Schema 新增字段与校验：`server/models.py` 的 `AgentBase`/`AgentUpdate`/`CommandRequest`。
  2. 中间转换函数提取并映射键名/类型：`server/main.py` 的 handler 或 `agent/client.py` 的封装方法。
  3. 下游封装方法写入请求 `dict`：`server/main.py:148` 或 `agent/client.py:42-49`（详见对应 `downstream/*.md`）。
  4. 如需回显，更新响应序列化：`server/models.py` 的 `CommandResponse`/`Agent` 与前端 `web/app.js:113-133`、`web/app.js:245-252`。
  5. 更新 Mock 夹具并回归：本仓**无测试目录与 Mock 夹具**，需手工启动服务端并按 [构建启动与单测验证手册](../operations/dev-and-test.md) 冒烟。

字段级字典展开见 [agent-executor 契约](downstream/agent-executor.md) 与 [manager-api 契约](downstream/manager-api.md)；端点总表见 [入向接口契约全集](../contracts/api-reference.md)。
