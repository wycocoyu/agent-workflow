import importlib.machinery
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
WT_CTL_PATH = REPO_ROOT / "scripts/wt-ctl"


def _load_wt_ctl():
    loader = importlib.machinery.SourceFileLoader("wt_ctl", str(WT_CTL_PATH))
    spec = importlib.util.spec_from_loader("wt_ctl", loader)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    loader.exec_module(mod)
    return mod


wt_ctl = _load_wt_ctl()


class WtCtlTest(unittest.TestCase):
    def _git(self, cwd: Path, *args: str) -> str:
        env = {
            **os.environ,
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@t",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@t",
        }
        res = subprocess.run(["git", *args], cwd=cwd, env=env, capture_output=True, text=True, check=True)
        return res.stdout.strip()

    def test_new_branches_strictly_from_upstream_main_not_dirty_feature_head(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            upstream_bare = root / "upstream.git"
            fork_bare = root / "fork.git"
            local_repo = root / "powercontext"

            self._git(root, "init", "--bare", "-b", "main", str(upstream_bare))
            self._git(root, "init", "--bare", "-b", "main", str(fork_bare))
            self._git(root, "clone", str(fork_bare), str(local_repo))

            # Seed initial main commit on upstream & local
            (local_repo / "README.md").write_text("base main v1\n", encoding="utf-8")
            self._git(local_repo, "add", "README.md")
            self._git(local_repo, "commit", "-m", "init main")
            self._git(local_repo, "remote", "add", "upstream", str(upstream_bare))
            self._git(local_repo, "push", "upstream", "main")
            self._git(local_repo, "push", "origin", "main")
            upstream_main_sha = self._git(local_repo, "rev-parse", "HEAD")

            # Simulate primary checkout stranded on an unmerged PR branch!
            self._git(local_repo, "checkout", "-b", "feat/old-unmerged-pr")
            (local_repo / "old_pr_only.txt").write_text("do not leak into new worktree\n", encoding="utf-8")
            self._git(local_repo, "add", "old_pr_only.txt")
            self._git(local_repo, "commit", "-m", "old unmerged commit")

            info = wt_ctl.create_fresh_worktree(local_repo, "fix/new-task")
            wt_path = Path(info["worktree"])
            self.assertTrue(wt_path.is_dir())
            self.assertEqual(info["base"], "upstream/main")
            self.assertFalse((wt_path / "old_pr_only.txt").exists())
            parent_sha = self._git(wt_path, "rev-parse", "HEAD")
            self.assertEqual(parent_sha, upstream_main_sha)

            # Calling again for the same branch is idempotent (reused=true)
            info2 = wt_ctl.create_fresh_worktree_offline(local_repo, "fix/new-task")
            self.assertEqual(info2["reused"], "true")
            self.assertEqual(info2["worktree"], info["worktree"])

    def test_dual_remote_fork_push_detection_and_park_resume_lifecycle(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            upstream_bare = root / "upstream.git"
            fork_bare = root / "fork-user.git"
            local_repo = root / "demo-repo"

            self._git(root, "init", "--bare", "-b", "main", str(upstream_bare))
            self._git(root, "init", "--bare", "-b", "main", str(fork_bare))
            self._git(root, "clone", str(upstream_bare), str(local_repo))
            (local_repo / "app.py").write_text("v1\n", encoding="utf-8")
            self._git(local_repo, "add", "app.py")
            self._git(local_repo, "commit", "-m", "main v1")
            self._git(local_repo, "push", "origin", "main")
            self._git(local_repo, "remote", "add", "fork", str(fork_bare))

            # Create worktree, commit & push ONLY to `fork` remote (like OpenViking!)
            info = wt_ctl.create_fresh_worktree_offline(local_repo, "fix/pr-8959")
            wt_path = Path(info["worktree"])
            (wt_path / "app.py").write_text("v2-fix\n", encoding="utf-8")
            self._git(wt_path, "add", "app.py")
            self._git(wt_path, "commit", "-m", "fix 8959")
            self._git(wt_path, "push", "fork", "fix/pr-8959")

            # Audit with idle_hours_threshold=0 -> pushed:fork detected!
            _, recs = wt_ctl.audit_repo_worktrees(
                local_repo, idle_hours_threshold=0, scan_chats=False, fetch_prs=False
            )
            self.assertEqual(len(recs), 1)
            self.assertEqual(recs[0].remote_state, "pushed:fork")
            self.assertEqual(recs[0].dirty, "clean")

            # Simulate parkable-open-pr removal: removes local folder, keeps branch on fork & locally!
            parked_rec = wt_ctl.WorktreeRecord(**{**recs[0].__dict__, "bucket": "parkable-open-pr", "pr_label": "#8959/open"})
            targets = wt_ctl.select_park_targets([parked_rec], include_open_prs=True)
            self.assertEqual(len(targets), 1)
            outcomes = wt_ctl.apply_park_targets(local_repo.resolve(), targets)
            self.assertTrue(outcomes[0][1])
            self.assertFalse(wt_path.exists())

            # Resume brings back the exact commit & file in 1 step!
            resumed = wt_ctl.resume_worktree(local_repo, "fix/pr-8959")
            resumed_path = Path(resumed["worktree"])
            self.assertTrue(resumed_path.is_dir())
            self.assertEqual((resumed_path / "app.py").read_text(encoding="utf-8"), "v2-fix\n")

    def test_new_hydrates_gitignored_env_worktreeinclude_and_apfs_node_modules(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "web-app"
            self._git(root, "init", "-b", "main", str(repo))
            (repo / ".gitignore").write_text(".env\n.env.local\nconfig/local.json\nnode_modules/\n", encoding="utf-8")
            (repo / ".worktreeinclude").write_text("# custom ignored files\nconfig/local.json\n../escape.txt\n", encoding="utf-8")
            (repo / "README.md").write_text("web\n", encoding="utf-8")
            self._git(repo, "add", ".gitignore", ".worktreeinclude", "README.md")
            self._git(repo, "commit", "-m", "init")

            # Seed gitignored local env, custom include, node_modules, and one NON-ignored untracked file
            (repo / ".env").write_text("PORT=3000\n", encoding="utf-8")
            (repo / ".env.local").write_text("DEBUG=1\n", encoding="utf-8")
            (repo / "config").mkdir()
            (repo / "config/local.json").write_text('{"mode":"dev"}\n', encoding="utf-8")
            (repo / "node_modules/demo-pkg").mkdir(parents=True)
            (repo / "node_modules/demo-pkg/index.js").write_text("module.exports = 42;\n", encoding="utf-8")
            (repo / "untracked_not_ignored.txt").write_text("must not copy\n", encoding="utf-8")

            info = wt_ctl.create_fresh_worktree_offline(repo, "feat/cow-hydrate")
            wt_path = Path(info["worktree"])
            self.assertEqual((wt_path / ".env").read_text(encoding="utf-8"), "PORT=3000\n")
            self.assertEqual((wt_path / ".env.local").read_text(encoding="utf-8"), "DEBUG=1\n")
            self.assertEqual((wt_path / "config/local.json").read_text(encoding="utf-8"), '{"mode":"dev"}\n')
            self.assertFalse((wt_path / "untracked_not_ignored.txt").exists())

            if sys.platform == "darwin":
                nm_file = wt_path / "node_modules/demo-pkg/index.js"
                self.assertEqual(nm_file.read_text(encoding="utf-8"), "module.exports = 42;\n")
                # Verify copy-on-write isolation: mutating worktree copy does NOT mutate main_wt
                nm_file.write_text("module.exports = 99;\n", encoding="utf-8")
                self.assertEqual((repo / "node_modules/demo-pkg/index.js").read_text(encoding="utf-8"), "module.exports = 42;\n")

            # Working tree must remain 100% clean after hydration
            self.assertEqual(self._git(wt_path, "status", "--porcelain"), "")


if __name__ == "__main__":
    unittest.main()
