---
name: resolving-merge-conflicts
description: "Use when you need to resolve an in-progress git merge/rebase conflict."
---

1. **See the current state** of the merge/rebase. Check git history, and the conflicting files.

2. **Find the primary sources** for each conflict. Understand deeply why each change was made, and what the original intent was. Read the commit messages, check the PRs, check original issues/tickets.

3. **Resolve each hunk.** Preserve both intents where possible. Where incompatible, pick the one matching the merge's stated goal and note the trade-off. Do **not** invent new behaviour or bundle drive-by refactors while resolving conflicts. Always resolve; never `--abort`.
   - **Lockfiles (`package-lock.json`, `pnpm-lock.yaml`, `yarn.lock`, `bun.lock`, `Cargo.lock`, `uv.lock`, `go.sum`)**: never hand-edit conflict markers in lockfiles; check out one side and regenerate cleanly with the project's package manager.

4. Discover the project's **automated checks** and run them — typically typecheck, then tests, then format. Fix anything the merge broke.

5. **Finish the merge/rebase.** Confirm zero leftover `<<<<<<<` / `=======` / `>>>>>>>` markers (`git diff --check`), stage everything, and commit (or continue rebasing until complete). Never run `git push` or create tags during conflict resolution without explicit user authorization.
