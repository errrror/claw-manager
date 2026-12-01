---
kind: operations
scope: dev-and-test
status: draft
origin: generated
source_paths: [requirements.txt, server/main.py, agent/client.py, config.yaml]
symbols: [app, main, load_config]
upstream: [INDEX.md]
downstream: []
---

# 构建启动与单测验证手册（Agent Verification Playbook）

运行时为 Python（依赖锁定于 `requirements.txt`，但**未声明 Python 版本**），服务端入口 `server/main.py:221-223`，被管端入口 `agent/client.py:169-170`。仓库**无测试目录、无 pytest.ini、无 pyproject.toml、无 Makefile、无 CI 配置**，所有验证只能手工冒烟。

## 1. 环境前置与可执行命令速查

| 动作 | 精确执行命令 | 配置来源（`路径:行号`） | 备注 / 前置环境变量 |
|---|---|---|---|
| 安装依赖 | `pip install -r requirements.txt` | `requirements.txt:1-7` | 7 个固定版本；**`psutil` 缺失需额外 `pip install psutil`**（`agent/client.py:10`） |
| 启动服务端 | `python server/main.py` | `server/main.py:221-223` | 监听硬编码 `0.0.0.0:8080`；会加载 `config.yaml` 并启动巡检协程 |
| 启动被管端 | `python agent/client.py --name my-openclaw --server http://localhost:8080` | `agent/client.py:141-166` | `--name` 必填；`--api-key` 明文经 HTTP 传输，测试环境用假值 |
| 冒烟自检 | `curl http://localhost:8080/api/stats` | `server/main.py:185-196` | 预期 200 + `SystemStats` JSON |
| 探活冒烟 | `curl http://localhost:8080/api/health` | `server/main.py:127-130` | 预期 200 + `HealthStatus` 数组；无 Agent 时返回 `[]` |
| 全量单测 | **未配置**（无测试目录与运行器） | 全仓扫描 | 不存在可执行命令，禁止伪造通过结果 |
| 单文件/单用例验证 | **未配置** | — | 改模块后只能按第 2 节手工冒烟 |
| 静态检查 / Lint | **未配置**（无 linter/typecheck 配置） | — | 无 `ruff`/`mypy` 配置文件 |

## 2. 源码模块 → 必跑回归测试映射表（Module-to-Test Map）

> 本仓无自动化测试文件，"必跑测试"全部替换为手工验证动作。

| 被修改的源码文件 / 目录 | 必跑测试文件 | 关键测试函数 / 覆盖契约点 | 精确运行命令 |
|---|---|---|---|
| `server/main.py` | 无 | 12 条路由逐条 curl；重点覆盖 `POST /api/agents` 与 `POST /api/agents/{id}/command` 的 success/error/timeout 三态 | `python server/main.py` + `curl ...` |
| `server/registry.py` | 无 | 注册后核对 `config.yaml` 的 `agents[]`；重启后核对 `status` 复位 UNKNOWN | `python server/main.py` + 查看 `config.yaml` |
| `server/monitor.py` | 无 | 停掉一个 Agent 的 `/health` 观察 `OFFLINE` 迁移与 `health_check_count` 累加 | `curl http://localhost:8080/api/health` |
| `server/models.py` | 无 | 缺 `name` 提交注册应 422；枚举非法值应 422 | `curl -X POST ... -d '{}'` |
| `agent/client.py` | 无 | `--name` 注册成功并拿到 `agent_id`；`--interval` 周期日志 | `python agent/client.py --name test` |
| `web/index.html`、`web/app.js` | 无 | 浏览器打开 `http://localhost:8080/`，检查统计卡、增删表单、命令模态框；确认 `/style.css` 404/500 问题 | 浏览器手测 |

## 3. 测试环境隔离与 Mock / Fixture 编写规范

本仓**无 `tests/conftest.py`、无 Fixture、无 Mock 基础设施**，以下为现状与新增测试时必须自行建立的约定：

1. **配置文件隔离**：服务端与注册表都硬编码读取仓库根的 `config.yaml`（`server/main.py:38`、`server/registry.py:17-20`），无环境变量可重定向。新增单测必须复制一份临时 `config.yaml` 到临时目录并 `monkeypatch.chdir`，否则会污染仓库配置。
2. **后台守护线程静默**：`lifespan` 无条件启动巡检（`server/main.py:60`），`config.yaml:19` 的 `monitoring.enabled` **未被读取**。新增测试需 monkeypatch `HealthMonitor.start` 为空操作，或把 `monitoring.interval_seconds` 调大，防止后台任务竞争临时配置。
3. **下游 HTTP Mock 注入点**：所有出向调用都在 `httpx.AsyncClient` 上直接发起（`server/monitor.py:27`、`server/main.py:145`、`agent/client.py:39/82/93`），无注入口。新增测试需 `monkeypatch.setattr` 对应的 `httpx.AsyncClient.get/post/put`，或启动本地假 Agent HTTP 服务。
4. **提交禁令**：禁止提交测试生成的 `config.yaml` 改动、临时数据库、日志、向量快照或会话记录；本仓 `.gitignore`（`.gitignore:1-7`）仅排除 `.wally/local/` 与备份文件，不排除测试产物，需人工确认。

## 4. 共变耦合与验证清单（Agent Co-Change Playbook）

1. 改任何业务模块 → 按第 2 节定位手工验证动作，逐条执行并记录结果。
2. 新增依赖：先说明理由并更新 `requirements.txt`；当前 `psutil` 缺口（`agent/client.py:10`）须优先补齐。
3. 新增自动化测试：建议先建 `tests/` 与 `conftest.py`，并按第 3 节解决配置隔离、守护协程与 HTTP Mock 三个前置问题。
4. 无 CI 配置，任何"全量测试通过"声明都缺乏依据；验收报告须如实标注未验证项。

部署与运行期目录见 [部署产物、进程拓扑与持久化目录契约](deployment-and-runtime.md)；排障入口见 [可观测性信号与故障定位决策树](runbook-and-observability.md)。
