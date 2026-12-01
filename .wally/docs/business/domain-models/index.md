---
kind: domain-model
scope: domain-models-index
status: draft
origin: generated
source_paths: [server/models.py, server/registry.py, config.yaml]
symbols: [Agent, AgentBase, AgentCreate, AgentUpdate, AgentStatus, AgentType, HealthStatus, CommandRequest, CommandResponse, SystemStats]
upstream: [business/index.md, overview/glossary.md]
downstream: [architecture/data-and-adapter.md, business/domain-models/agent.md]
---

# 领域与数据模型总览

本仓不存在数据库：全部领域实体都是 `server/models.py` 中的 Pydantic v2 `BaseModel`，持久化载体只有 `config.yaml` 一个 YAML 文件。权威写入方是 [Agent 注册表](../../architecture/data-and-adapter.md)，读取方是 FastAPI 路由与巡检协程（`server/registry.py:14`）。

## 1. 实体与存储关系图

```mermaid
erDiagram
    CONFIG_YAML ||--o{ AGENT : "agents[]"
    AGENT ||--o{ HEALTH_STATUS : "check_agent 产生"
    AGENT ||--o{ COMMAND_RESPONSE : "send_command 产生"
    AGENT {
        string id PK
        string name
        string type
        string url
        boolean enabled
        string status
    }
    CONFIG_YAML {
        string path
        array agents
    }
```

## 2. 模型清单与职责边界

| 模型 | 类型与定义锚点 | 生命周期 | 是否持久化 | 权威写入方 | 专页 |
|---|---|---|---|---|---|
| `Agent` | `BaseModel`（`server/models.py:53-61`） | 长生命周期，注册后常驻内存字典 | 是，按 `AgentRegistry._save_config` 序列化到 `config.yaml`（`server/registry.py:41-59`） | `AgentRegistry.register`（`server/registry.py:61`） | [Agent 实体字段字典](agent.md) |
| `AgentCreate` / `AgentUpdate` | `BaseModel`（`server/models.py:38-40`、`server/models.py:43-50`） | 单次请求瞬态 | 否 | 调用方 HTTP body | [运行期 DTO](runtime-dtos.md) |
| `HealthStatus` | `BaseModel`（`server/models.py:64-70`） | 每次探测瞬态，不累积 | 否 | `HealthMonitor.check_agent`（`server/monitor.py:53`） | [运行期 DTO](runtime-dtos.md) |
| `CommandRequest` / `CommandResponse` | `BaseModel`（`server/models.py:73-77`、`server/models.py:80-87`） | 单次命令瞬态 | 否 | `send_command`（`server/main.py:153`） | [运行期 DTO](runtime-dtos.md) |
| `SystemStats` | `BaseModel`（`server/models.py:90-97`） | 请求时按内存字典即时聚合 | 否 | `get_stats`（`server/main.py:189`） | [运行期 DTO](runtime-dtos.md) |

## 3. 全库存储介质与读写归属矩阵（Writer / Reader Ownership）

| 存储载体 | 精确路径模板 | 权威写入方 | 读取消费方 | 并发与原子性机制 |
|---|---|---|---|---|
| YAML 文件 | `config.yaml`（`config.yaml:1-24`） | `AgentRegistry._save_config`（`server/registry.py:58-59`，`yaml.dump` 全量覆盖） | `AgentRegistry._load_config`（`server/registry.py:24-26`）、`load_config`（`server/main.py:38-41`） | **无锁、无原子替换**：每次写都整文件覆盖，并发注册/更新存在丢失更新窗口 |
| 进程内字典 | `AgentRegistry.agents`（`server/registry.py:19`） | `register`、`update`、`delete`、`update_status`（`server/registry.py:61-115`） | `list`、`get`、`get_stats`（`server/registry.py:77-129`） | 单进程单线程事件循环内顺序执行；`HealthMonitor` 与 HTTP handler 共享同一实例，靠 asyncio 单线程串行化 |

## 4. 字段增删改共变清单（Schema Change Playbook）

1. 修改 `Agent` 字段 → 同步 `AgentBase`（`server/models.py:28-35`）与 `AgentUpdate`（`server/models.py:43-50`）的可选映射。
2. 新增需持久化字段 → 必须同步 `AgentRegistry._save_config` 的写出字典（`server/registry.py:44-55`）与 `_load_config` 的读入构造（`server/registry.py:29-38`），否则重启后字段丢失。
3. 新增状态字面量 → 同步 `AgentStatus` 枚举（`server/models.py:11-17`）、`get_stats` 计数键（`server/registry.py:119-126`）、前端 `getStatusText` 映射（`web/app.js:136-145`）。
4. 修改任何模型后，本仓无自动化测试可回归，需按 [构建启动与单测验证手册](../../operations/dev-and-test.md) 手工启动并按 [入向接口契约全集](../../contracts/api-reference.md) 逐端点冒烟。

实体逐字段定义见 [Agent 实体字段字典](agent.md)，瞬态 DTO 见 [运行期 DTO 字段字典](runtime-dtos.md)。
