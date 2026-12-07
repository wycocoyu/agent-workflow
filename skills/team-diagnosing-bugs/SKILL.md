---
name: team-diagnosing-bugs
description: '[排障] 疑难 Bug 与性能退化诊断闭环：先建立可复现红灯反馈回路再提假设。用于排查报错、挂死、变慢、复现不了或找根因（触发词：帮我排查、定位问题、找根因、报错了）。SKIP：根因已知直接改码或建单查单时不用。'
---

# Diagnosing Bugs

A discipline for hard bugs. Skip phases only when explicitly justified.

When exploring the codebase, read `CONTEXT.md` (if it exists) to get a clear mental model of the relevant modules, and check ADRs in the area you're touching.

## Surface wider findings while diagnosing

As evidence appears, tell the user when a local symptom points to a shared mechanism or architecture issue; do not defer it to the post-mortem. Check related callers, ownership, invariants, test seams, and neighboring failure modes.

Keep the point fix and wider prevention proposal separate. Continue the bounded diagnosis or fix, and ask before expanding scope or changing architecture, security, external side effects, or irreversible behavior. Suggest a document, checklist, or Skill when the lesson is repeatable.

## Redact

This skill has you show commands, outputs and captured artifacts. **Redact every secret first** — write `<REDACTED>` in its place. Build loops against env vars, so the credential stays in the environment rather than in what you show. Captured artifacts carry auth headers: quote only the lines that carry the signal.

If the redacted output is not enough to diagnose the bug, say so and ask the user.

## Phase 0 — 双路轻量前置探查（现状报错定型 × OV 历史对账）

跳过盲目猜想与漫长推理，先调用 AGY 自身轻量只读子 Agent（`scout` / `research`，或轻量 `flash_lite` 档位）并行拉起两个只读探针扫一眼（不再调用 OpenCode）：

1. **探针 A：现状报错定型（Signal Probe · `scout` 只读探查）**
   - 目标：只读分析当次报错日志、崩溃堆栈、输入参数与代码行号。
   - 调度方式：`invoke_subagent(TypeName="scout", Model="flash", ...)`（或直接原生只读 `rg`/`read_file`）。
   - 产出：输出 1~2 行无法伪造的报错特征（错误码、异常类、具体行号、关键上下文）。
2. **探针 B：历史对账与知识库召回（History & OV Probe · `research` 只读召回）**
   - 目标：拿探针 A 提取的特征词，快速检索团队知识库（团队知识库 / Wiki）、本仓 `docs/pitfalls.md` 以及近期 Git 提交日志。
   - 调度方式：`invoke_subagent(TypeName="research", ...)`（或直接检索 `OV` 与 `git log`）。
   - 产出：秒级判定历史上是否有完全同类的暗坑记录或已知绕行方案。

### 探查结果分流：
- **分支 A（命中历史记录）**：直接提取历史结论与既有方案，走快捷验证与局部修复，无需从零推导。
- **分支 B（未命中历史记录）**：确认属于全新未知缺陷，带着探针 A 定型的精准报错特征，直接进入 Phase 1 构建最小复现反馈环。

## Phase 1 — Build a feedback loop

**This is the skill.** Everything else is mechanical. If you have a **tight** pass/fail signal for the bug — one that goes red on _this_ bug — you will find the cause; bisection, hypothesis-testing, and instrumentation all just consume it. If you don't have one, no amount of staring at code will save you.

Spend disproportionate effort here. **Be aggressive. Be creative. Refuse to give up.**

### Ways to construct one — try them in roughly this order

1. **Failing test** at whatever seam reaches the bug — unit, integration, e2e.
2. **Curl / HTTP script** against a running dev server.
3. **CLI invocation** with a fixture input, diffing stdout against a known-good snapshot.
4. **Headless browser script** (Playwright / Puppeteer) — drives the UI, asserts on DOM/console/network.
5. **Replay a captured trace.** Save a real network request / payload / event log to disk; replay it through the code path in isolation.
6. **Throwaway harness.** Spin up a minimal subset of the system (one service, mocked deps) that exercises the bug code path with a single function call.
7. **Property / fuzz loop.** If the bug is "sometimes wrong output", run 1000 random inputs and look for the failure mode.
8. **Bisection harness.** If the bug appeared between two known states (commit, dataset, version), automate "boot at state X, check, repeat" so you can `git bisect run` it.
9. **Differential loop.** Run the same input through old-version vs new-version (or two configs) and diff outputs.
10. **HITL bash script.** Last resort. If a human must click, drive _them_ with `scripts/hitl-loop.template.sh` so the loop is still structured. Captured output feeds back to you.

