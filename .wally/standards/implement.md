# 03 Implement · 编码与自测规范（`.wally/standards/implement.md`）

> **本文件作用**：约束 AI Agent 在编码实现、单元测试执行、增量覆盖率验证以及配套文档更新时的具体工程标准。
> **生效机制**：AI Agent 进入 `03 Implement` 阶段前必须先读取本文件（对应阶段产物 `03-implement.md`）。新建任务时本文件会自动冻结到 `.wally/plans/<任务>/standards/implement.md` 并写入 SHA-256 校验；后续修改仅对新任务生效，不影响进行中的任务。
> **边界说明**：本文件用于补充默认 SOP 的项目级要求，不替代质量门禁、真实命令证据或用户授权确认。

## 建议在本文件补充的内容

- **编码与安全红线**：代码风格、依赖引入限制、参数化 SQL、严禁明文密钥/硬编码内部域名等。
- **单测命令与覆盖率**：项目推荐的 UT / lint 执行命令、需要重点覆盖的边界条件与测试目录约定。
- **文档与证据记录**：改动后需要同步更新的文档路径，以及在 `03-implement.md` 记录真实命令与退出码。

## 阶段要求 / Requirements

<!-- wally:standards:instructions:start -->

<!-- wally:standards:instructions:end -->
