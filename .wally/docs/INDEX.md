# claw-manager · Agent 知识库总路由表（INDEX）

> **Agent 读取规程（必读）**：
> 1. **禁止一次性全量读取 `.wally/docs/`**。先查下方「任务意图路由表」或「源码路径反向索引」，只打开命中的 1–3 篇目标文档（可用 `Read(limit=15)` 先看顶部 YAML 头确认 `source_paths`、`symbols` 与 `status`）。
> 2. **弱命中与草稿核验纪律**：标记 `status: draft` 的文档为源码提取草稿；从文档拿到 `路径:行号`（`符号名`）、上下游字典结构与「共变耦合清单」后，执行修改前必须调用 `Read(path, offset, limit)` 复核源码字面实现（近邻词线索不等于原词覆盖）。
> 3. **人工精修保护**：标记 `origin: human` 或 `status: verified` 的页面为人工确认权威结论，后续重跑知识库严禁覆盖。基准提交：`chore/wally-init-20261201-c31477` @ `044550ffe8bbe222d877342722840ddbd3ccec83`。

本仓是单进程 FastAPI 管理端加独立部署的被管端 CLI：管理端以进程内字典与 `config.yaml` 维护 Agent 档案，经 `httpx` 探测被管节点健康并转发命令；前端为无构建原生 HTML/JS。核心输入输出契约是 12 条 `/api/*` 路由与两出向 HTTP 字典族，在全局中承担「Agent 注册中心 + 健康巡检 + 命令转发」角色。

---

## 1. 任务意图最短路由表（Agent Intent Router）

| Agent 当前待办任务类型 | 按序必读文档（1 → 2 → 3） |
|---|---|
| **上游加字段透传/组装给下游**（高频网关/编排需求） | [参数组装与字段映射](integrations/topology-and-mapping.md) → [agent-executor 契约](integrations/downstream/agent-executor.md) → [入向接口参考](contracts/api-reference.md) |
| **新增/修改本仓对外接口或命令** | [入向接口参考](contracts/api-reference.md) → [API 接入组件](architecture/api-service.md) → [错误码字典](contracts/error-codes.md) |
| **对接新下游接口 / 修改下游返回解析** | [上下游集成总览](integrations/index.md) → [manager-api 契约](integrations/downstream/manager-api.md) → [错误码字典](contracts/error-codes.md) |
| **修改业务校验规则 / 状态流转逻辑** | [业务能力总表](business/index.md) → [健康巡检状态机](business/wf-health-monitoring.md) → [领域模型总览](business/domain-models/index.md) |
| **新增/修改定时任务或后台异步队列** | [异步 Worker 组件](architecture/async-job-worker.md) → [配置与开关手册](contracts/configuration.md) → [排障 Runbook](operations/runbook-and-observability.md) |
| **定位报错 / 异常码 / 降级原因** | [错误码字典](contracts/error-codes.md) → [主干调用链全景](overview/callchain-panorama.md) → [排障 Runbook](operations/runbook-and-observability.md) |
| **跨模块重构 / 评估联动修改与跑单测** | [模块依赖矩阵](architecture/module-dep-matrix.md) → [高危雷区与历史陷阱](operations/pitfalls-and-adr.md) → [构建与单测映射](operations/dev-and-test.md) |

---

## 2. 源码路径反向索引表（源码目录/核心文件 → 文档，Source-to-Doc Reverse Index）

> 当用户直接指定修改某个源码目录或文件时，由此表 O(1) 反查对应知识文档：

| 仓库源码路径（前缀或关键文件） | 架构模型 / 角色 | 首选关联文档 | 关联上下游/业务文档 |
|---|---|---|---|
| `server/main.py` | `API Service` | [API 接入组件](architecture/api-service.md) | [入向接口参考](contracts/api-reference.md) |
| `server/registry.py` | `Data & Adapter` | [数据持久化与底座组件](architecture/data-and-adapter.md) | [Agent 实体字段字典](business/domain-models/agent.md) |
| `server/models.py` | `Data & Adapter` | [领域模型总览](business/domain-models/index.md) | [运行期 DTO 字段字典](business/domain-models/runtime-dtos.md) |
| `server/monitor.py` | `Async/Cron Worker` | [异步 Worker 组件](architecture/async-job-worker.md) | [健康巡检状态机](business/wf-health-monitoring.md) |
| `server/__init__.py` | 包级重导出 | [组件技术架构总表](architecture/index.md) | [模块依赖矩阵](architecture/module-dep-matrix.md) |
| `agent/client.py` | `UI & CLI` / 被管端封装 | [前端与 CLI 组件](architecture/ui-and-cli.md) | [manager-api 契约](integrations/downstream/manager-api.md) |
| `agent/__init__.py` | 包级重导出 | [组件技术架构总表](architecture/index.md) | — |
| `web/index.html`、`web/app.js` | `UI & CLI` | [前端与 CLI 组件](architecture/ui-and-cli.md) | [入向接口参考](contracts/api-reference.md) |
| `config.yaml` | 配置与持久化载体 | [配置手册](contracts/configuration.md) | [部署与运行时](operations/deployment-and-runtime.md) |
| `requirements.txt` | 依赖清单 | [构建与单测映射](operations/dev-and-test.md) | [高危雷区与历史陷阱](operations/pitfalls-and-adr.md) |
| `.wally/docs/apis/`、`.wally/docs/devops/`、`.wally/docs/sqls/`、`.wally/docs/unittest/`、`.wally/docs/integration_test/` | 外部权威引用页 | [构建与单测映射](operations/dev-and-test.md) | [认知边界声明](operations/boundary.md) |

