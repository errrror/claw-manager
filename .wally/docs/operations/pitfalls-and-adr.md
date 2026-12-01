---
kind: operations
scope: pitfalls-and-adr
status: draft
origin: generated
source_paths: [server/registry.py, server/main.py, server/monitor.py, agent/client.py, web/index.html, config.yaml, requirements.txt]
symbols: [_save_config, update_status, send_command, execute_command, report_status, main]
upstream: [INDEX.md, overview/system-architecture.md]
downstream: []
---

# 关键架构决策（ADR）、修改高危雷区与存量死路径警示

汇总决定本仓代码结构的硬性权衡，以及 Agent 修改代码时极易误踩的隐式耦合与存量未挂载代码。

## 1. 核心架构决策与不可违背的工程约束（Key ADRs）

| 编号 | 决策主题 | 核心实现机制与源码锚点 | Agent 修改时必须遵守的硬约束 |
|---|---|---|---|
| `ADR-01` | 内存权威状态 + YAML 快照分离 | `AgentRegistry.agents`（`server/registry.py:19`）为运行期唯一权威；`_save_config`（`server/registry.py:41-59`）仅在注册/更新/删除时整文件覆盖 | `update_status`（`server/registry.py:108-115`）必须保持不写盘；否则高频探活会把磁盘写爆 |
| `ADR-02` | 状态与档案分离 | `config.yaml` 的 `agents[]` 只存档案字段，不存 `status`/`last_heartbeat`/`health_check_count`/`error_message`（`server/registry.py:44-55`） | 新增运行期字段时默认不落盘；要落盘必须同时改写出与读入字典 |
| `ADR-03` | 原生前端无构建 | `web/index.html:7,119` 直接引用 `/style.css`、`/app.js`，由 `server/main.py:201-216` 的 `FileResponse` 直出 | 禁止引入打包构建步骤；改静态资源后注意浏览器缓存 |
| `ADR-04` | 两进程 HTTP 解耦 | `agent/` 与 `server/` 无 import 关系，仅经 `httpx` 通信（`agent/client.py:41,83,95`） | 修改端点路径必须同步客户端与服务端；不可把客户端逻辑直接 import 进服务端 |
| `ADR-05` | 软失败语义 | 探活与命令的下游失败均转成 HTTP 200 + 响应体字段（`server/monitor.py:31-46`、`server/main.py:151-180`） | 调用方必须解析 `status`/`error` 字段，不能只看 HTTP 状态码 |
| `ADR-06` | 单仓无外部基础设施 | 无数据库、MQ、缓存、鉴权、CI（`requirements.txt:1-7` 与全仓扫描） | 不要虚构服务拓扑或测试通过结果；新增基础设施需先说明理由 |

## 2. 修改高危雷区与隐式耦合表（Danger Zones & Hidden Couplings）

| 高危源码位置（`路径:行号`） | 涉及符号 | 隐蔽陷阱机制（为什么直接改会出 Bug） | 安全修改标准动作 |
|---|---|---|---|
| `server/registry.py:58-59` | `_save_config` | **全量覆盖而非增量 Patch**：`yaml.dump` 整文件覆盖，调用方若持有旧 `agents` 快照写入会清空并发新增项，且无锁 | 写前重新读取 `config.yaml` 合并，或引入文件锁 |
| `server/registry.py:91-94` | `AgentRegistry.update` | **`metadata` 整体替换**：`model_dump(exclude_unset=True)` 对顶层字段生效，但 `metadata` 子字典是整体覆盖 | 客户端 `report_status` 写入前先合并现有 `metadata`，否则系统信息丢失 |
| `server/monitor.py:54-60` | `lifespan` 的 monitor 配置 | **配置项存在但未被读取**：`monitoring.enabled` 在 `config.yaml:19` 声明，但 `lifespan` 不检查，巡检无条件启动 | 若要支持关闭，必须在 `server/main.py:54` 增加判断；不能只改 YAML |
| `server/main.py:223` | `uvicorn.run` | **配置键失效**：`config.yaml:2-4` 的 `server.host`/`port`/`debug` 均未读取，监听地址硬编码 | 改端口必须改代码并同步 [配置手册](../contracts/configuration.md) |
| `server/models.py:77` + `server/main.py:135-180` | `async_execute` | **声明未实现**：请求模型有异步开关，前端固定传 `false`，handler 完全不读取，执行恒同步 | 启用需实现 202 队列，不可仅靠字段文档承诺 |
| `server/models.py:87` | `execution_time_ms` | **死字段**：声明后从未赋值，所有响应恒为 `None` | 启用需在 `send_command` 起止打点 |
| `server/models.py:15` | `AgentStatus.BUSY` | **`busy` 无写入点**：枚举有该值且 `get_stats` 计数（`server/registry.py:124`），但无人设置，前端统计恒 0 | 新增写入路径需同步前端统计卡（`web/index.html:29-32`） |
| `server/main.py:145` | `httpx.AsyncClient` in `send_command` | **阻塞事件循环**：60s 超时直接 `await`，无 `to_thread`/队列，长命令会拖慢整个服务 | 高风险改动应评估卸载到线程池或改异步任务 |
| `web/index.html:7` + `server/main.py:207-210` | `/style.css` | **幽灵资源**：HTML 引用样式文件，路由也登记，但仓库中不存在 `web/style.css` | 补文件而非仅改引用；否则浏览器请求失败 |
| `web/index.html:119` + `web/app.js` | 静态资源版本 | **无缓存破坏**：`/app.js` 引用不带 `?v=` 参数 | 改脚本后需强制刷新浏览器或引入版本号 |
| `agent/client.py:64` | `psutil` 导入 | **依赖缺失**：`requirements.txt:1-7` 未列 `psutil`，未安装时客户端导入即失败 | 部署前 `pip install psutil`，并补入依赖清单 |
| `agent/client.py:45` | 注册 URL 硬编码 | **地址失真**：CLI 恒上报 `http://localhost:3000`，与被管端实际监听端口无关，导致服务端探活打错地址 | 增加 `--agent-url` 参数替换硬编码 |
| `agent/client.py:96` | `report_status` 的 metadata | **覆盖语义冲突**：写入 `{"metadata": {"status":..., "message":...}}`，服务端整体替换 metadata | 先合并再写，或改服务端为浅合并 |

