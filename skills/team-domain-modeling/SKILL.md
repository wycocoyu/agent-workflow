---
name: team-domain-modeling
description: '[领域建模] Build and sharpen a project''s domain model. Use when discussing codebase terminology, writing or editing a CONTEXT.md, or recording or editing an ADR. Chinese triggers: 术语, 对齐术语, 术语表, 领域建模, 写 ADR, 记决策, 概念打架.'
---

# Domain Modeling

Actively build and sharpen the project's domain model as you design. This is the *active* discipline: challenging terms, inventing edge-case scenarios, and writing the glossary and decisions down the moment they crystallise. (Merely *reading* `CONTEXT.md` for vocabulary is not this skill: that's a one-line habit any skill can do. This skill is for when you're changing the model, not just consuming it.)

## File structure

Most repos have a single context:

```
/
├── CONTEXT.md
├── docs/
│   └── adr/
│       ├── 0001-event-sourced-orders.md
│       └── 0002-postgres-for-write-model.md
└── src/
```

If a `CONTEXT-MAP.md` exists at the root, the repo has multiple contexts. The map points to where each one lives:

```
/
├── CONTEXT-MAP.md
├── docs/
│   └── adr/                          ← system-wide decisions
├── src/
│   ├── ordering/
│   │   ├── CONTEXT.md
│   │   └── docs/adr/                 ← context-specific decisions
│   └── billing/
│       ├── CONTEXT.md
│       └── docs/adr/
```

Create files lazily: only when you have something to write. If no `CONTEXT.md` exists, create one when the first term is resolved. If no `docs/adr/` exists, create it when the first ADR is needed.

## During the session

### Challenge against the glossary

When the user uses a term that conflicts with the existing language in `CONTEXT.md`, call it out immediately. "Your glossary defines 'cancellation' as X, but you seem to mean Y. Which is it?"

When a term collides with one already settled in this conversation or in the team's rules, name the collision on the spot, same way.

### Sharpen fuzzy language & Reframe unlabelled problems

When the user uses vague or overloaded terms, propose a precise canonical term. "You're saying 'account': do you mean the Customer or the User? Those are different things."

When the user describes a novel or hard-to-name mechanism in plain words and wants expert framing (`reframe` / 术语升维):
1. **Disambiguate first**: if their words could describe 2–3 distinct problem shapes, name each candidate term and the observable sign that separates them, then pick the likeliest with a 1-line reason.
2. **Rank 6–10 high-leverage domain/systems terms** by how much each changes what gets built: give 1-sentence plain meaning, which phrase of the user's description it replaces, 1 real open-source system or paper that uses it that way (open and verify every link; cut any citation you cannot verify), and what concrete prompt lever it unlocks.
3. **Borrow from 2 neighboring fields** that solved the same structural shape: state what transfers AND explicitly where the analogy breaks, then rewrite the problem statement cleanly with the settled terms.

### Discuss concrete scenarios

When domain relationships are being discussed, stress-test them with specific scenarios. Invent scenarios that probe edge cases and force the user to be precise about the boundaries between concepts.

### Cross-reference with code

When the user states how something works, check whether the code agrees. If you find a contradiction, surface it: "Your code cancels entire Orders, but you just said partial cancellation is possible. Which is right?"

### Update CONTEXT.md inline

When a term is resolved, update `CONTEXT.md` right there. Don't batch these up: capture them as they happen. Use the format in [CONTEXT-FORMAT.md](./CONTEXT-FORMAT.md).

`CONTEXT.md` should be totally devoid of implementation details. Do not treat `CONTEXT.md` as a spec, a scratch pad, or a repository for implementation decisions. It is a glossary and nothing else.

### Offer ADRs sparingly

Only offer to create an ADR when all three are true:

1. **Hard to reverse**: the cost of changing your mind later is meaningful
2. **Surprising without context**: a future reader will wonder "why did they do it this way?"
3. **The result of a real trade-off**: there were genuine alternatives and you picked one for specific reasons

If any of the three is missing, skip the ADR. Use the format in [ADR-FORMAT.md](./ADR-FORMAT.md).
