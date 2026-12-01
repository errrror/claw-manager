---
kind: component
scope: registry-and-transport
status: draft
origin: generated
source_paths: [server/registry.py, server/models.py, config.yaml, server/monitor.py, server/main.py]
symbols: [AgentRegistry, _load_config, _save_config, register, update, delete, update_status, get_stats, Agent, AgentStatus, AgentType]
upstream: [architecture/api-service.md, architecture/async-job-worker.md]
downstream: [integrations/index.md, business/domain-models/agent.md]
---

# `registry-and-transport`（数据持久化 / 模型 / 传输底座组件）

> **边界切分铁律**：本页只覆盖 `config.yaml` 文件存储、进程内注册表与 `httpx.AsyncClient` 传输底座。各外部下游的**业务字典拼装与返回解包**一律在 [agent-executor 契约](../integrations/downstream/agent-executor.md) 与 [manager-api 契约](../integrations/downstream/manager-api.md) 独立展开。

本组件以 `AgentRegistry`（`server/registry.py:14`）为唯一权威存储：进程内 `Dict[str, Agent]` + YAML 文件全量快照，无数据库、无锁、无事务。Pydantic 模型（`server/models.py`）同时充当 Schema 与序列化载体。

## 1. 本地持久化契约（文件存储）

| 表名 / 磁盘文件路径模式 | 主键 / 唯一约束 | 权威读写函数（`路径:行号`） | 事务、锁与安全约束 |
|---|---|---|---|
| `config.yaml` 的 `agents[]`（`config.yaml:6-16`） | `id`，但**无唯一性校验**：`register` 每次新生成 8 位 ID，重复注册产生多条记录 | `_save_config`（`server/registry.py:41-59`）、`_load_config`（`server/registry.py:22-39`） | 无锁、无原子替换；`yaml.dump` 整文件覆盖（`server/registry.py:58-59`），并发写存在丢失更新窗口 |
| 运行期内存字典 `AgentRegistry.agents`（`server/registry.py:19`） | `agent_id` 作为 dict key | `get`/`list`/`register`/`update`/`delete`/`update_status`（`server/registry.py:61-115`） | asyncio 单线程事件循环内串行；与巡检协程共享同一实例 |

## 2. 缓存指纹与失效机制

**无缓存层、无指纹计算、无失效入口。** 所有读操作直接访问内存字典或重新计算统计（`get_stats`，`server/registry.py:117-129`）。写操作的副作用只有一次 `yaml.dump` 全量落盘。

| 维度 | 现状 | 源码锚点 |
|---|---|---|
| 指纹计算输入源 | 不适用，未实现 | 全仓 `server/` 无缓存模块 |
| 冷启动预热 | `_load_config` 在 `AgentRegistry.__init__` 中一次性载入全部 `agents[]` | `server/registry.py:17-20` |
| 写后失效入口 | 无；写操作直接改内存字典，读端立即可见 | `server/registry.py:73-74`、`server/registry.py:97`、`server/registry.py:104` |

## 3. 通用外部传输底座（Transport Base）

| 底座类 / 函数 | 统一鉴权头 / 签名注入 | 默认超时与重试策略 | 无外部环境时的替身行为 | 源码锚点 |
|---|---|---|---|---|
| `httpx.AsyncClient`（探活） | **无**：不注入 `api_key`、无签名、无公共 Header | `HealthMonitor.timeout`，来自 `monitoring.timeout_seconds`（默认 10s）；无重试 | 无 Fixture 替身；网络异常被转成 `OFFLINE`/`ERROR` 状态 | `server/monitor.py:27-29`、`server/main.py:57-58` |
| `httpx.AsyncClient`（命令） | **无** | `CommandRequest.timeout`（默认 60s）；无重试 | 无 Fixture；超时返回 `status="timeout"` | `server/main.py:145-149`、`server/models.py:76` |
| `httpx.AsyncClient`（客户端注册/心跳/状态） | 无 Header，`api_key` 仅放请求体 | 三处均硬编码 `timeout=10`；注册失败无重试 | 无 Fixture；异常仅 `print` | `agent/client.py:39`、`agent/client.py:82`、`agent/client.py:93` |

- **继承/调用本底座的所有下游业务封装清单**：详见 [集成总览](../integrations/index.md) 与两篇下游契约页。

## 4. 模型层职责与关键不变量

| 核心符号 | 源码锚点 | 持有的关键状态 | 职责与生命周期 |
|---|---|---|---|
| `AgentRegistry` | `server/registry.py:14-129` | `agents` 字典、`config_path` | 单例，由 `lifespan` 创建一次（`server/main.py:52`），全请求共享 |
| `Agent` / `AgentBase` | `server/models.py:28-61` | 注册档案 + 探活快照 | 长生命周期；`status` 等运行期字段不落盘 |
| `AgentStatus` / `AgentType` | `server/models.py:11-25` | 五状态、四类型字面量 | 枚举强转由 Pydantic 完成；`busy` 无写入点 |
| `HealthStatus` / `CommandResponse` | `server/models.py:64-87` | 瞬态结果 | 每次调用新建，不持久化 |

- **硬不变量 1**：`AgentRegistry.update_status` 只改内存，不调用 `_save_config`（`server/registry.py:108-115`）——保证高频探活不产生磁盘写入，代价是重启后状态全丢。
- **硬不变量 2**：`AgentRegistry.update` 用 `model_dump(exclude_unset=True)` 只覆盖显式字段（`server/registry.py:91-94`），但 `metadata` 子字典是整体替换，调用方需自行合并。

## 5. 共变耦合与修改清单（Agent Co-Change Playbook）

- **新增持久化状态文件**：若该文件影响概览或统计，必须同步 `get_stats`（`server/registry.py:117-129`）与前端 `updateStats`（`web/app.js:86-92`）；当前无缓存指纹列表需要更新。
- **修改 SQL / 表结构**：不适用，无 SQL。修改 YAML 结构时必须同步 `_save_config` 写出字典（`server/registry.py:44-55`）与 `_load_config` 读入构造（`server/registry.py:29-38`），否则重启丢字段。
- **修改传输底座**：所有出向调用点共三处（`server/monitor.py:27`、`server/main.py:145`、`agent/client.py:39/82/93`），统一加超时/鉴权头时必须全部覆盖。
- **并发安全**：`_save_config` 无锁且整文件覆盖（`server/registry.py:58-59`）；新增并发写入路径前必须先读回现有 `agents` 再合并。

字段字典见 [Agent 实体字段字典](../business/domain-models/agent.md)，配置读取规则见 [配置手册](../contracts/configuration.md)。
