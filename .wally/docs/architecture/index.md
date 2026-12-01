---
kind: component
scope: architecture-index
status: draft
origin: generated
source_paths: [server/main.py, server/monitor.py, server/registry.py, server/models.py, agent/client.py, web/index.html, web/app.js, config.yaml, requirements.txt, README.md]
symbols: [app, HealthMonitor, AgentRegistry, AgentClient, main]
upstream: [INDEX.md, overview/system-architecture.md]
downstream: [architecture/module-dep-matrix.md]
---

# 组件技术架构总表

按运行时框架模型汇总全仓技术模块，并把不构成独立组件的辅助文件归档到 Tier 3，确保源码目录与关键文件 100% 纳入路由索引。

## 1. 全量核心组件矩阵（Tier 1 & Tier 2）

| 组件标识 | 框架模型（Archetype） | 源码路径 | 核心入口符号（`路径:行号`） | 技术能力与业务边界 | 直接上游 | 直接下游 | 详情文档 |
|---|---|---|---|---|---|---|---|
| `manager-http-api` | `API Service` | `server/main.py` | `app`（`:68`）、`create_agent`（`:84`）、`send_command`（`:135`） | 12 条 FastAPI 路由、Pydantic 校验、下游编排、静态文件 | Web 前端、CLI、任意 HTTP 客户端 | `registry-and-transport`、`async-health-worker` | [api-service.md](api-service.md) |
| `async-health-worker` | `Async/Cron Worker` | `server/monitor.py` | `HealthMonitor`（`:12`）、`_monitor_loop`（`:80`） | 守护协程周期探活、五态判定、`asyncio.gather` 扇出 | `manager-http-api` 的 lifespan 与探活路由 | `registry-and-transport`、外部 Agent | [async-job-worker.md](async-job-worker.md) |
| `registry-and-transport` | `Data & Adapter` | `server/registry.py`、`server/models.py`、`config.yaml` | `AgentRegistry`（`:14`）、`Agent`（`server/models.py:53`） | 进程内注册表、YAML 全量落盘、Pydantic Schema、`httpx` 底座 | `manager-http-api`、`async-health-worker` | 文件系统、`config.yaml` | [data-and-adapter.md](data-and-adapter.md) |
| `web-and-agent-cli` | `UI & CLI` | `web/index.html`、`web/app.js`、`agent/client.py` | `init`（`web/app.js:257`）、`main`（`agent/client.py:141`） | 无构建原生前端 10 秒轮询、被管端 argparse CLI 注册与心跳 | 用户终端、被管机器 | `manager-http-api` | [ui-and-cli.md](ui-and-cli.md) |

## 2. 轻量辅助模块归档表（Tier 3 Utilities — 零遗漏兜底）

| 源码文件路径 | 核心导出函数 / 类 / 常量 | 调用方模块 | 具体职责说明 |
|---|---|---|---|
| `server/__init__.py` | `app`、`Agent`、`AgentStatus`、`AgentType`、`AgentRegistry`、`HealthMonitor`（`:5-10`） | 包使用者 | 统一重导出服务端核心对象 |
| `agent/__init__.py` | `AgentClient`（`:5`） | 包使用者 | 导出被管端客户端类 |
| `requirements.txt` | 7 个固定版本依赖（`:1-7`） | 部署环境 | `fastapi==0.109.0`、`uvicorn==0.27.0`、`pydantic==2.5.3`、`httpx==0.26.0`、`pyyaml==6.0.1`、`websockets==12.0`、`python-multipart==0.0.6`；**缺 `psutil`** |
| `config.yaml` | `server`、`agents`、`monitoring`、`logging` 四段（`:1-24`） | `load_config`、`AgentRegistry` | 唯一配置文件；仅 `agents`、`monitoring` 的两项超时/间隔真正生效 |
| `README.md` | 仅标题（`:1`） | 无 | 未提供启动说明，启动命令以 `server/main.py:221-223` 为准 |
| `AGENTS.md` / `CODEBUDDY.md` / `CLAUDE.md` | 协作入口与 SOP 规则 | 开发流程 | 与本套知识库并行的开发 SOP 入口，非运行期代码 |

## 3. 源码目录覆盖对账

| 源码目录 / 关键文件 | 归档去向 | 未映射数 |
|---|---|---|
| `server/`（`main.py`、`monitor.py`、`registry.py`、`models.py`、`__init__.py`） | Tier 1 三个组件 + `server/__init__.py` Tier 3 | 0 |
| `agent/`（`client.py`、`__init__.py`） | `web-and-agent-cli` 组件 + `agent/__init__.py` Tier 3 | 0 |
| `web/`（`index.html`、`app.js`） | `web-and-agent-cli` 组件 | 0 |
| 根目录（`config.yaml`、`requirements.txt`、`README.md`、`AGENTS.md`） | Tier 3 表 | 0 |
| `.wally/docs/` | 本知识库自身，按 [G2 约定](../operations/boundary.md) 排除生成循环 | 0 |

## 4. 共变耦合与修改清单（Agent Co-Change Playbook）

1. 新增源码目录：先在本页登记组件或 Tier 3，再补 [模块依赖矩阵](module-dep-matrix.md) 的调用边，最后更新 [INDEX.md](../INDEX.md) 反向索引。
2. 修改组件边界：同步 [系统技术架构](../overview/system-architecture.md) 的分层表与 [认知边界声明](../operations/boundary.md)。
3. **依赖缺口**：`agent/client.py:10` 导入 `psutil`，但 `requirements.txt:1-7` 未列出，新增依赖前先核对本表。

跨仓依赖：单仓模式，无 `repo_deps`；外部系统见 [集成总览](../integrations/index.md)。模块调用边见 [模块依赖矩阵](module-dep-matrix.md)。
