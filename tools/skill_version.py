#!/usr/bin/env python3
"""Compare or update one existing AI Work Summary installation from local Git."""

from __future__ import annotations

import argparse
import hashlib
import os
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SKILL = "ai-work-summary-skill"
FILES = (
    "SKILL.md",
    "agents/openai.yaml",
    "references/protocol.md",
    "references/report-writing.md",
    "scripts/work_summary_io.py",
)
TRACKED = [f"{SKILL}/{name}" for name in FILES]
Snapshot = dict[str, bytes]


def git(*args: str) -> bytes:
    result = subprocess.run(
        ["git", "--no-optional-locks", "-C", str(REPO), *args],
        env={**os.environ, "GIT_NO_LAZY_FETCH": "1"},
        capture_output=True,
        check=False,
    )
    if result.returncode:
        raise ValueError(result.stderr.decode(errors="replace").strip() or f"git {args[0]} failed")
    return result.stdout


def resolve_commit(ref: str) -> str:
    return git("rev-parse", "--verify", "--end-of-options", ref + "^{commit}").decode().strip()


def tree(commit: str) -> dict[str, str]:
    """Only allow regular Git blobs at the five fixed paths."""
    blobs = {}
    for line in git("ls-tree", "-r", commit, "--", *TRACKED).decode().splitlines():
        meta, path = line.split("\t", 1)
        mode, kind, oid = meta.split()
        if mode in {"100644", "100755"} and kind == "blob":
            blobs[path.removeprefix(SKILL + "/")] = oid
    return blobs


def committed(commit: str) -> Snapshot:
    blobs = tree(commit)
    if blobs.keys() != set(FILES):
        raise ValueError(f"{commit} lacks a complete set of regular runtime files")
    return {name: git("cat-file", "blob", blobs[name]) for name in FILES}


def identify(installed: Snapshot, head: str) -> str | None:
    """Require one complete version, never a mix of individually known files."""
    history = git("rev-list", head, "--", *TRACKED).decode().splitlines()
    cache = {}
    for rev in dict.fromkeys([head, *history]):
        blobs = tree(rev)
        if blobs.keys() != set(FILES):
            continue
        for name in FILES:
            oid = blobs[name]
            if oid not in cache:
                cache[oid] = git("cat-file", "blob", oid)
            if installed[name] != cache[oid]:
                break
        else:
            return rev
    return None


def checked_stat(path: Path) -> os.stat_result:
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or (
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        raise ValueError(f"Link or reparse point: {path}")
    return info


def read_files(root: Path) -> Snapshot:
    if ".." in root.parts:
        raise ValueError(f"Use a path without '..': {root}")
    directories = {p for name in FILES for p in (root / name).parents}
    for directory in sorted(directories, key=lambda p: len(p.parts)):
        if not stat.S_ISDIR(checked_stat(directory).st_mode):
            raise ValueError(f"Expected a directory: {directory}")
    data = {}
    for name in FILES:
        path = root / name
        info = checked_stat(path)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError(f"Expected an independent regular file: {path}")
        data[name] = path.read_bytes()
    return data


def replace_file(path: Path, original: bytes, data: bytes) -> None:
    """Replace on the same filesystem, retaining the installed file's mode."""
    mode = stat.S_IMODE(path.stat().st_mode)
    staged = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".skill-", delete=False) as temp:
            staged = Path(temp.name)
            temp.write(data)
        staged.chmod(mode)
        if checked_stat(path).st_nlink != 1 or path.read_bytes() != original:
            raise ValueError(f"Changed before replacement: {path}")
        os.replace(staged, path)
    finally:
        if staged is not None:
            staged.unlink(missing_ok=True)


def apply_changes(root: Path, before: Snapshot, desired: Snapshot) -> None:
    expected = before.copy()
    changed = []
    try:
        for name in FILES:
            if before[name] == desired[name]:
                continue
            if read_files(root) != expected:
                raise ValueError("Installation changed during update")
            replace_file(root / name, before[name], desired[name])
            changed.append(name)
            expected[name] = desired[name]
        if read_files(root) != desired:
            raise ValueError("Post-write verification failed")
    except (OSError, ValueError, KeyboardInterrupt) as exc:
        # Restore only this run's writes, without overwriting an intervening edit.
        failed = []
        for name in reversed(changed):
            try:
                read_files(root)
                replace_file(root / name, desired[name], before[name])
                if read_files(root)[name] != before[name]:
                    raise ValueError("Restore failed")
            except (OSError, ValueError):
                failed.append(name)
        if failed:
            raise ValueError(f"{exc}. Manual recovery required: {', '.join(failed)}") from exc
        raise


def run(args: argparse.Namespace) -> int:
    root = args.target.expanduser().absolute()
    source = REPO / SKILL
    work = read_files(source)
    installed = read_files(root)
    if root.resolve().is_relative_to(source.resolve()):
        raise ValueError("The development directory cannot be the installation")
    head = resolve_commit("HEAD")
    ref = resolve_commit(args.ref) if args.ref else head
    desired = committed(ref)
    current = head if head == ref and installed == desired else identify(installed, head)
    print(f"Installation: {root}\nMatching commit: {current or 'unknown'}\nGit reference: {ref}")
    print(f"{'SHA-256 (prefix)':30} {'worktree':12} {'Git ref':12} installed")
    for name in FILES:
        hashes = [hashlib.sha256(s[name]).hexdigest()[:12] for s in (work, desired, installed)]
        print(f"{name:30} {' '.join(hashes)}")

    if args.action == "check":
        return int(work != desired or installed != desired)
    if current is None:
        raise ValueError("Unknown or mixed installation. Inspect local changes before updating")
    if args.action == "sync" and work != desired:
        raise ValueError("Commit runtime changes before syncing HEAD")
    changes = [name for name in FILES if installed[name] != desired[name]]
    if not changes:
        print("Unchanged")
        return 0
    if args.action == "rollback" and git("merge-base", current, ref).decode().strip() != ref:
        raise ValueError("Rollback requires an ancestor of the installed version")
    print("Changes: " + ", ".join(changes))
    if not args.apply:
        print("Preview only. Use --apply to write")
        return 0
    apply_changes(root, installed, desired)
    print(f"Updated {len(changes)} file(s). Verified all {len(FILES)}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="action", required=True)
    for action, message in (
        ("check", "compare the worktree, a commit and an installation"),
        ("sync", "preview updating an installation to the committed HEAD"),
        ("rollback", "preview restoring a previous commit without checking it out"),
    ):
        cmd = commands.add_parser(action, help=message, allow_abbrev=False)
        cmd.add_argument(
            "--target",
            type=Path,
            default=Path.home() / ".agents" / "skills" / SKILL,
            help="existing installation directory (default: ~/.agents/skills/ai-work-summary-skill)",
        )
        if action == "check":
            cmd.add_argument("--ref", help="Git revision for comparison (default: HEAD)")
        else:
            cmd.add_argument("--apply", action="store_true", help="write the displayed changes")
            if action == "rollback":
                cmd.add_argument("ref", help="previous local Git commit")
            else:
                cmd.set_defaults(ref=None)
    try:
        return run(parser.parse_args())
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
