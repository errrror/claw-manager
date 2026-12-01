---
kind: operations
scope: boundary
status: draft
origin: generated
source_paths: []
symbols: []
upstream: [INDEX.md]
downstream: []
---

# 认知边界与外部黑盒声明（Agent Anti-Hallucination Boundary）

界定本套 `.wally/docs/` 已核验的源码快照边界、仓库外不可见的黑盒服务、静态分析局限与生成物可信度等级，防止把弱命中当字面证据或脑补仓外实现。

## 1. 核验基准快照与生成物状态

- **Git 分支与提交**：`chore/wally-init-20261201-c31477` @ `044550ffe8bbe222d877342722840ddbd3ccec83`。
- **生成模式与覆盖目录**：`FULL`（无有效 `.wiki-meta.json` 基线）。已完整扫描并建档的源码目录：`server/`、`agent/`、`web/` 及根目录 `config.yaml`、`requirements.txt`、`README.md`、`AGENTS.md`。
- **未纳入生成循环的目录**：`.wally/`（SOP 规则、脚本、模板与外部权威文档），按增量基线约定排除，仅作为引用页在 [INDEX.md](../INDEX.md) 链接。
- **生成物可信度声明**：除显式标为 `origin: human` / `status: verified` 的页面外，本目录全部页面均为 `status: draft`、`origin: generated`；Agent 改动核心逻辑前必须按页内 `路径:行号` 回读源码字面核验。本次生成未发现任何 `origin: human` 或 `status: verified` 页面，故无保护跳过与漂移提醒。

## 2. 仓库外黑盒系统清单（Out-of-Repo Black Boxes）

| 外部黑盒目标 | 本仓边界文件（`路径:行号`） | 本仓已核实的契约范围 | 不可见的远端黑盒范围 |
|---|---|---|---|
| 被管 Agent HTTP 服务（`agent.url`，示例 `http://localhost:3000`） | `server/monitor.py:27-29`、`server/main.py:145-149` | `GET /health` 仅看状态码；`POST /execute` 请求体 `{"command": str}` 与响应整体透传；超时与错误翻译见 [agent-executor 契约](../integrations/downstream/agent-executor.md) | `/health`、`/execute` 的服务端实现、真实执行逻辑、限流配额、内部状态 |
| 管理端 HTTP 服务（从被管端视角） | `agent/client.py:40-50`、`82-83`、`93-97` | 注册六键字典、心跳 GET、状态回写 PUT 的请求字典与解包规则，见 [manager-api 契约](../integrations/downstream/manager-api.md) | 远端部署拓扑、真实网络环境、并发上限 |
| 宿主 Python 环境与 `psutil` | `agent/client.py:9-10`、`65-74` | 采集字段名与转换规则（`/1024**3`、保留两位小数） | 宿主机真实 CPU/内存数值、依赖安装状态 |
| 浏览器与前端运行时 | `web/index.html:7,119`、`web/app.js:262-265` | DOM 元素 ID、fetch 路径、10 秒轮询 | 浏览器缓存策略、真实网络延迟、用户交互时序 |

- **说明**：`agent/client.py:101-111` 的 `execute_command` 虽在仓库内，但它是**未挂载的模拟存根**，不是外部 Agent 服务的实现；不得据此推断 `/execute` 的真实行为。

## 3. 动态分发与运行期注入边界

| 动态机制位置（`路径:行号`） | 机制说明 | Agent 注意事项 |
|---|---|---|
| `server/main.py:18-20` | `sys.path.insert(0, parent)` 运行时注入导入路径 | 修改模块位置时需确认脚本直跑与包导入两种路径均可用 |
| `config.yaml:6-16` | `agents[]` 在运行期由 `AgentRegistry._load_config` 动态载入（`server/registry.py:22-39`） | 文件内容不在源码中；排障须读取实际 `config.yaml`，不可只看仓库默认值 |
| `config.yaml:19-21` | 巡检间隔与超时在启动时一次性读取（`server/main.py:57-58`） | 运行期改文件不生效；无热加载机制 |
| `web/app.js:3` | `API_BASE = '/api'` 相对路径常量 | 同域部署假设；跨域或子路径部署需同步修改 |
| `server/main.py:204`、`210`、`216` | `FileResponse` 指向 `web/` 下文件 | 文件缺失时运行时 500；`web/style.css` 当前即缺失 |

## 4. 静态分析与评测局限

1. **无自动化测试**：仓库无 `tests/`、无 pytest 配置、无 CI，无法给出"测试通过"结论；验证边界见 [构建启动与单测验证手册](dev-and-test.md)。
2. **无历史热度信号**：仓库仅 2 次提交且业务源码近 180 天零改动，本次未发现持续迭代热点或 fix/revert 共变簇；活跃度标注均基于静态证据与提交计数。
3. **弱命中纪律**：任何从语义近邻搜索得到的符号或配置键，下结论前必须 `Read` 原文核验字面存在；本套文档所有 `路径:行号` 均取自实际源码读取。
4. **外部权威文档**：`.wally/docs/apis/`、`.wally/docs/devops/`、`.wally/docs/sqls/`、`.wally/docs/unittest/`、`.wally/docs/integration_test/` 为 `wally-init` 建立的外部引用页，未在 INDEX 中复制正文，也不纳入 codewiki 管理页计数。

## 5. 共变耦合与修改清单（Agent Co-Change Playbook）

1. 新增外部依赖或黑盒调用：在本页第 2 节登记边界文件与不可见范围，并补一篇下游契约页。
2. 修改基准快照后：重新执行全量核验并更新 `.wiki-meta.json` 的 `commitHash`；含未提交源码时不得用 HEAD 声称已纳入基线。
3. 发现文档与源码冲突：以当前源码为准，回写对应页面并移除失效引用。

总路由见 [INDEX.md](../INDEX.md)；模块清单见 [组件技术架构总表](../architecture/index.md)。
