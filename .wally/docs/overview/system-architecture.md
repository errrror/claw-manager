---
kind: panorama
scope: system-architecture
status: draft
origin: generated
source_paths: [server/main.py, server/registry.py, server/monitor.py, server/models.py, agent/client.py, web/index.html, web/app.js, config.yaml]
symbols: [app, lifespan, AgentRegistry, HealthMonitor, AgentClient, Agent]
upstream: [INDEX.md]
downstream: [architecture/index.md, integrations/index.md]
---

# 系统技术架构

本仓是单进程 FastAPI 管理端 + 独立部署的被管端 CLI 客户端：管理端以进程内字典和 `config.yaml` 维护 Agent 档案，经 `httpx` 探测被管节点健康并转发命令；被管端以 CLI 注册并周期触发探活。无数据库、无消息队列、无缓存层、无鉴权、无构建步骤的前端。

## 1. 运行时分层与依赖拓扑

```mermaid
graph TB
    subgraph entry ["接入与触发层"]
        UI["web/index.html / web/app.js"]
        CLI["agent/client.py CLI"]
        Timer["HealthMonitor._monitor_loop"]
    end
    subgraph app ["业务编排与转换层"]
        API["server/main.py FastAPI 路由"]
        Mon["server/monitor.py 状态判定"]
    end
    subgraph core ["核心领域与存储层"]
        Reg["server/registry.py AgentRegistry"]
        Model["server/models.py Pydantic 模型"]
    end
    subgraph infra ["持久化与外部下游层"]
        Yaml["config.yaml"]
        Exec["外部 Agent /health /execute"]
    end

    UI --> API
    CLI --> API
    Timer --> Mon
    API --> Mon
    API --> Reg
    Mon --> Reg
    API --> Exec
    Mon --> Exec
    Reg --> Model
    Reg --> Yaml
```

| 架构层 | 包含目录 / 文件 | 核心职责 | 越界禁令（Agent 修改红线） |
|---|---|---|---|
| 接入与触发层 | `web/index.html`、`web/app.js`、`agent/client.py`、`server/main.py:68-216` | HTTP 路由解析、CLI 参数解析、10 秒轮询与 30 秒心跳 | 禁止在此拼装 YAML 写出逻辑；禁止硬编码外部域名（应走 `Agent.url`） |
| 业务编排层 | `server/main.py:78-196`、`server/monitor.py` | 用例编排、状态判定、下游请求组装与响应包装 | 禁止耦合前端 DOM；阻塞 IO 应用 `asyncio.to_thread` 卸载（`send_command` 当前未做） |
| 核心领域与存储层 | `server/models.py`、`server/registry.py` | Pydantic Schema、进程内注册表、YAML 全量落盘 | 禁止引入 ORM 或 SQL；`update_status` 必须保持不写盘语义 |
| 持久化与外部下游层 | `config.yaml`、外部 Agent 服务 | 唯一持久化载体与出向 HTTP 调用 | 密钥不明文回显；当前 `api_key` 明文落盘并回显，改造前先确认策略 |

## 2. 核心主要业务速览

全仓无持续迭代热点：仅 2 次提交（初始实现 `0dc70d8` 2026-04-12、SOP 初始化 `044550f` 2026-12-01），业务源码近 180 天零改动。

| 核心业务主线 | 关键入口接口 / 方法（`路径:行号`） | 演进活跃度 | 主干链路（一句话） | 流程专页 |
|---|---|---|---|---|
| Agent 注册与心跳 | `POST /api/agents`（`server/main.py:84`）、`AgentClient.register`（`agent/client.py:36`） | `🏛️ 稳定基石` | 前端/CLI 提交 → 注册表 → YAML 全量覆盖 → 心跳循环 | [WF-01](../business/wf-agent-registration.md) |
| 健康巡检状态机 | `GET /api/health`（`server/main.py:127`）、`check_agent`（`server/monitor.py:22`） | `🏛️ 稳定基石` | 守护协程/HTTP 触发 → 并发 GET `/health` → 五态判定 → 内存状态 | [WF-02](../business/wf-health-monitoring.md) |
| 命令下发 | `POST /api/agents/{id}/command`（`server/main.py:135`） | `🏛️ 稳定基石` | 前端表单 → `httpx POST /execute` → JSON 整体透传 | [WF-03](../business/wf-command-dispatch.md) |

## 3. 进程启动装配与停机序列（Bootstrap Call Tree）

```text
server/main.py:221 python server/main.py -> uvicorn.run(host="0.0.0.0", port=8080)
  ├─ [import] server/main.py:20 sys.path.insert(parent) 保证 server.* 可导入
  ├─ [import] server/main.py:31 start_time = time.time()（uptime 起算点）
  ├─ [1. config] server/main.py:36 load_config() -> yaml.safe_load(config.yaml)
  ├─ [2. registry] server/main.py:52 AgentRegistry(config.yaml) -> _load_config() 载入 agents[]
  ├─ [3. monitor] server/main.py:54-59 HealthMonitor(interval=30, timeout=10)
  ├─ [4. workers] server/main.py:60 monitor.start() -> asyncio.create_task(_monitor_loop)
  ├─ [yield] 处理 HTTP 请求（12 条路由）
  └─ [shutdown] server/main.py:65 monitor.stop() -> _running=False + task.cancel()

agent/client.py:169 asyncio.run(main())
  ├─ agent/client.py:142-149 argparse 解析 5 个参数
  ├─ agent/client.py:128 await register() -> POST /api/agents
  ├─ agent/client.py:132 create_task(_heartbeat_loop)
  └─ agent/client.py:162-166 KeyboardInterrupt -> client.stop()
```

## 4. 跨切面工程机制速查表

| 机制维度 | 核心符号与源码锚点 | 全局实现规则 |
|---|---|---|
| 认证鉴权与租户隔离 | **未实现**（`server/main.py:68-73` 无 middleware/Depends） | 12 条路由全部裸奔，`api_key` 仅作普通字段；新增鉴权须逐一覆盖 |
| 并发、锁与线程卸载 | `asyncio.gather`（`server/monitor.py:70`）、`asyncio.create_task`（`server/monitor.py:94`、`agent/client.py:132`） | 无锁；`send_command` 的阻塞等待未卸载到线程池；无请求去重 |
| 缓存与指纹失效 | **未实现**（无缓存模块） | 所有读直达内存字典；写操作直接改内存并 `yaml.dump` |
| 异常到协议状态映射 | 显式 `HTTPException(404)`（`server/main.py:95` 等 5 处）、Pydantic 422 | 无全局 handler；下游异常在 handler 内吞成 200 响应体字段（详见 [错误码字典](../contracts/error-codes.md)） |
| 外部边界与默认降级 | `httpx.AsyncClient`（`server/monitor.py:27`、`server/main.py:145`、`agent/client.py:39`） | 无 Fixture 替身；超时/连接失败转成 `OFFLINE`/`timeout` 状态（详见 [集成总览](../integrations/index.md)） |
| 配置读取 | `load_config`（`server/main.py:36`）、`AgentRegistry._load_config`（`server/registry.py:22`） | 仅 `config.yaml` + CLI；业务代码零环境变量（详见 [配置手册](../contracts/configuration.md)） |

组件清单见 [组件技术架构总表](../architecture/index.md)；模块依赖边见 [模块依赖矩阵](../architecture/module-dep-matrix.md)。
