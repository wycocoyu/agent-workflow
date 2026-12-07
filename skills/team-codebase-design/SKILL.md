---
name: team-codebase-design
description: 设计深模块（小接口封装大复杂度）与执行代码库考古简化审计。触发词：代码结构、这层该不该加/删、要不要抽 X、接口太浅、认知成本、命名混乱、过度抽象、历史包袱、git 演变简化。SKIP：组织/Agent 分工边界不适用。
---

# Codebase Design

Design **deep modules**: a lot of behaviour behind a small interface, placed at a clean seam, testable through that interface. Use this language and these principles wherever code is being designed or restructured. The aim is leverage for callers, locality for maintainers, and testability for everyone.

## Glossary

Use these terms exactly: don't substitute "component," "service," "API," or "boundary." Consistent language is the whole point.

**Module**: anything with an interface and an implementation. Deliberately scale-agnostic: a function, class, package, or tier-spanning slice. _Avoid_: unit, component, service.

**Interface**: everything a caller must know to use the module correctly: the type signature, but also invariants, ordering constraints, error modes, required configuration, and performance characteristics. _Avoid_: API, signature (too narrow, they refer only to the type-level surface).

**Implementation**: what's inside a module, its body of code. Distinct from **Adapter**: a thing can be a small adapter with a large implementation (a Postgres repo) or a large adapter with a small implementation (an in-memory fake). Reach for "adapter" when the seam is the topic; "implementation" otherwise.

**Depth**: leverage at the interface. The amount of behaviour a caller (or test) can exercise per unit of interface they have to learn. A module is **deep** when a large amount of behaviour sits behind a small interface, **shallow** when the interface is nearly as complex as the implementation.

**Seam** _(Michael Feathers)_: a place where you can alter behaviour without editing in that place; the *location* at which a module's interface lives. Where to put the seam is its own design decision, distinct from what goes behind it. _Avoid_: boundary (overloaded with DDD's bounded context).

**Adapter**: a concrete thing that satisfies an interface at a seam. Describes *role* (what slot it fills), not substance (what's inside).

**Leverage**: what callers get from depth. More capability per unit of interface they learn. One implementation pays back across N call sites and M tests.

**Locality**: what maintainers get from depth. Change, bugs, knowledge, and verification concentrate in one place rather than spreading across callers. Fix once, fixed everywhere.

## Deep vs shallow

**Deep module** = small interface + lots of implementation:

```
┌─────────────────────┐
│   Small Interface   │  ← Few methods, simple params
├─────────────────────┤
│                     │
│  Deep Implementation│  ← Complex logic hidden
│                     │
└─────────────────────┘
```

**Shallow module** = large interface + little implementation (avoid):

```
┌─────────────────────────────────┐
│       Large Interface           │  ← Many methods, complex params
├─────────────────────────────────┤
│  Thin Implementation            │  ← Just passes through
└─────────────────────────────────┘
```

When designing an interface, ask:

- Can I reduce the number of methods?
- Can I simplify the parameters?
- Can I hide more complexity inside?

## Principles

- **Depth is a property of the interface, not the implementation.** A deep module can be internally composed of small, mockable, swappable parts; they just aren't part of the interface. A module can have **internal seams** (private to its implementation, used by its own tests) as well as the **external seam** at its interface.
- **The deletion test.** Imagine deleting the module. If complexity vanishes, it was a pass-through. If complexity reappears across N callers, it was earning its keep.
- **The interface is the test surface.** Callers and tests cross the same seam. If you want to test *past* the interface, the module is probably the wrong shape.
- **One adapter means a hypothetical seam. Two adapters means a real one.** Don't introduce a seam unless something actually varies across it.

## Designing for testability

Good interfaces make testing natural:

1. **Accept dependencies, don't create them.**

   ```typescript
   // Testable
   function processOrder(order, paymentGateway) {}

   // Hard to test
   function processOrder(order) {
     const gateway = new StripeGateway();
   }
   ```

2. **Return results, don't produce side effects.**

   ```typescript
   // Testable
   function calculateDiscount(cart): Discount {}

   // Hard to test
   function applyDiscount(cart): void {
     cart.total -= discount;
   }
   ```

3. **Small surface area.** Fewer methods = fewer tests needed. Fewer params = simpler test setup.

## Relationships

- A **Module** has exactly one **Interface** (the surface it presents to callers and tests).
- **Depth** is a property of a **Module**, measured against its **Interface**.
- A **Seam** is where a **Module**'s **Interface** lives.
- An **Adapter** sits at a **Seam** and satisfies the **Interface**.
- **Depth** produces **Leverage** for callers and **Locality** for maintainers.

## Rejected framings

- **Depth as ratio of implementation-lines to interface-lines** (Ousterhout): rewards padding the implementation. We use depth-as-leverage instead.
- **"Interface" as the TypeScript `interface` keyword or a class's public methods**: too narrow: interface here includes every fact a caller must know.
- **"Boundary"**: overloaded with DDD's bounded context. Say **seam** or **interface**.

## 物理阻断与依赖边界（Enforced Seam Boundaries · Matt Pocock 思想落地）

深模块不能只停留在 Prompt 劝导与口头约定，必须落到 CI 与构建工具的物理阻断上：

1. **入口文件边界（Entry-point boundary）**：外部调用方（业务层或其他模块）只能引用该模块根目录的公开入口文件（如 `index.ts`、`client.ts`），模块内部子目录（如 `lib/`、`internal/`）属于私有实现，对外部完全隐藏。
2. **模块内部自由引用（Intra-package freedom）**：模块自身的内部文件之间可以自由互相引用，不搞多余的内部隔阂。
3. **测试必须走入口文件（Tests through entry points）**：测试用例和外部调用方一样，必须通过根目录入口文件与公开接缝调用被测逻辑，严禁为了单测方便越级直接 import 内部私有子目录。
4. **零循环依赖（No cycles）**：模块间与包间严禁出现循环依赖。
5. **构建与 CI 硬检查阻断（Physical Linter Gate）**：
   - TypeScript/Node 项目：配置 `dependency-cruiser` 执行 `lint:boundaries` 检查，违规深层引用在 CI 阶段直接报错失败。
   - Go 项目：利用 Go 原生 `internal/` 目录访问控制机制，配合 `golangci-lint` 的 `depguard` 插件强卡引用。
   - Python 项目：通过模块 `__all__` 导出与 `import-linter` 执行契约边界阻断。

## Going deeper

- **Deepening a cluster given its dependencies**, see [DEEPENING.md](DEEPENING.md): dependency categories, seam discipline, and replace-don't-layer testing.
- **Exploring alternative interfaces**, see [DESIGN-IT-TWICE.md](DESIGN-IT-TWICE.md): spin up parallel sub-agents to design the interface several radically different ways, then compare on depth, locality, and seam placement.
- **Git archaeology & stranger cognitive-load audit**, see [COGNITIVE-AUDIT.md](COGNITIVE-AUDIT.md): distinguish intentional constraints vs. obsolete legacy baggage via Git history, and audit entry hops, implicit context, naming confusion, and shallow wrappers.
- **Behavior-preserving structural refactoring**, see [REFACTORING.md](REFACTORING.md): lock characterization tests at the public seam before touching internals, separate structural commits from bug fixes, and delete legacy shims in the same wave.
