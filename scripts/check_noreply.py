#!/usr/bin/env python3
"""Verify raw author and committer emails before a public push."""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys

OID = re.compile(r"(?:[a-f0-9]{40}|[a-f0-9]{64})\Z")
NOREPLY = re.compile(r"[^@\s]+@users\.noreply\.github\.com\Z", re.IGNORECASE)


def git(*args: str, stdin: str | None = None) -> str:
    result = subprocess.run(
        ["git", *args],
        input=stdin,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        env={**os.environ, "GIT_NO_REPLACE_OBJECTS": "1"},
    )
    if result.returncode:
        # Git errors can include a remote URL with credentials.
        raise ValueError(f"git {args[0]} failed")
    return result.stdout


def object_id(value: str) -> str:
    if not OID.fullmatch(value):
        raise ValueError("invalid Git object ID")
    return value


def remote_commits(remote_url: str) -> set[str]:
    # Take exclusions from live remote refs. Ignore objects not available locally.
    advertised = git("ls-remote", "--refs", "--", remote_url)
    candidates = {object_id(line.split()[0]) for line in advertised.splitlines()}
    if not candidates:
        return set()
    queries = "".join(f"{oid}^{{commit}}\n" for oid in sorted(candidates))
    available = git("cat-file", "--batch-check=%(objectname) %(objecttype)", stdin=queries)
    return {oid for oid, kind in (line.rsplit(" ", 1) for line in available.splitlines()) if kind == "commit"}


def check_commits(tips: set[str], excluded: set[str]) -> int:
    if not tips:
        return 0
    if git("rev-parse", "--is-shallow-repository").strip() != "false":
        raise ValueError("complete Git history is required; fetch an unshallow checkout first")
    revisions = "\n".join(sorted(tips) + ["^" + oid for oid in sorted(excluded)]) + "\n"
    records = git("log", "--format=%H%x00%ae%x00%ce", "--stdin", stdin=revisions)
    failures = 0
    for line in records.splitlines():
        sha, author, committer = line.split("\0")
        for field, email in (("author", author), ("committer", committer)):
            if not NOREPLY.fullmatch(email):
                print(f"{sha[:12]}: {field} email must use @users.noreply.github.com", file=sys.stderr)
                failures += 1
    return 1 if failures else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pre-push", metavar="REMOTE_URL", help="read Git pre-push ref updates from stdin")
    mode.add_argument("--range", nargs=2, metavar=("BEFORE", "AFTER"), help="check a known commit range in CI")
    args = parser.parse_args()
    try:
        if args.range:
            before, after = map(object_id, args.range)
            excluded = {before} if before.strip("0") else set()
            return check_commits({after}, excluded)

        tips = set()
        for row in sys.stdin:
            _, local, _, _ = row.split()
            if object_id(local).strip("0"):
                kind = git("cat-file", "-t", local).strip()
                if kind in {"commit", "tag"}:
                    # Peel annotated tags, including tags pointing to another tag.
                    try:
                        tips.add(git("rev-parse", "--verify", f"{local}^{{commit}}").strip())
                    except ValueError:
                        if kind != "tag":
                            raise
        return check_commits(tips, remote_commits(args.pre_push)) if tips else 0
    except ValueError as exc:
        print(f"noreply check could not complete: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