## 3. 存量死路径与历史兼容保留代码警示（Legacy / Unmounted Code Traps）

| 存量代码位置（`路径:行号`） | 符号 / 页签 / 配置名 | 当前真实状态（未挂载 / 仅旧版回退 / Alias 重定向） | 当前真正生效的主入口位置 |
|---|---|---|---|
| `agent/client.py:101-111` | `AgentClient.execute_command` | **未挂载且为模拟响应**：注释明确写「目前是模拟响应」，无 HTTP Server 调用它；返回 `Executed: ...` 不代表真实执行 | 命令实际由外部 Agent 服务的 `/execute` 处理（`server/main.py:146-149`） |
| `agent/client.py:87-99` | `AgentClient.report_status` | **未挂载**：CLI 的 `main` 与 `start` 均不调用，无 HTTP 路由暴露 | 状态更新实际由 `HealthMonitor.check_agent` → `AgentRegistry.update_status`（`server/monitor.py:51`）完成 |
| `config.yaml:2-4,19,24` | `server.host`、`server.port`、`server.debug`、`monitoring.enabled`、`logging.level` | **未读取**：仅 `agents`、`monitoring.interval_seconds`、`monitoring.timeout_seconds` 生效 | 监听由 `server/main.py:223` 决定；巡检由 `server/main.py:54-60` 无条件启动 |
| `server/models.py:77` | `CommandRequest.async_execute` | **未读取的存量字段**：前端固定传 `false`，服务端忽略 | 同步执行路径 `server/main.py:135-180` |
| `server/models.py:87` | `CommandResponse.execution_time_ms` | **未赋值的存量字段** | 无替代实现，恒为 `None` |
| `server/models.py:15` | `AgentStatus.BUSY` | **无写入点的存量枚举值** | 实际状态仅 `ONLINE`/`OFFLINE`/`ERROR`/`UNKNOWN`（`server/monitor.py:31-46`） |
| `agent/client.py:7-8` | `import json`、`import uuid` | **未使用的导入**：模块内无调用 | 无替代用途，可安全清理 |
| `server/main.py:5`、`server/main.py:14` | `import asyncio`、`BackgroundTasks` | **未使用的导入/参数**：`asyncio` 未在 main 中调用，`BackgroundTasks` 未用于任何路由 | 命令异步化时才会用到 |
| `web/app.js:4` | `let agents = []` | 模块状态，正常挂载 | 由 `fetchAgents`（`web/app.js:9`）写入 |

## 4. 共变耦合与修改清单（Agent Co-Change Playbook）

1. 动手前先用本页第 3 节排除「改了不生效的存量代码」；搜索到同名符号时回读调用点确认是否挂载。
2. 修改任一高危位置 → 核对 [模块依赖矩阵](../architecture/module-dep-matrix.md) 的影响面 → 更新对应下游契约与 [配置手册](../contracts/configuration.md) → 手工冒烟（无自动化测试）。
3. 新增"配置项"时必须同时实现读取方并在 [配置手册](../contracts/configuration.md) 标注是否生效，避免复制 `monitoring.enabled` 的反例。
4. 本仓仅 2 次提交（初始实现与 SOP 初始化），无 fix/revert 热点；上述陷阱来自静态源码证据而非历史共变簇，修改后需自行验证。

边界声明见 [认知边界与外部黑盒声明](boundary.md)；构建验证见 [构建启动与单测验证手册](dev-and-test.md)。
