---
kind: panorama
scope: glossary
status: draft
origin: generated
source_paths: [server/models.py, server/registry.py, server/monitor.py, agent/client.py]
symbols: [AgentStatus, AgentType, Agent, HealthStatus, CommandRequest, CommandResponse, SystemStats, AgentRegistry, HealthMonitor, AgentClient]
upstream: [INDEX.md]
downstream: [business/domain-models/index.md, architecture/api-service.md]
---

# 领域术语与代码符号精确映射表

消除「OpenClaw Agent」「健康检查」「心跳」等运维话术与 `server/models.py` 中 Pydantic 类名、枚举字面量之间的命名鸿沟；Agent 收到自然语言需求后先查本页再定位源码。

## 1. 自然语言术语 ↔ 源码符号映射字典

| 需求/业务常见叫法（含别名/缩写） | 精确技术与业务定义 | 源码对应类 / 表 / 字段 / 枚举 | 权威定义位置（`路径:行号`） |
|---|---|---|---|
| 管家 / 管理平台 / Manager | 本仓库的 FastAPI 单进程服务，负责 Agent 注册、状态缓存、健康检查与命令转发 | `app`（`server/main.py:68`）、`FastAPI` 实例 | `server/main.py:68-73` |
| Agent / 被管端 / OpenClaw 节点 | 一台被管机器上的外部服务，通过 HTTP 暴露 `/health` 与 `/execute`；其服务端实现不在本仓 | `Agent`（`server/models.py:53-61`）、`AgentType.OPENCLAW`（`server/models.py:22`） | `server/models.py:20-25` |
| 注册 / 接入 | 向 `POST /api/agents` 写入一条 Agent 记录，并以 YAML 全量回写 `config.yaml` | `AgentRegistry.register`（`server/registry.py:61-75`） | `server/registry.py:61` |
| 心跳 / heartbeat | Agent 客户端周期性调用 `GET /api/agents/{agent_id}/health`，该调用同时触发服务端主动探测；并非独立的状态上报接口 | `AgentClient.send_heartbeat`（`agent/client.py:76-85`）、`AgentClient._heartbeat_loop`（`agent/client.py:113-121`） | `agent/client.py:76` |
| 健康检查 / 探活 | 管理端以 `httpx.AsyncClient` 访问 `{agent.url}/health`，200 判在线、非 200 判错误、超时/连接失败判离线 | `HealthMonitor.check_agent`（`server/monitor.py:22-59`） | `server/monitor.py:22` |
| 在线 / 离线 / 忙碌 / 错误 / 未知 | Agent 状态枚举的五个字面量；其中 `busy` 在源码中无任何写入点，统计恒为 0 | `AgentStatus`（`server/models.py:11-17`） | `server/models.py:11` |
| 下发命令 / 远程执行 | 管理端把 `command` 以 JSON POST 到 `{agent.url}/execute`，同步等待响应并把结果包装成 `CommandResponse` | `send_command`（`server/main.py:135-180`） | `server/main.py:135` |
| 注册表 / 库存 | 进程内 `Dict[str, Agent]`，是运行期唯一权威状态；重启后由 `config.yaml` 重建且状态复位为 `UNKNOWN` | `AgentRegistry.agents`（`server/registry.py:19`） | `server/registry.py:17-20` |
| 统计卡 / 总览数字 | 五个统计卡片读取 `GET /api/stats`，由 `AgentRegistry.get_stats` 按状态计数 | `SystemStats`（`server/models.py:90-97`）、`get_stats`（`server/registry.py:117-129`） | `server/main.py:185-196` |
| 配置文件 | `config.yaml`，同时承担 Agent 清单持久化与 server/monitoring/logging 参数输入 | `AgentRegistry._load_config`（`server/registry.py:22-39`）、`load_config`（`server/main.py:36-42`） | `config.yaml:1-24` |

## 2. 易混概念严格辨析（Disambiguation）

| 概念 A（`源码符号`） | 概念 B（`源码符号`） | 关键差异（粒度 / 读写时机 / 存储位置 / 混用后果） | 对照源码锚点 |
|---|---|---|---|
| 心跳（`AgentClient.send_heartbeat`，`agent/client.py:76`） | 健康检查（`HealthMonitor.check_agent`，`server/monitor.py:22`） | 心跳是 Agent 客户端主动 GET 管理端路由；健康检查是管理端对 Agent 的被动 GET。二者共用同一条 HTTP 调用，但方向相反；把心跳理解为独立上报会误判状态来源 | `agent/client.py:83` vs `server/monitor.py:29` |
| 注册（`AgentRegistry.register`，`server/registry.py:61`） | 系统信息采集（`AgentClient._get_system_info`，`agent/client.py:65`） | 注册写库并生成 8 位 `agent_id`；系统信息只是注册请求的 `metadata` 子字典，不单独落库 | `server/registry.py:64-74` vs `agent/client.py:67-74` |
| 状态更新（`AgentRegistry.update_status`，`server/registry.py:108`） | 资料更新（`AgentRegistry.update`，`server/registry.py:85`） | 前者仅改内存且累加 `health_check_count`，不写盘；后者走 `model_dump(exclude_unset=True)` 并全量回写 YAML。混用会导致状态丢失或误覆盖 | `server/registry.py:108-115` vs `server/registry.py:85-98` |
| `AgentUpdate`（`server/models.py:43`） | `AgentCreate`（`server/models.py:38`） | 更新模型全部字段可选且只覆盖显式传入项；创建模型继承 `AgentBase` 要求 `name`、`url` 必填。用创建模型做更新会把缺省值刷成默认值 | `server/models.py:43-50` vs `server/models.py:28-40` |
| `CommandRequest.async_execute`（`server/models.py:77`） | 真实执行模式（`server/main.py:145`） | 请求模型声明了异步开关且前端固定传 `false`，但 `send_command` 完全不读取该字段，永远同步等待。按字段文档承诺异步会得到错误预期 | `server/models.py:77` vs `server/main.py:135-180` |

## 3. 代码命名与枚举惯例

- **模块前缀约定**：`server/` 下为服务端模块（`main` 路由、`models` 契约、`registry` 持久化、`monitor` 巡检）；`agent/` 下为被管端 CLI 客户端；`web/` 为无构建原生前端。
- **状态值字面量约定**：`AgentStatus` 取 `online|offline|busy|error|unknown`（`server/models.py:11-17`）；`AgentType` 取 `openclaw|claude_code|claw_code|custom`（`server/models.py:20-25`）。前端展示映射见 `web/app.js:136-145`。
- **ID 生成约定**：服务端注册与配置缺省 ID 均取 `str(uuid.uuid4())[:8]`（`server/registry.py:64`、`server/registry.py:30`）；命令 ID 同样取 8 位（`server/main.py:142`）。

## 4. 术语到文档的快捷跳转

| 需求话术命中关键词 | 下一步必读文档 |
|---|---|
| 注册、接入、心跳、实例 ID | [Agent 注册与心跳闭环](../business/wf-agent-registration.md) |
| 健康、探活、在线/离线、统计 | [健康巡检状态机](../business/wf-health-monitoring.md) 与 [错误码字典](../contracts/error-codes.md) |
| 命令、执行、下发、超时 | [命令下发同步链](../business/wf-command-dispatch.md) 与 [agent-executor 契约](../integrations/downstream/agent-executor.md) |
| 配置、环境变量、端口、开关 | [配置手册](../contracts/configuration.md) |

完整字段字典见 [领域与数据模型总览](../business/domain-models/index.md)；入向接口与这些符号的绑定关系见 [入向接口契约全集](../contracts/api-reference.md)。