Build the right feedback loop, and the bug is 90% fixed.

### Tighten the loop

Treat the loop as a product. Once you have _a_ loop, **tighten** it:

- Can I make it faster? (Cache setup, skip unrelated init, narrow the test scope.)
- Can I make the signal sharper? (Assert on the specific symptom, not "didn't crash".)
- Can I make it more deterministic? (Pin time, seed RNG, isolate filesystem, freeze network.)

A 30-second flaky loop is barely better than no loop; a 2-second deterministic one is tight — a debugging superpower.

### Non-deterministic bugs

The goal is not a clean repro but a **higher reproduction rate**. Loop the trigger 100×, parallelise, add stress, narrow timing windows, inject sleeps. A 50%-flake bug is debuggable; 1% is not — keep raising the rate until it's debuggable.

### When you genuinely cannot build a loop

Stop and say so explicitly. List what you tried. Ask the user for: (a) access to whatever environment reproduces it, (b) a redacted captured artifact (HAR file, log dump, core dump, screen recording with timestamps), or (c) permission to add temporary production instrumentation. Do **not** proceed to hypothesise without a loop.

### Completion criterion — a tight loop that goes red

Phase 1 is done when the loop is **tight** and **red-capable**: you can name **one command** — a script path, a test invocation, a curl — that you have **already run at least once** (show the invocation and its output, redacted), and that is:

- [ ] **Red-capable** — it drives the actual bug code path and asserts the **user's exact symptom**, so it can go red on this bug and green once fixed. Not "runs without erroring" — it must be able to _catch this specific bug_.
- [ ] **Deterministic** — same verdict every run (flaky bugs: a pinned, high reproduction rate, per above).
- [ ] **Fast** — seconds, not minutes.
- [ ] **Agent-runnable** — you can run it unattended; a human in the loop only via `scripts/hitl-loop.template.sh`.

If you catch yourself reading code to build a theory before this command exists, **stop — jumping straight to a hypothesis is the exact failure this skill prevents.** No red-capable command, no Phase 2.

## Phase 2 — Reproduce + minimise

Run the loop. Watch it go red — the bug appears.

Confirm:

- [ ] The loop produces the failure mode the **user** described — not a different failure that happens to be nearby. Wrong bug = wrong fix.
- [ ] The failure is reproducible across multiple runs (or, for non-deterministic bugs, reproducible at a high enough rate to debug against).
- [ ] You have captured the exact symptom (error message, wrong output, slow timing) so later phases can verify the fix actually addresses it.

### Minimise

Once it's red, shrink the repro to the **smallest scenario that still goes red**. Cut inputs, callers, config, data, and steps **one at a time**, re-running the loop after each cut — keep only what's load-bearing for the failure.

Why bother: a minimal repro shrinks the hypothesis space in Phase 3 (fewer moving parts left to suspect) and becomes the clean regression test in Phase 5.

Done when **every remaining element is load-bearing** — removing any one of them makes the loop go green.

Do not proceed until you have reproduced **and** minimised.

## Phase 3 — Hypothesise

Generate **3–5 ranked hypotheses** before testing any of them. Single-hypothesis generation anchors on the first plausible idea.

Each hypothesis must be **falsifiable**: state the prediction it makes.

> Format: "If <X> is the cause, then <changing Y> will make the bug disappear / <changing Z> will make it worse."

If you cannot state the prediction, the hypothesis is a vibe — discard or sharpen it.

**Show the ranked list to the user before testing.** They often have domain knowledge that re-ranks instantly ("we just deployed a change to #3"), or know hypotheses they've already ruled out. Cheap checkpoint, big time saver. Don't block on it — proceed with your ranking if the user is AFK.

## Phase 4 — Instrument

Each probe must map to a specific prediction from Phase 3. **Change one variable at a time.**

Tool preference:

1. **Debugger / REPL inspection** if the env supports it. One breakpoint beats ten logs.
2. **Targeted logs** at the boundaries that distinguish hypotheses.
3. Never "log everything and grep".

**Tag every debug log** with a unique prefix, e.g. `[DEBUG-a4f2]`. Cleanup at the end becomes a single grep. Untagged logs survive; tagged logs die.

