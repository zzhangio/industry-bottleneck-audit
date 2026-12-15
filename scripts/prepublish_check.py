#!/usr/bin/env python3
"""Cross-platform public release gate: allowlist, safety scans, link checks, and tests."""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

TEXT_EXTENSIONS = {
    ".md", ".txt", ".json", ".yaml", ".yml", ".csv",
    ".py", ".ps1", ".sh", ".html", ".js", ".mjs",
}
FORBIDDEN_NAME_RE = re.compile(
    r"(blind-map|answer-key|private|sealed|holdout|contaminated)", re.IGNORECASE
)
SECRET_RE = re.compile(
    "("
    + "sk-" + r"[A-Za-z0-9]{20,}|"
    + "ghp_" + r"[A-Za-z0-9]{20,}|"
    + "github_pat_" + r"[A-Za-z0-9_]{20,}|"
    + "AKIA" + r"[0-9A-Z]{16}|"
    + "-----BEGIN (RSA |EC |OPENSSH )?" + "PRIVATE KEY-----|"
    + "AIza" + r"[0-9A-Za-z_-]{30,}"
    + ")"
)
LOCAL_PATH_RE = re.compile(
    r"((?<![A-Z0-9_])[A-Z]:[\\/]|"
    + "/" + "Users" + r"/[^/]+/|"
    + "/" + "home" + r"/[^/]+/)",
    re.IGNORECASE,
)
MD_LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
SKIP_SCAN_REL_PATHS = {
    "scripts/prepublish-check.ps1",
    "scripts/prepublish_check.py",
}


def _iter_repo_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        rel_parts = path.relative_to(root).parts
        if ".git" in rel_parts:
            continue
        files.append(path)
    return sorted(files)


def _tracked_git_files(root: Path) -> set[str] | None:
    if not (root / ".git").exists():
        return None
    result = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-z"],
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        return None
    return {
        entry.decode("utf-8", errors="replace").replace("\\", "/")
        for entry in result.stdout.split(b"\0")
        if entry
    }


def _run(cmd: list[str], cwd: Path, env: dict[str, str]) -> None:
    result = subprocess.run(cmd, cwd=cwd, env=env, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"Command failed ({result.returncode}): {' '.join(cmd)}")


