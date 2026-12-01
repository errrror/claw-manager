---
kind: component
scope: module-dep-matrix
status: draft
origin: generated
source_paths: [server/main.py, server/monitor.py, server/registry.py, server/models.py, agent/client.py, web/app.js]
symbols: [app, HealthMonitor, AgentRegistry, register, update_status, send_command, check_agent]
upstream: [architecture/index.md]
downstream: [operations/pitfalls-and-adr.md]
---

# 仓内模块依赖矩阵与影响面图谱

刻画 `server/`、`agent/`、`web/` 三包之间的真实 import 与调用边，识别高扇入底座与延迟导入边界。无循环依赖、无 `sys.path` 之外的动态加载。

## 1. 模块依赖拓扑图

```mermaid
graph LR
    UI["web/app.js 前端"] --> API["server/main.py 路由"]
    CLI["agent/client.py CLI"] --> API
    API --> Mon["server/monitor.py 巡检"]
    API --> Reg["server/registry.py 注册表"]
    Mon --> Reg
    API --> Model["server/models.py 模型"]
    Mon --> Model
    Reg --> Model
```

## 2. 模块×模块真实调用边明细

| 调用方模块（Caller） | 被调方模块（Callee） | 耦合介质（Import 调用 / 线程队列 / 子进程 / 共享表） | 契约符号 | 证据锚点（`路径:行号`） |
|---|---|---|---|---|
| `server/main.py` | `server/models.py` | `from server.models import ...` 同步导入 | `Agent`、`AgentCreate`、`AgentUpdate`、`CommandRequest`、`CommandResponse`、`SystemStats` | `server/main.py:22-25` |
| `server/main.py` | `server/registry.py` | 同步函数调用，共享单例 | `AgentRegistry.register/list/get/update/delete/get_stats` | `server/main.py:52`、`81`、`87`、`93`、`102`、`111`、`188` |
| `server/main.py` | `server/monitor.py` | 同步函数调用 + `asyncio.create_task` | `HealthMonitor.start/get_health/check_all` | `server/main.py:55`、`60`、`121`、`130` |
| `server/monitor.py` | `server/registry.py` | 同步函数调用 | `AgentRegistry.list/update_status/get` | `server/monitor.py:51`、`64`、`104` |
| `server/monitor.py` | `server/models.py` | `from server.models import ...` 同步导入 | `Agent`、`AgentStatus`、`HealthStatus` | `server/monitor.py:9` |
| `server/registry.py` | `server/models.py` | `from server.models import ...` 同步导入 | `Agent`、`AgentCreate`、`AgentUpdate`、`AgentStatus` | `server/registry.py:11` |
| `agent/client.py` | `server/main.py` | **HTTP 跨进程**（非 import） | `POST /api/agents`、`GET /api/agents/{id}/health` | `agent/client.py:41`、`agent/client.py:83` |
| `web/app.js` | `server/main.py` | **HTTP 跨进程**（非 import） | 7 个 `/api/*` 端点 | `web/app.js:10`、`26`、`40`、`55`、`65`、`77` |
| `server/__init__.py` | `server/main.py`、`models.py`、`registry.py`、`monitor.py` | 包级重导出 | `app`、`Agent`、`AgentRegistry`、`HealthMonitor` | `server/__init__.py:5-8` |

## 3. 变更爆炸半径与架构审计（Blast-Radius Audit）

- **高扇入核心底座（改签名必须全仓搜索调用点并跑全量单测）**：
  1. `server/models.py`（被 3 个服务端模块依赖）：核心契约 `Agent`（`server/models.py:53`）、`AgentStatus`（`server/models.py:11`）、`CommandRequest`（`server/models.py:73`）。修改字段会波及路由 Schema、注册表序列化、巡检 DTO 与前端渲染。
  2. `server/registry.py`（被 `server/main.py` 与 `server/monitor.py` 依赖）：核心契约 `AgentRegistry`（`server/registry.py:14`）；`update_status`（`server/registry.py:108`）与 `_save_config`（`server/registry.py:41`）是状态与持久化的单点。
  3. `server/monitor.py`（被 `server/main.py` 依赖）：核心契约 `HealthMonitor.check_agent`（`server/monitor.py:22`），所有状态判定收敛于此。

- **循环依赖与函数内延迟导入（Lazy Import）记录**：未发现模块间循环依赖或函数体内 `import`。`server/main.py:18-20` 通过 `sys.path.insert` 注入父目录以支持脚本直跑，属于启动期路径处理，不是循环依赖解耦。

- **内嵌子仓 / 跨进程边界约定**：
  - `agent/` 与 `server/` 无 import 关系，通过 HTTP 通信（`agent/client.py:41`、`83`、`95`）；两者可部署在不同机器。
  - `web/` 为无构建静态资源，由 `server/main.py:201-216` 以 `FileResponse` 直出，无前端构建步骤。
  - `config.yaml` 是唯一共享持久化文件，写入方只有 `AgentRegistry._save_config`（`server/registry.py:58-59`）。

## 4. 跨仓依赖矩阵（`repo_deps`）

单仓模式，无跨仓依赖。外部下游（非仓库）调用与请求字典见 [集成总览](../integrations/index.md)；外部黑盒边界见 [认知边界声明](../operations/boundary.md)。

| 源仓（`src_repo`） | 目标仓（`dst_repo`） | 依赖类型 | 具体契约接口 | 真实证据锚点 |
|---|---|---|---|---|
| 无 | 无 | 无 | 单仓模式，未配置跨仓依赖 | 不适用 |

- **跨仓环检测结论**：未发现跨仓循环依赖。

## 5. 共变耦合与修改清单（Agent Co-Change Playbook）

1. 改 `server/models.py`：全仓搜索 3 个服务端模块 + 前端 `web/app.js` 的字段消费点。
2. 改 `AgentRegistry` 方法签名：核对 `server/main.py` 的 7 处与 `server/monitor.py` 的 3 处调用点。
3. 改出向 HTTP 路径：同步 `agent/client.py:41,83,95`、`server/main.py:147`、`server/monitor.py:29` 与本页边表。
4. 本仓无自动化测试；高风险改动按 [高危雷区与历史陷阱](../operations/pitfalls-and-adr.md) 逐项核对后手工冒烟。

组件清单见 [组件技术架构总表](index.md)；影响面对应的历史共变证据见 [高危雷区与历史陷阱](../operations/pitfalls-and-adr.md)。
