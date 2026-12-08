#!/usr/bin/env python3
"""Regression tests for scripts/prepublish_check.py."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))

import prepublish_check  # noqa: E402


def _init_minimal_repo(root: Path, with_git: bool = True) -> None:
    (root / "scripts").mkdir(parents=True, exist_ok=True)
    (root / "README.md").write_text("# Demo\n", encoding="utf-8")
    (root / "scripts" / "public-files.allowlist").write_text(
        "README.md\nscripts/public-files.allowlist\n",
        encoding="utf-8",
    )
    if with_git:
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        subprocess.run(["git", "config", "user.name", "test"], cwd=root, check=True)
        subprocess.run(["git", "config", "user.email", "test@users.noreply.github.com"], cwd=root, check=True)
        subprocess.run(["git", "add", "README.md", "scripts/public-files.allowlist"], cwd=root, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=root, check=True)


class PrepublishCheckTests(unittest.TestCase):
    def test_ignores_untracked_local_pycache_in_git_repo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _init_minimal_repo(root, with_git=True)
            cache = root / "scripts" / "__pycache__" / "mod.cpython-312.pyc"
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_bytes(b"\x00\x01")

            errors = prepublish_check.check_repository(root)
            self.assertEqual(errors, [])

    def test_rejects_tracked_pyc_and_pycache_in_git_repo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _init_minimal_repo(root, with_git=True)

            tracked_pyc = root / "scripts" / "leaked.pyc"
            tracked_pyc.write_bytes(b"\x00\x01")
            tracked_cache = root / "scripts" / "__pycache__" / "leaked.cpython-312.pyc"
            tracked_cache.parent.mkdir(parents=True, exist_ok=True)
            tracked_cache.write_bytes(b"\x00\x01")
            subprocess.run(
                ["git", "add", "-f", "scripts/leaked.pyc", "scripts/__pycache__/leaked.cpython-312.pyc"],
                cwd=root,
                check=True,
            )

            errors = prepublish_check.check_repository(root)
            self.assertTrue(any("forbidden file: scripts/leaked.pyc" in err for err in errors), errors)
            self.assertTrue(
                any("forbidden file: scripts/__pycache__/leaked.cpython-312.pyc" in err for err in errors),
                errors,
            )

    def test_rejects_pyc_in_non_git_directory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _init_minimal_repo(root, with_git=False)
            leaked = root / "leaked.pyc"
            leaked.write_bytes(b"\x00\x01")

            errors = prepublish_check.check_repository(root)
            self.assertTrue(any("forbidden file: leaked.pyc" in err for err in errors), errors)


if __name__ == "__main__":
    unittest.main()