def check_repository(root: Path, private_denylist: Path | None = None) -> list[str]:
    errors: list[str] = []
    all_files = _iter_repo_files(root)
    tracked_files = _tracked_git_files(root)

    # Ignore only untracked local Python bytecode caches; reject tracked or non-git caches.
    files: list[Path] = []
    for path in all_files:
        rel = path.relative_to(root).as_posix()
        rel_parts = path.relative_to(root).parts
        is_bytecode = "__pycache__" in rel_parts or path.suffix in {".pyc", ".pyo"}
        if is_bytecode:
            if tracked_files is not None and rel not in tracked_files:
                continue
            errors.append(f"forbidden file: {rel}")
        elif (
            path.name == ".env"
            or path.name.startswith(".env.")
            or path.suffix in {".pem", ".key"}
            or ".playwright-mcp" in rel_parts
        ):
            errors.append(f"forbidden file: {rel}")
        if FORBIDDEN_NAME_RE.search(path.name):
            errors.append(f"private or evaluation artifact name: {rel}")
        files.append(path)

    allowlist_path = root / "scripts" / "public-files.allowlist"
    if not allowlist_path.is_file():
        errors.append("missing exact public file allowlist: scripts/public-files.allowlist")
    else:
        allowed = sorted(
            {
                line.strip().replace("\\", "/")
                for line in allowlist_path.read_text(encoding="utf-8").splitlines()
                if line.strip() and not line.strip().startswith("#")
            }
        )
        actual = sorted({p.relative_to(root).as_posix() for p in files})
        allowed_set = set(allowed)
        actual_set = set(actual)
        for rel in actual:
            if rel not in allowed_set:
                errors.append(f"file is not in public allowlist: {rel}")
        for rel in allowed:
            if rel not in actual_set:
                errors.append(f"allowlisted file is missing: {rel}")

    private_terms: list[str] = []
    if private_denylist is not None:
        if not private_denylist.is_file():
            errors.append("configured private denylist does not exist")
        else:
            private_terms = [
                line.strip()
                for line in private_denylist.read_text(encoding="utf-8").splitlines()
                if line.strip() and not line.strip().startswith("#")
            ]

    for path in files:
        rel = path.relative_to(root).as_posix()
        if path.suffix.lower() not in TEXT_EXTENSIONS or rel in SKIP_SCAN_REL_PATHS:
            continue
        content = path.read_text(encoding="utf-8", errors="replace")
        if SECRET_RE.search(content):
            errors.append(f"credential-like content: {rel}")
        if LOCAL_PATH_RE.search(content):
            errors.append(f"absolute local path: {rel}")
        lowered = content.lower()
        for term in private_terms:
            if term.lower() in lowered:
                errors.append(f"private denylist match: {rel}")
                break

    if (root / ".git").exists():
        hist = subprocess.run(
            ["git", "-C", str(root), "log", "--all", "--name-only", "--pretty=format:"],
            capture_output=True,
            text=True,
            check=False,
        )
        if hist.returncode == 0:
            for line in hist.stdout.splitlines():
                item = line.strip()
                if item and FORBIDDEN_NAME_RE.search(item):
                    errors.append(f"private or evaluation artifact name in Git history: {item}")
        for term in private_terms:
            hit = subprocess.run(
                ["git", "-C", str(root), "log", "--all", "--format=%H", "-S", term, "--"],
                capture_output=True,
                text=True,
                check=False,
            )
            if hit.returncode == 0 and hit.stdout.strip():
                errors.append("private denylist content exists in Git history")
                break

    for path in files:
        if path.suffix.lower() != ".md":
            continue
        rel = path.relative_to(root).as_posix()
        content = path.read_text(encoding="utf-8")
        for match in MD_LINK_RE.finditer(content):
            target = match.group(1).strip().strip("<>")
            if re.match(r"^(https?://|mailto:|#|\$)", target, re.IGNORECASE):
                continue
            path_part = target.split("#", 1)[0]
            if not path_part.strip():
                continue
            resolved = (path.parent / path_part).resolve()
            if not resolved.exists():
                errors.append(f"broken relative link in {rel}: {target}")

    return sorted(set(errors))


def run_tests(root: Path) -> None:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    py = [sys.executable, "-B", "-X", "utf8"]
    skill = root / "skill" / "industry-bottleneck-audit"
    validator = skill / "scripts" / "validate_audit_bundle.py"
    examples = [
        skill / "examples" / "minimal-audit-bundle.json",
        skill / "examples" / "minimal-non-cone-bundle.json",
        skill / "examples" / "minimal-unresolved-bundle.json",
    ]

    _run([*py, str(validator), "--self-test"], cwd=root, env=env)
    _run([*py, str(validator), *(str(p) for p in examples)], cwd=root, env=env)
    _run([*py, "-m", "unittest", str(root / "scripts" / "test_prepublish_check.py")], cwd=root, env=env)
    _run([*py, "-m", "unittest", str(root / "scripts" / "test_check_noreply.py")], cwd=root, env=env)
    for test_file in (
        "test_validate_audit_bundle.py",
        "test_render_audit_visual.py",
        "test_scripts.py",
    ):
        _run([*py, "-m", "unittest", str(skill / "scripts" / test_file)], cwd=root, env=env)


def main() -> int:
    default_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=default_root, help="Repository root")
    parser.add_argument(
        "--private-denylist",
        type=Path,
        default=Path(os.environ["INDUSTRY_BOTTLENECK_PRIVATE_DENYLIST"])
        if os.environ.get("INDUSTRY_BOTTLENECK_PRIVATE_DENYLIST")
        else None,
        help="Optional private denylist file",
    )
    args = parser.parse_args()
    root = args.root.resolve()

    errors = check_repository(root, args.private_denylist)
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        print(f"Prepublish content scan failed with {len(errors)} finding(s).", file=sys.stderr)
        return 1

    try:
        run_tests(root)
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(f"PASS: public package scan and tests completed for {root}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
