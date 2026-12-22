"""Install repository hooks and check isolated copies of the index or pushed commits."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HOOKS = ".githooks"
OUTPUTS = ("README.md", ":(glob)wordlists/**/*.txt")


def git(*args, env=None):
    return subprocess.check_output(["git", *args], env=env).decode().strip("\n")


def install():
    try:
        configured = git("config", "--get", "core.hooksPath")
    except subprocess.CalledProcessError as exc:
        if exc.returncode != 1:
            raise
        configured = None
    if configured is not None and configured != HOOKS:
        raise ValueError(f"Existing core.hooksPath={configured!r}. Keep it and chain .githooks manually.")
    if configured is None:
        directory = Path(git("rev-parse", "--git-path", "hooks"))
        if directory.is_dir() and any(
            p.is_file() and not p.name.endswith(".sample") and os.access(p, os.X_OK)
            for p in directory.iterdir()
        ):
            raise ValueError(f"Existing hooks in {directory}. Chain .githooks manually.")
    for name in ("pre-commit", "pre-push"):
        if not os.access(Path(HOOKS) / name, os.X_OK):
            raise ValueError(f"{HOOKS}/{name} must be executable")
    git("config", "--local", "core.hooksPath", HOOKS)
    print("Enabled .githooks for this repository.")


def export(tree, directory):
    # Use a private index. In particular, do not modify Git's temporary commit index
    # until both the build and validation of the staged snapshot have succeeded.
    root = directory / "snapshot"
    root.mkdir()
    env = dict(os.environ, GIT_INDEX_FILE=str(directory / "index"), GIT_WORK_TREE=str(root))
    git("read-tree", tree, env=env)
    git("checkout-index", "--all", env=env)
    return root, env


def verify(root, *, build):
    if not (root / "scripts/build.py").is_file():
        raise ValueError("The snapshot has no builder. Include scripts/ and the wordlists in the commit.")
    env = os.environ.copy()
    for name in git("rev-parse", "--local-env-vars").splitlines():
        env.pop(name, None)
    if build:
        subprocess.run([sys.executable, "scripts/build.py"], cwd=root, env=env, check=True)
    subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                   cwd=root, env=env, check=True)
    subprocess.run([sys.executable, "scripts/build.py", "--check"], cwd=root, env=env, check=True)


def pre_commit():
    tree = git("write-tree")
    with tempfile.TemporaryDirectory(prefix="wordlists-commit-") as tmp:
        root, env = export(tree, Path(tmp))
        verify(root, build=True)
        git("add", "--", *OUTPUTS, env=env)
        paths = git("diff", "--cached", "--no-renames", "--name-only", "-z", tree, "--",
                    *OUTPUTS, env=env).split("\0")
        changed = [p for p in paths if p]
        if not changed:
            return

        # Preserve partial staging. Only refresh working copies that still match
        # the original index. Never add anything from the live worktree.
        if tree != git("write-tree"):
            raise ValueError("The staged files changed during the build. Retry the commit.")
        dirty = set(git("diff", "--name-only", "-z", "--", *changed).split("\0")) - {""}
        tracked = set(git("ls-files", "-z", "--", *changed).split("\0")) - {""}
        keep = dirty | {p for p in changed if p not in tracked and os.path.lexists(p)}
        entries = git("ls-files", "--stage", "-z", "--", *changed, env=env)
        subprocess.run(["git", "update-index", "-z", "--index-info"],
                       input=entries.encode(), check=True)
        clean = [p for p in changed if p not in keep]
        if clean:
            git("checkout-index", "--force", "--index", "--", *clean)
        for path in sorted(keep):
            print(f"Preserved unstaged edits in {path}. Review the working copy after committing.")


def pre_push(lines):
    checked = set()
    for line in lines:
        _, commit, ref, _ = line.split()
        if not ref.startswith("refs/heads/") or not commit.strip("0") or commit in checked:
            continue
        print(f"Checking {ref} at {commit[:12]}", flush=True)
        with tempfile.TemporaryDirectory(prefix="wordlists-push-") as tmp:
            root, _ = export(commit, Path(tmp))
            verify(root, build=False)
        checked.add(commit)


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["install"]:
            install()
        elif sys.argv[1:] == ["pre-commit"]:
            pre_commit()
        elif sys.argv[1:] == ["pre-push"]:
            pre_push(sys.stdin)
        else:
            sys.exit("Usage: git_hooks.py install | pre-commit | pre-push")
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(f"Wordlist hook failed: {exc}")