---

## 3. 模块技术能力清单（Component Registry）

| 组件标识 | 框架模型（Archetype） | 核心源码路径 | 核心入口符号（`路径:行号`） | 上游调用方 | 下游依赖 | 文档 |
|---|---|---|---|---|---|---|
| `manager-http-api` | `API Service` | `server/main.py` | `app`（`server/main.py:68`）、`send_command`（`server/main.py:135`） | Web 前端、CLI | 注册表、巡检、外部 Agent | [查看](architecture/api-service.md) |
| `async-health-worker` | `Async/Cron Worker` | `server/monitor.py` | `HealthMonitor`（`server/monitor.py:12`）、`_monitor_loop`（`server/monitor.py:80`） | lifespan、探活路由 | 注册表、外部 Agent | [查看](architecture/async-job-worker.md) |
| `registry-and-transport` | `Data & Adapter` | `server/registry.py`、`server/models.py`、`config.yaml` | `AgentRegistry`（`server/registry.py:14`）、`Agent`（`server/models.py:53`） | 路由层、巡检 | 文件系统、`config.yaml` | [查看](architecture/data-and-adapter.md) |
| `web-and-agent-cli` | `UI & CLI` | `web/`、`agent/client.py` | `init`（`web/app.js:257`）、`main`（`agent/client.py:141`） | 用户终端、被管机器 | 管理端 API | [查看](architecture/ui-and-cli.md) |

---

## 4. 业务流程与下游依赖速查

- **全景认知**：[系统技术架构](overview/system-architecture.md) · [业务架构全景](overview/business-architecture.md) · [主干调用链全景](overview/callchain-panorama.md) · [领域术语与符号映射](overview/glossary.md)
- **上下游与契约**：[上下游集成总览](integrations/index.md) · [参数组装映射](integrations/topology-and-mapping.md) · [agent-executor 契约](integrations/downstream/agent-executor.md) · [manager-api 契约](integrations/downstream/manager-api.md) · [入向接口参考](contracts/api-reference.md) · [错误码字典](contracts/error-codes.md) · [配置手册](contracts/configuration.md)
- **业务与数据**：[业务流程总表](business/index.md) · [注册与心跳闭环](business/wf-agent-registration.md) · [健康巡检状态机](business/wf-health-monitoring.md) · [命令下发同步链](business/wf-command-dispatch.md) · [领域与数据模型总览](business/domain-models/index.md) · [Agent 实体字段字典](business/domain-models/agent.md) · [运行期 DTO 字段字典](business/domain-models/runtime-dtos.md)
- **组件与依赖**：[组件技术架构总表](architecture/index.md) · [模块依赖矩阵](architecture/module-dep-matrix.md)
- **验证、雷区与边界**：[构建与单测映射](operations/dev-and-test.md) · [部署与运行时](operations/deployment-and-runtime.md) · [排障 Runbook](operations/runbook-and-observability.md) · [高危雷区与历史陷阱](operations/pitfalls-and-adr.md) · [认知边界声明](operations/boundary.md)

---

## 5. 外部权威文档（仅链接，不纳入 codewiki 管理页计数）

`wally-init` 建立的引用页：`apis/index.md`、`apis/_template.md`、`devops/env.md`、`devops/test-env-deploy.md`、`sqls/README.md`、`unittest/unittest.md`、`integration_test/integration_test.md`。这些页面保留原文，不被本套生成流程改写；本仓实际的入向接口、构建命令与测试现状以本套 [入向接口参考](contracts/api-reference.md) 与 [构建与单测映射](operations/dev-and-test.md) 为准。
