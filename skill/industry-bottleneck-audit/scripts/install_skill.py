#!/usr/bin/env python3
"""Idempotently install or upgrade the industry-bottleneck-audit skill with SHA-256 verification."""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
from pathlib import Path


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _is_ignored(rel: Path) -> bool:
    return "__pycache__" in rel.parts or rel.suffix in {".pyc", ".pyo"}


def _default_target() -> Path:
    return Path.home() / ".codex" / "skills" / "industry-bottleneck-audit"


def install_skill(source: Path, target: Path) -> Path:
    source_path = source.resolve()
    if not source_path.is_dir() or not (source_path / "SKILL.md").is_file():
        raise ValueError(f"Source does not look like a skill directory: {source_path}")

    target_abs = Path(os.path.abspath(target))
    if source_path == target_abs:
        raise ValueError("Source and target must be different directories.")

    if target_abs.is_symlink() and target_abs.resolve() == source_path:
        print(f"Skill target is already linked to the verified source at {source_path}")
        return target_abs

    target_abs.mkdir(parents=True, exist_ok=True)

    source_files: dict[Path, Path] = {}
    for file_path in sorted(source_path.rglob("*")):
        if not file_path.is_file():
            continue
        rel = file_path.relative_to(source_path)
        if _is_ignored(rel):
            continue
        source_files[rel] = file_path

    # Copy current files
    for rel, src_file in source_files.items():
        dst_file = target_abs / rel
        dst_file.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_file, dst_file)

    # Remove stale files left over from earlier versions
    for existing in sorted(target_abs.rglob("*"), reverse=True):
        rel = existing.relative_to(target_abs)
        if existing.is_file() or existing.is_symlink():
            if rel not in source_files:
                existing.unlink()
        elif existing.is_dir():
            try:
                existing.rmdir()
            except OSError:
                pass

    # Verify SHA-256 hashes
    mismatches: list[str] = []
    for rel, src_file in source_files.items():
        dst_file = target_abs / rel
        if not dst_file.is_file():
            mismatches.append(f"missing: {rel.as_posix()}")
            continue
        if _sha256(src_file) != _sha256(dst_file):
            mismatches.append(f"hash mismatch: {rel.as_posix()}")

    if mismatches:
        raise RuntimeError("Skill installation verification failed:\n" + "\n".join(mismatches))

    print(f"Installed and verified industry-bottleneck-audit at {target_abs}")
    return target_abs


def main() -> int:
    default_source = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=default_source, help="Skill source directory")
    parser.add_argument(
        "--target",
        type=Path,
        default=_default_target(),
        help="Destination skill directory (default: ~/.codex/skills/industry-bottleneck-audit)",
    )
    args = parser.parse_args()
    install_skill(args.source, args.target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
