# 行为等价重构规程（Behavior-Preserving Refactoring）

> 融合 Martin Fowler 重构纪律与 `pstack/refactor`。当目标是清理结构坏味道、下沉深模块或收拢散乱状态（而非改业务行为）时加载。

## 四条硬纪律

1. **先在公开接缝锁特征测试（Characterization Tests First）**：
   - 动内部结构前，先核查公开入口（Seam）是否已有覆盖主路径与关键边界的行为测试。
   - **严禁拿 `tsc` / Linter / 编译通过冒充行为测试**。缺测试时先针对现有真实行为补齐特征测试并跑绿，再动手重构。
2. **结构重构与行为修改物理隔离（Separate Hats）**：
   - 重构步只改结构，严禁顺手修潜藏 Bug 或偷改返回值/报错文案（发现真 Bug 先记下，待结构步全绿提交后再单开行为修复 commit）。
3. **同波迁移调用方并删净旧壳（No Legacy / V2 Shims）**：
   - 仓库内可触达的所有调用方必须在同一波重构中一并迁移到新接口，当场删掉旧函数与兼容转发层。
   - 严禁留下 `fooV2`、`newBar`、`LegacyAdapter` 或无人消费的兼容分支（外部公开 SDK 需按 SemVer 弃用的除外）。
4. **可变状态五级压缩（Mutable State Compression）**：
   - 重构散乱状态时按「不可变局部 `const` → 函数内受限局部变量 → 模块私有封装状态 → 单一权威 Store → 跨模块可变全局（禁止）」自顶向下压缩作用域。
