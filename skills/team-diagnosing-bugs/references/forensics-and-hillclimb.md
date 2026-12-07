# Trace / Heap SQLite 取证与 Hillclimb 定量爬山规程

> 按需加载参考（融合 `pstack` 的 `trace-forensics`、`heap-forensics` 与 `hillclimb`）。仅在面对超大性能 Trace、内存泄漏快照或具备确定性标量指标的迭代调优时读取。

## 一、Trace 与 Heap 快照 SQLite 取证（禁肉眼硬啃大 JSON）

1. **先入库再聚合**：遇到 `>5MB` 的 Chrome Trace（`.json`）、CPU Profile（`.cpuprofile`）或 V8 Heap Snapshot（`.heapsnapshot`），严禁整文件读入上下文。用 `/tmp` 一次性 Python 脚本解析节点/边或事件表导入临时 SQLite（如 `/tmp/forensics.db`），通过 SQL 聚合 `self_time`、`total_time`、`retained_size` Top-20 与支配树（Dominator）保活链。
2. **符号还原前置门禁（Symbol Resolution Gate）**：点名任何「最慢函数」或「泄漏持有者」前，必须先核对源码映射（Source Map / dSYM / DWARF 符号表）是否已还原。面对压缩混淆符号（如 `a.b`）未做还原时，只能报模块/Bundle 级归属并索取符号表，严禁盲猜业务函数名。
3. **双快照差分抓泄漏**：排查内存增长必采「基线态 T1 → 触发操作 GC 后 T2 → 重复 N 次 GC 后 T3」至少两组快照，只追随操作次数线性增长的对象构造器与闭包引用链（Retaining Path）。

## 二、Hillclimb 定量单变量爬山与反创可贴提速（仅限有确定性标量指标）

当优化目标具备**秒级可重跑、低噪声的标量基准脚本**（如吞吐 QPS、P95 耗时、包体积、评测准确率）时：

0. **数量级视角倒逼结构提速（反 `setTimeout`/局部补丁）**：面对显著性能瓶颈，先按数量级目标（如「能否快 10x~100x」）迫使方案优先落在前三级（砍掉整块无用工作、换索引与数据结构、批处理消跨进程往返），严禁叠 `setTimeout` 或脆弱局部缓存补丁；若某项目确属每帧/高频热路径或强包体积敏感场景，将该项目的预算上限（如 gzip 包体积阈值、特定 `.hot.ts` 热循环禁隐式分配）编码进项目自身的 CI/Lint 物理阻断，不在全局规则空喊口号。
1. **先冻结带双计数的评测器（Freeze the Harness）**：开工前锁死基准脚本、数据集与阈值（不改评测脚本凑分）；冻结的评测器必须同时打印 **`error_count`（错误计数）与 `work_done`（实际完成工作量计数）**，防止报错快退或漏 `await` 伪造假提速，并先连跑 `>=5` 次基线测出天然噪声带 `±σ`。
2. **单步单假设（One Lever per Iteration）**：每轮只改 1 个独立变量（用 `decision-log.sh` 逐轮记下保留与回滚原因防重踩），跑完基准对比基线：
   - **净收益超过噪声带（`Δ > 2σ`）、`error_count == 0` 且全量回归测试全绿** → `Keep`（独立小 commit 留痕）。
   - **持平、退化、落在噪声带内或引入天书复杂度** → 立即 `git checkout` / `Revert`。
3. **「目标涨幅 × 最少轮数下限」复合停机判据**：开工前写明复合停机条件（如「提速 `>=50%` 且至少尝试 `>=5` 轮独立假设」，防首轮撞大运早退；或「七级成本阶梯前六级均试完且连续 `3` 轮跨类别尝试未突破噪声带」），严禁擅自放宽阈值凑数。
