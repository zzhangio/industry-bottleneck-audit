import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


CHECKER = Path(__file__).with_name("check_noreply.py")
NOREPLY = "42+reviewer@users.noreply.github.com"
OTHER = "reviewer@example.invalid"
ZERO = "0" * 40


class NoreplyCheckTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.local = self.root / "local"
        self.remote = self.root / "remote"
        self.env = {
            **os.environ,
            "GIT_AUTHOR_NAME": "Test Author",
            "GIT_COMMITTER_NAME": "Test Committer",
            "GIT_AUTHOR_EMAIL": NOREPLY,
            "GIT_COMMITTER_EMAIL": NOREPLY,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
        }
        self.git("init", "--object-format=sha1", "-b", "main", str(self.local), cwd=self.root)
        self.old = self.commit(author=OTHER, committer=OTHER)
        self.git("clone", "--local", "--bare", "local", "remote", cwd=self.root)

    def git(self, *args, cwd=None, **env):
        result = subprocess.run(
            ["git", "-c", "commit.gpgsign=false", *args],
            cwd=cwd or self.local,
            capture_output=True,
            text=True,
            env={**self.env, **env},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def commit(self, author=NOREPLY, committer=NOREPLY):
        self.git("commit", "--allow-empty", "-m", "Fixture", GIT_AUTHOR_EMAIL=author, GIT_COMMITTER_EMAIL=committer)
        return self.git("rev-parse", "HEAD")

    def check(self, *args, stdin=""):
        return subprocess.run(
            [sys.executable, "-B", str(CHECKER), *args],
            input=stdin,
            cwd=self.local,
            env=self.env,
            capture_output=True,
            text=True,
        )

    def pre_push(self, local, remote=ZERO, ref="refs/heads/trial"):
        return self.check("--pre-push", "../remote", stdin=f"HEAD {local} {ref} {remote}\n")

    def test_existing_remote_history_does_not_block_a_new_branch(self):
        self.assertEqual(self.pre_push(self.commit()).returncode, 0)

    def test_checks_every_new_commit_and_both_fields_without_printing_addresses(self):
        self.commit(author=OTHER)
        self.commit(committer=OTHER)
        result = self.pre_push(self.commit(), self.old, "refs/heads/main")
        self.assertEqual(result.returncode, 1)
        self.assertIn("author email", result.stderr)
        self.assertIn("committer email", result.stderr)
        self.assertNotIn(OTHER, result.stderr)

    def test_ci_range_excludes_base_history(self):
        after = self.commit()
        self.assertEqual(self.check("--range", self.old, after).returncode, 0)
        self.assertNotEqual(self.check("--range", ZERO, after).returncode, 0)

    def test_deletion_has_no_commit_to_check(self):
        self.assertEqual(self.pre_push(ZERO, self.old).returncode, 0)

    def test_cannot_check_when_remote_is_unavailable(self):
        result = self.check("--pre-push", str(self.root / "missing"), stdin=f"HEAD {self.commit()} refs/heads/main {self.old}\n")
        self.assertEqual(result.returncode, 1)
        self.assertNotIn(str(self.root), result.stderr)

    def test_checks_annotated_tag_commits(self):
        bad = self.commit(author=OTHER)
        self.git("tag", "-a", "-m", "Release candidate", "trial", bad)
        tag = self.git("rev-parse", "refs/tags/trial")
        self.assertEqual(self.pre_push(tag, ref="refs/tags/trial").returncode, 1)

    def test_git_push_runs_the_tracked_hook(self):
        repository = CHECKER.parent.parent
        hook = self.local / ".githooks" / "pre-push"
        hook.parent.mkdir()
        shutil.copyfile(repository / ".githooks" / "pre-push", hook)
        hook.chmod(0o755)
        script = self.local / "scripts" / CHECKER.name
        script.parent.mkdir()
        shutil.copyfile(CHECKER, script)
        command = ["git", "-c", "core.hooksPath=.githooks", "push", "--dry-run", str(self.remote), "main"]

        self.commit()
        passed = subprocess.run(command, cwd=self.local, env=self.env, capture_output=True, text=True)
        self.assertEqual(passed.returncode, 0, passed.stderr)

        self.commit(committer=OTHER)
        blocked = subprocess.run(command, cwd=self.local, env=self.env, capture_output=True, text=True)
        self.assertEqual(blocked.returncode, 1, blocked.stderr)
        self.assertIn("committer email", blocked.stderr)


if __name__ == "__main__":
    unittest.main()