**Perf branch（对齐 `benchmark-checklist` 与 `perf-issue` 七级阶梯，禁凭单次跑分报喜）.** For performance regressions, logs are usually wrong. Establish a baseline measurement (timing harness, `performance.now()`, profiler, query plan), then bisect.
- **性能优化七级成本阶梯（由最高杠杆到最低杠杆依次尝试）**：`1. 不做（砍无用工作） → 2. 不重做（记忆化/缓存） → 3. 少做（裁剪字段/批量合并 N+1） → 4. 晚做（按需懒加载） → 5. 后台做（异步移出关键路径） → 6. 并发做（独立 I/O 并行） → 7. 更廉价做（微调底层数据结构/热循环）`。前四级未排查前严禁直接钻第 7 级微优化；大体积火焰图/Heap 快照导入 SQLite 分析与自动爬山调优见 [references/forensics-and-hillclimb.md](references/forensics-and-hillclimb.md)。
- **7 项跑分硬门禁**（每次报价必附 `(运行次数, 波动区间, 限制资源)` 三元组，缺一仅标 **`Inconclusive`**）：
1. **瓶颈限制器（Why not double?）**：用实际 profile / 系统计数指出限制资源并映射到源码行，测前先写明可改变结论的阈值
2. **同等生产配置（Tuned）**：双侧使用一致的 release 编译、连接池与缓存预热态，禁拿 debug 版对比 release 版
3. **物理上限校验（Limits）**：核算吞吐 vs 带宽/核数，仅占全链路 10% 的函数最多提速约 11%，超限必是假工作或缓存短路
4. **错误归零（Errors）**：统计并校验非成功返回与错误结果（快速报错会伪造假提速）
5. **交替复现（A-B-A-B）**：至少交替运行 5 次取中位数与波动区间，差距小于单侧波动即无显著差异
6. **端到端相关性（End-to-End）**：微基准旁必标注在真实用户等待链路中的耗时占比
7. **工作确实进入计时区（Did it happen?）**：核对写入、请求或计算确实完成，防惰性求值/未 await/超时造假

## Phase 5 — Fix + regression test

Write the regression test **before the fix** — but only if there is a **correct seam** for it.

A correct seam is one where the test exercises the **real bug pattern** as it occurs at the call site. If the only available seam is too shallow (single-caller test when the bug needs multiple callers, unit test that can't replicate the chain that triggered the bug), a regression test there gives false confidence.

**If no correct seam exists, that itself is the finding.** Note it. The codebase architecture is preventing the bug from being locked down. Flag this for the next phase.

If a correct seam exists:

1. Turn the minimised repro into a failing test at that seam.
2. Watch it fail, and vet the test with the two-edit check (`Test Behavior, Not Implementation`): intentionally breaking external behavior must fail the test, while refactoring internals without changing external outputs must keep it green. If you forced the red by mutating code or a fixture, `diff` against a pristine copy to prove the mutation landed before you trust it.
3. Apply the fix — **Legitimate-State Guard Rule**: before adding any narrow conditional guard (`if (!x) return`), trace all callers that can legitimately produce that state so your guard does not silently mask valid empty/edge states or drop real upstream failures.
4. Watch it pass.
5. Re-run the Phase 1 feedback loop against the original (un-minimised) scenario.

## Phase 6 — Cleanup + post-mortem

Required before declaring done:

- [ ] Original repro no longer reproduces (re-run the Phase 1 loop)
- [ ] Regression test passes (or absence of seam is documented)
- [ ] All `[DEBUG-...]` instrumentation removed (`grep` the prefix)
- [ ] Throwaway prototypes deleted (or moved to a clearly-marked debug location)
- [ ] The hypothesis that turned out correct is stated in the commit / PR message — so the next debugger learns
- [ ] **Cheap observability check**: if reproducing required heavy ad-hoc logs, assess whether 1 cheap always-on signal (structured error code, counter, or boundary invariant assertion — never hot-path log spam) belongs in production so future incidents self-diagnose.

Record what would have prevented this bug. When the diagnosis involved complex cross-module investigations, subtle timing bugs, or multiple failed attempts, invoke the `team-retro` skill to run the 6-layer prevention funnel (test assertion -> linter boundary -> deep seam -> review gate -> pitfall doc -> instruction trimming) and turn the incident into permanent physical guardrails. If the answer involves architectural change (no good test seam, tangled callers, hidden coupling), hand off to `/team-improve-codebase-architecture` with the specifics. Surface the recommendation as soon as evidence supports it, and implement broader change only with user agreement.
