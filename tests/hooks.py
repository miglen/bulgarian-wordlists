"""Integration tests in disposable repositories. Never run these recursively in a hook."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import test_wordlists as fixtures

ROOT = Path(__file__).resolve().parents[1]


class HookTests(unittest.TestCase):
    def command(self, *args, success=True):
        result = subprocess.run(args, cwd=self.repo, env=self.env, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True)
        self.assertEqual(result.returncode == 0, success, result.stdout)
        return result.stdout.strip()

    def git(self, *args, **kwargs):
        return self.command("git", *args, **kwargs)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
                        PYTHON=sys.executable)
        for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_PREFIX"):
            self.env.pop(key, None)
        self.repo = Path(tmp.name) / "repo with spaces"
        template = fixtures.BuilderTests("test_fresh_build_and_idempotence")
        template.setUp()
        self.addCleanup(template.doCleanups)
        shutil.copytree(template.root, self.repo)
        for name in ("scripts", ".githooks"):
            shutil.copytree(ROOT / name, self.repo / name, ignore=shutil.ignore_patterns("__pycache__"))
        (self.repo / "tests").mkdir()
        (self.repo / "tests/test_snapshot.py").write_text(
            "import unittest\nclass Test(unittest.TestCase):\n"
            "    def test_build(self):\n        self.assertTrue(True)\n", encoding="utf-8")
        self.git("init", "-b", "main")
        self.git("config", "user.name", "Wordlist Test")
        self.git("config", "user.email", "test@example.invalid")
        self.command(sys.executable, "scripts/git_hooks.py", "install")
        self.git("add", ".")
        self.git("commit", "-m", "Build everything from sources")
        self.source = self.repo / "wordlists/cyrillic/slang.txt"

    def test_commit_isolated_from_unstaged_changes(self):
        self.source.write_text("Шега\nшега\n", encoding="utf-8")
        self.git("add", "wordlists/cyrillic/slang.txt")
        self.source.write_text("шега\nдруга\n", encoding="utf-8")
        readme = self.repo / "README.md"
        with readme.open("a", encoding="utf-8") as file:
            file.write("Unstaged notes\n")
        # If the hook were to use the working tree this syntax error would abort it.
        (self.repo / "scripts/build.py").write_text("bad syntax!", encoding="utf-8")
        output = self.git("commit", "-m", "Stage only the selected entry")
        self.assertNotIn("Preserved unstaged edits in .", output)
        self.assertIn("Preserved unstaged edits in wordlists/cyrillic/slang.txt", output)
        self.assertEqual(self.git("show", "HEAD:wordlists/cyrillic/slang.txt"), "шега")
        self.assertEqual(self.git("show", "HEAD:wordlists/shlyokavitsa/slang.txt"), "6ega")
        self.assertIn("shega", self.git("show", "HEAD:wordlists/transliterated/all.txt"))
        self.assertNotIn("Unstaged notes", self.git("show", "HEAD:README.md"))
        self.assertIn("Unstaged notes", readme.read_text(encoding="utf-8"))
        self.assertEqual(self.source.read_text(encoding="utf-8"), "шега\nдруга\n")
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "")

    def test_validation_and_test_failures_leave_index_unchanged(self):
        for target, content in [(self.source, "ABC\n"),
                                (self.repo / "tests/test_snapshot.py", "raise ValueError('bad test')")]:
            target.write_text(content, encoding="utf-8")
            self.git("add", "--", str(target))
            before = self.git("write-tree")
            self.git("commit", "-m", "Invalid change", success=False)
            self.assertEqual(before, self.git("write-tree"))
            self.git("restore", "--source=HEAD", "--staged", "--worktree", "--", str(target))

    def test_push_checks_the_outgoing_tree(self):
        remote = self.repo.parent / "remote.git"
        self.git("init", "--bare", str(remote))
        self.git("remote", "add", "local", str(remote))
        self.source.write_text("invalid outside the commit", encoding="utf-8")
        self.git("push", "local", "main")
        self.source.write_text("шега\n", encoding="utf-8")
        self.git("commit", "--no-verify", "-am", "Bypass pre-commit")
        self.command(sys.executable, "scripts/build.py")
        failure = self.git("push", "local", "main", success=False)
        self.assertIn("Run make build", failure)
        self.git("commit", "-am", "Repair the snapshot")
        self.git("push", "local", "main")

    def test_installer_respects_existing_hooks(self):
        self.git("config", "core.hooksPath", "custom-hooks")
        self.command(sys.executable, "scripts/git_hooks.py", "install", success=False)
        self.assertEqual(self.git("config", "core.hooksPath"), "custom-hooks")


if __name__ == "__main__":
    unittest.main()
