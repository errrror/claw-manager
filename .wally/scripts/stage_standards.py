"""Portable six-stage Markdown policy contract shared by init, standalone SOP and factory."""
import hashlib
import json
from pathlib import Path
import re

STAGES = ("clarify", "plan", "implement", "build", "it", "commit")
PHASES = {"implement": "ut", "build": "deploy", "it": "it"}
TITLES = {"clarify": "Clarify", "plan": "Plan", "implement": "Implement", "build": "Build", "it": "IT", "commit": "Commit"}
FIELD_TITLES = {"instructions": "阶段要求 / Requirements", "references": "参考文件 / References", "output_template": "输出格式 / Output", "execution": "执行方法 / Execution"}
STAGE_GUIDES = {
    "clarify": {
        "code": "01",
        "label": "需求澄清",
        "artifact": "01-clarify.md",
        "role": "约束 AI Agent 在需求澄清阶段如何向用户提问、界定范围与非目标、对齐领域口径以及编写验收标准（本阶段禁止改动业务源码）。",
        "tips": (
            "**必问澄清项**：例如影响模块、新旧兼容边界、权限/安全要求、灰度和回滚预期。",
            "**领域术语与业务口径**：本项目专有名词、状态枚举定义或容易混淆的规则说明。",
            "**范围与验收约定**：如何明确 Non-goals，以及 `01-clarify.md` 中必须包含的可测试验收条目。",
        ),
    },
    "plan": {
        "code": "02",
        "label": "方案设计",
        "artifact": "02-plan.md",
        "role": "约束 AI Agent 在方案设计阶段的架构边界、改动范围评估、兼容性/迁移分析、测试设计与回滚预案。",
        "tips": (
            "**架构与目录约束**：分层原则、禁止越权修改的核心模块、需复用的公共组件或接口契约。",
            "**兼容性与风险评估**：数据库变更、协议前后兼容、多仓联动与性能影响检查点。",
            "**测试与回滚设计**：要求在 `02-plan.md` 中列明关键 UT/IT 用例清单及可执行的回滚步骤。",
        ),
    },
    "implement": {
        "code": "03",
        "label": "编码与自测",
        "artifact": "03-implement.md",
        "role": "约束 AI Agent 在编码实现、单元测试执行、增量覆盖率验证以及配套文档更新时的具体工程标准。",
        "tips": (
            "**编码与安全红线**：代码风格、依赖引入限制、参数化 SQL、严禁明文密钥/硬编码内部域名等。",
            "**单测命令与覆盖率**：项目推荐的 UT / lint 执行命令、需要重点覆盖的边界条件与测试目录约定。",
            "**文档与证据记录**：改动后需要同步更新的文档路径，以及在 `03-implement.md` 记录真实命令与退出码。",
        ),
    },
    "build": {
        "code": "04",
        "label": "测试环境部署",
        "artifact": "04-deploy.md",
        "role": "约束 AI Agent 在测试环境部署（含产物构建、环境发布、健康检查与异常回滚）时的操作步骤与授权边界。",
        "tips": (
            "**构建与打包方式**：构建命令、依赖环境、编译参数或镜像构建入口。",
            "**测试环境部署流程**：目标环境说明、部署命令/指南路径、需要的用户确认前置条件。",
            "**生效验证与回滚**：服务启动检查、版本号/日志核验方法，以及部署失败时的回滚操作。",
        ),
    },
    "it": {
        "code": "05",
        "label": "集成测试",
        "artifact": "05-it.md",
        "role": "约束 AI Agent 在集成测试 / 端到端验证阶段的环境准备、测试执行命令、通过判据与回归检查要求。",
        "tips": (
            "**测试入口与命令**：集成测试、接口测试或浏览器 E2E 测试的真实执行命令与参数。",
            "**环境与数据准备**：依赖的外部服务、测试账号/Mock 配置、测试前后数据清理约定。",
            "**验收判据与未验证披露**：明确判定通过的标准，以及受限于环境未覆盖项的如实记录方式。",
        ),
    },
    "commit": {
        "code": "06",
        "label": "评审与提交",
        "artifact": "06-review-commit.md",
        "role": "约束 AI Agent 在代码自审、分支提交、创建 PR / MR 与最终交付检查时的质量标准。",
        "tips": (
            "**代码评审重点**：安全、并发、资源释放、错误处理、前端适配与无无关改动等自查清单。",
            "**分支与提交规范**：分支命名约定、Commit Message 格式，以及需要一并提交或禁止提交的文件。",
            "**PR / MR 交付要求**：描述模板必填项（变更摘要、验证命令与结果、未验证项、关联需求单号）。",
        ),
    },
}


