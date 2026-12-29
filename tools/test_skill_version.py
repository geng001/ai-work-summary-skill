"""Offline CLI and failure-path tests for the repository maintenance tool."""

import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import skill_version as sv


def snapshot(root):
    return {
        file.relative_to(root): (file.read_bytes(), file.stat().st_mtime_ns)
        for file in root.rglob("*")
        if file.is_file()
    }


class VersionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.base = Path(temp.name).resolve()
        cls.repo = cls.base / "test repo"
        cls.source = cls.repo / sv.SKILL
        cls.tool = cls.repo / "tools" / "skill_version.py"
        cls.tool.parent.mkdir(parents=True)
        shutil.copyfile(sv.__file__, cls.tool)
        cls.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        cls.env.update(
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_CONFIG_NOSYSTEM="1",
            USERPROFILE=str(cls.base),
            HOME=str(cls.base),
        )

        def git(*args):
            result = subprocess.check_output(
                ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid", *args],
                cwd=cls.repo,
                env=cls.env,
            )
            return result.decode().strip()

        git("init", "-q")
        cls.first = {name: name.encode() for name in sv.FILES}
        cls.second = cls.first.copy()
        cls.second["references/protocol.md"] = b"new protocol\n"
        cls.second["references/report-writing.md"] = b"new writing\n"
        for version, data in (("old", cls.first), ("new", cls.second)):
            for name, value in data.items():
                file = cls.source / name
                file.parent.mkdir(exist_ok=True, parents=True)
                file.write_bytes(value)
            git("add", "--", sv.SKILL)
            git("commit", "-qm", version)
        cls.old = git("rev-parse", "HEAD^")
        cls.new = git("rev-parse", "HEAD")

    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=self.base)
        self.addCleanup(temp.cleanup)
        self.target = Path(temp.name) / "test installation"
        for name, data in self.first.items():
            file = self.target / name
            file.parent.mkdir(exist_ok=True, parents=True)
            file.write_bytes(data)
            os.utime(file, (1000000000, 1000000000))
        (self.target / "keep.txt").write_bytes(b"local notes")

    def cli(self, *args, code=0, target=None):
        result = subprocess.run(
            [sys.executable, "-B", str(self.tool), *args, "--target", str(target or self.target)],
            cwd=self.base,
            env=self.env,
            capture_output=True,
            check=False,
            text=True,
        )
        self.assertEqual(result.returncode, code, (result.stdout, result.stderr))
        return result.stdout + result.stderr

    def test_check_and_preview_never_write(self):
        before = snapshot(self.target)
        self.assertIn(self.old, self.cli("check", code=1))
        self.assertIn(self.old, self.cli("check", "--ref", self.old, code=1))
        self.assertIn("Preview only", self.cli("sync"))
        self.cli("check", "--apply", code=2)
        self.cli("sync", "--app", code=2)
        self.assertEqual(before, snapshot(self.target))

    def test_update_repeat_and_rollback_only_changed_files(self):
        before = snapshot(self.target)
        source = snapshot(self.source)
        self.assertIn("Updated 2", self.cli("sync", "--apply"))
        self.assertEqual(sv.read_files(self.target), self.second)
        after = snapshot(self.target)
        self.assertEqual(
            {k.as_posix() for k in before if before[k] != after[k]},
            {"references/protocol.md", "references/report-writing.md"},
        )
        self.assertIn(self.new, self.cli("check"))
        self.assertIn("Unchanged", self.cli("sync", "--apply"))
        self.assertIn("Preview only", self.cli("rollback", self.old))
        self.assertEqual(after, snapshot(self.target))
        self.assertIn("Updated 2", self.cli("rollback", self.old, "--apply"))
        self.assertEqual(sv.read_files(self.target), self.first)
        self.assertEqual(source, snapshot(self.source))
        self.assertEqual(before.keys(), snapshot(self.target).keys())

    def test_reject_unknown_and_mixed_installations(self):
        name = "references/protocol.md"
        for data in (b"local edit", self.second[name]):
            (self.target / name).write_bytes(data)
            before = snapshot(self.target)
            self.assertIn("Unknown or mixed", self.cli("sync", "--apply", code=2))
            self.cli("rollback", self.old, "--apply", code=2)
            self.assertEqual(before, snapshot(self.target))

    def test_block_bad_revision_forward_rollback_and_source_target(self):
        before = snapshot(self.target)
        self.cli("rollback", "missing-ref", "--apply", code=2)
        self.cli("rollback", self.new, "--apply", code=2)
        self.cli("rollback", self.old, "--apply", target=self.source, code=2)
        self.assertEqual(before, snapshot(self.target))
        self.assertEqual(self.second, sv.read_files(self.source))

    def test_sync_refuses_uncommitted_runtime_change(self):
        file = self.source / "SKILL.md"
        self.addCleanup(file.write_bytes, file.read_bytes())
        file.write_bytes(b"draft")
        before = snapshot(self.target)
        self.assertIn("Commit runtime changes", self.cli("sync", "--apply", code=2))
        self.assertEqual(before, snapshot(self.target))

    def test_no_implicit_install_for_a_missing_file(self):
        file = self.target / "SKILL.md"
        file.unlink()
        before = snapshot(self.target)
        self.cli("sync", "--apply", code=2)
        self.assertEqual(before, snapshot(self.target))

    def test_reject_shared_files_and_links_even_without_link_creation_privileges(self):
        original = Path.lstat
        for name, override, error in (
            ("SKILL.md", {"st_nlink": 2}, "independent regular file"),
            ("references", {"st_file_attributes": stat.FILE_ATTRIBUTE_REPARSE_POINT}, "reparse"),
            ("scripts", {"st_mode": stat.S_IFLNK}, "Link"),
        ):
            with self.subTest(name=name):
                path = self.target / name
                info = original(path)
                attrs = {"st_mode": info.st_mode, "st_nlink": info.st_nlink, **override}

                def lstat(file, guarded=path, values=attrs):
                    return SimpleNamespace(**values) if file == guarded else original(file)

                with patch.object(Path, "lstat", lstat), self.assertRaisesRegex(ValueError, error):
                    sv.read_files(self.target)

    def test_write_failure_restores_prior_file_and_cleans_staging(self):
        original = os.replace
        before = snapshot(self.target)

        def fail_second(src, dst):
            if dst.name == "report-writing.md":
                raise OSError("simulated failure")
            original(src, dst)

        with (
            patch.object(sv.os, "replace", side_effect=fail_second),
            self.assertRaisesRegex(OSError, "simulated failure"),
        ):
            sv.apply_changes(self.target, self.first, self.second)
        self.assertEqual(before.keys(), snapshot(self.target).keys())
        self.assertEqual(self.first, sv.read_files(self.target))

    def test_post_write_verification_preserves_an_intervening_edit(self):
        original = os.replace
        edited = self.target / "references/protocol.md"

        def concurrent_edit(src, dst):
            original(src, dst)
            if dst.name == "report-writing.md":
                edited.write_bytes(b"edited elsewhere")

        with (
            patch.object(sv.os, "replace", side_effect=concurrent_edit),
            self.assertRaisesRegex(ValueError, "Manual recovery required: references/protocol.md"),
        ):
            sv.apply_changes(self.target, self.first, self.second)
        self.assertEqual(edited.read_bytes(), b"edited elsewhere")
        other = "references/report-writing.md"
        self.assertEqual((self.target / other).read_bytes(), self.first[other])

    def test_drift_after_preview_is_preserved(self):
        (self.target / "SKILL.md").write_bytes(b"changed before apply")
        before = snapshot(self.target)
        with self.assertRaisesRegex(ValueError, "changed during update"):
            sv.apply_changes(self.target, self.first, self.second)
        self.assertEqual(before, snapshot(self.target))


if __name__ == "__main__":
    unittest.main()