def default_header(stage):
    guide = STAGE_GUIDES[stage]
    tips = "\n".join("- " + item for item in guide["tips"])
    return (
        "# " + guide["code"] + " " + TITLES[stage] + " · " + guide["label"] + "规范（`.wally/standards/" + stage + ".md`）\n\n"
        "> **本文件作用**：" + guide["role"] + "\n"
        "> **生效机制**：AI Agent 进入 `" + guide["code"] + " " + TITLES[stage] + "` 阶段前必须先读取本文件（对应阶段产物 `" + guide["artifact"] + "`）。"
        "新建任务时本文件会自动冻结到 `.wally/plans/<任务>/standards/" + stage + ".md` 并写入 SHA-256 校验；后续修改仅对新任务生效，不影响进行中的任务。\n"
        "> **边界说明**：本文件用于补充默认 SOP 的项目级要求，不替代质量门禁、真实命令证据或用户授权确认。\n\n"
        "## 建议在本文件补充的内容\n\n"
        + tips + "\n"
    )


def marker(field, side):
    return "<!-- wally:standards:" + field + ":" + side + " -->"


def inside(root, relative):
    root = Path(root).resolve()
    path = root / relative
    try:
        path.resolve().relative_to(root)
    except ValueError:
        raise ValueError("stage standards path escapes repository: " + relative)
    for parent in [path] + list(path.parents):
        if parent == root:
            break
        if parent.is_symlink():
            raise ValueError("stage standards path contains symlink: " + relative)
    return path


def section(text, field):
    start, end = marker(field, "start"), marker(field, "end")
    if start not in text and end not in text:
        return None
    if text.count(start) != 1 or text.count(end) != 1 or text.index(start) >= text.index(end):
        raise ValueError("invalid stage standards markers: " + field)
    return text.split(start, 1)[1].split(end, 1)[0].strip()


def parse(text):
    """Plain Markdown is accepted as requirements; managed sections round-trip separately."""
    if len(text) > 128000:
        raise ValueError("stage standards file too large")
    instructions = section(text, "instructions")
    managed = "<!-- wally:standards:" in text
    if managed and instructions is None:
        raise ValueError("missing stage requirements section")
    refs = section(text, "references") or ""
    output = section(text, "output_template") or ""
    execution = section(text, "execution")
    method = None
    if execution:
        if not execution.startswith("```json\n") or not execution.endswith("\n```"):
            raise ValueError("execution section must be a JSON code block")
        method = json.loads(execution[len("```json\n"):-len("\n```")])
        if not isinstance(method, dict):
            raise ValueError("execution method must be an object")
    return {"instructions": instructions if managed else text.strip(),
            "references": [line[2:] if line.startswith("- ") else line for line in refs.splitlines() if line.strip()],
            "output_template": output, "document": text}, method


def render(stage, fields=None, method=None, previous=""):
    """Patch only managed sections, retaining hand-written content outside those sections."""
    fields = fields or {}
    values = {"instructions": fields.get("instructions", ""),
              "references": "\n".join("- " + p for p in fields.get("references", [])),
              "output_template": fields.get("output_template", "")}
    if method is not None:
        values["execution"] = "```json\n" + json.dumps(method, ensure_ascii=False, indent=2) + "\n```"
    text = previous or fields.get("document", "")
    if text and "<!-- wally:standards:" not in text:
        # Plain hand-authored Markdown is shown and edited as one requirements field.
        text = fields.get("instructions", text).rstrip() + "\n"
        values.pop("instructions")
    if not text:
        text = default_header(stage)
    for field, value in values.items():
        start, end = marker(field, "start"), marker(field, "end")
        current = section(text, field)
        if current is not None:
            begin, finish = text.index(start) + len(start), text.index(end)
            text = text[:begin] + "\n" + value + "\n" + text[finish:]
        elif value or field == "instructions":
            text = text.rstrip() + "\n\n## " + FIELD_TITLES[field] + "\n\n" + start + "\n" + value + "\n" + end + "\n"
    return text


def documents(root):
    """A newly configured repository must contain all six files, never a partial set."""
    paths = {stage: inside(root, ".wally/standards/" + stage + ".md") for stage in STAGES}
    if not any(path.exists() for path in paths.values()):
        return {}
    result = {}
    for stage, path in paths.items():
        if not path.is_file():
            raise ValueError("missing required stage standards: .wally/standards/" + stage + ".md")
        if path.stat().st_size > 512000:
            raise ValueError("stage standards file too large: " + stage)
        text = path.read_text(encoding="utf-8")
        parse(text)
        result[stage] = text
    return result


def load(root, execution=None):
    """Markdown owns stage requirements and any explicitly configured execution method."""
    docs = documents(root)
    if not docs:
        return None
    config = {"schema": 1, "stages": {}, "execution_config": json.loads(json.dumps(execution or {"schema": 1}))}
    for stage, text in docs.items():
        fields, method = parse(text)
        config["stages"][stage] = fields
        if method is not None and stage in PHASES:
            config["execution_config"][PHASES[stage]] = method
    return config


def task_files(root, defaults=False):
    """Freeze all stage dependencies and record their digests for subsequent stage routing."""
    docs = documents(root)
    if not docs:
        if not defaults:
            return {}
        docs = {stage: render(stage) for stage in STAGES}
    files, manifest = {}, {"schema": 1, "stages": {}}
    for stage, text in docs.items():
        path = "standards/" + stage + ".md"
        files[path] = text
        manifest["stages"][stage] = {"path": path, "source": ".wally/standards/" + stage + ".md", "sha256": hashlib.sha256(text.encode()).hexdigest()}
    files["standards-manifest.json"] = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    return files


def required_document(root, task, stage):
    """A task declaring stage snapshots may not silently fall back to current repository files."""
    task = Path(task)
    manifest_path = inside(root, str(task.relative_to(Path(root)) / "standards-manifest.json"))
    if not manifest_path.is_file():
        if (task / "standards").exists() or any("<!-- wally:stage-standard -->" in p.read_text(encoding="utf-8") for p in task.glob("0[1-6]-*.md")):
            raise ValueError("missing required stage standards manifest")
        return None  # Historical tasks keep their original contract.
    manifest = json.loads(manifest_path.read_text())
    if manifest.get("schema") != 1 or set(manifest.get("stages", {})) != set(STAGES):
        raise ValueError("invalid stage standards manifest")
    row = manifest["stages"][stage]
    if row.get("path") != "standards/" + stage + ".md":
        raise ValueError("invalid stage standards snapshot path")
    path = inside(root, str(task.relative_to(Path(root)) / row["path"]))
    if not path.is_file():
        raise ValueError("missing required stage standards snapshot: " + str(path))
    text = path.read_text(encoding="utf-8")
    if hashlib.sha256(text.encode()).hexdigest() != row["sha256"]:
        raise ValueError("stage standards snapshot changed; restore the bound version before proceeding")
    return path, text


def stage_notice(stage):
    """Return the task-bound stage standard notice appended to a phase file."""
    return (
        "\n\n<!-- wally:stage-standard -->\n## 本阶段必读依赖 / Required stage policy\n\n"
        "执行本阶段前必须读取 [" + stage + ".md](./standards/" + stage + ".md)。"
        "缺失或摘要不匹配时停止该阶段；不得跳过或改读仓库最新配置。\n"
        "Read this task-bound Markdown before acting. Missing or changed snapshots block this stage.\n"
    )


def strip_stage_notice(text, stage):
    """Remove only the injected stage standard notice so empty-template checks remain accurate."""
    notice = stage_notice(stage).strip()
    return text.replace(notice, "").strip()


def attach_task(files, root, defaults=False):
    """Attach frozen per-stage Markdown dependencies to every new phase artifact."""
    snapshots = task_files(root, defaults=defaults)
    if not snapshots:
        return
    phase_files = ("01-clarify.md", "02-plan.md", "03-implement.md", "04-deploy.md", "05-it.md", "06-review-commit.md")
    for stage, filename in zip(STAGES, phase_files):
        if filename in files:
            files[filename] += stage_notice(stage)
    files.update(snapshots)
