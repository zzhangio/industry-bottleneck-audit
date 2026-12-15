#!/usr/bin/env python3
"""Idempotently install or upgrade the industry-bottleneck-audit skill with SHA-256 verification."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
from pathlib import Path

MANIFEST_NAME = ".install-manifest.json"


def _is_output(rel: Path) -> bool:
    return bool(rel.parts and rel.parts[0].lower() == "output")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _is_ignored(rel: Path) -> bool:
    return (
        _is_output(rel)
        or "__pycache__" in rel.parts
        or rel.suffix in {".pyc", ".pyo"}
        or rel.as_posix() == MANIFEST_NAME
    )


def _default_target() -> Path:
    return Path.home() / ".codex" / "skills" / "industry-bottleneck-audit"


def _load_previous_manifest(target: Path) -> set[str] | None:
    manifest_path = target / MANIFEST_NAME
    if not manifest_path.is_file():
        return None
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    files = data.get("files") if isinstance(data, dict) else None
    if not isinstance(files, list):
        return None
    normalized: set[str] = set()
    for item in files:
        if not isinstance(item, str) or not item.strip():
            continue
        rel = Path(item.replace("\\", "/"))
        if rel.is_absolute() or ".." in rel.parts:
            continue
        posix = rel.as_posix()
        # A previous installer may have recorded generated previews. Leave them in place.
        if posix != MANIFEST_NAME and not _is_output(rel):
            normalized.add(posix)
    return normalized


def _cleanup_empty_parents(path: Path, stop_at: Path) -> None:
    current = path.parent
    while current != stop_at and stop_at in current.parents:
        try:
            current.rmdir()
        except OSError:
            break
        current = current.parent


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
    previous_manifest = _load_previous_manifest(target_abs)

    source_files: dict[str, Path] = {}
    for file_path in sorted(source_path.rglob("*")):
        if not file_path.is_file():
            continue
        rel = file_path.relative_to(source_path)
        if _is_ignored(rel):
            continue
        source_files[rel.as_posix()] = file_path

    # Copy current files
    for rel_posix, src_file in source_files.items():
        dst_file = target_abs / rel_posix
        dst_file.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_file, dst_file)

    # Remove only files tracked by the previous install manifest that are no longer in the release.
    # If no previous manifest exists, preserve all pre-existing files (including user notes).
    if previous_manifest is not None:
        for stale_rel in sorted(previous_manifest - set(source_files)):
            stale_path = target_abs / stale_rel
            if stale_path.is_file() or stale_path.is_symlink():
                stale_path.unlink()
                _cleanup_empty_parents(stale_path, target_abs)

    # Verify SHA-256 hashes
    mismatches: list[str] = []
    for rel_posix, src_file in source_files.items():
        dst_file = target_abs / rel_posix
        if not dst_file.is_file():
            mismatches.append(f"missing: {rel_posix}")
            continue
        if _sha256(src_file) != _sha256(dst_file):
            mismatches.append(f"hash mismatch: {rel_posix}")

    if mismatches:
        raise RuntimeError("Skill installation verification failed:\n" + "\n".join(mismatches))

    manifest_payload = {
        "manifest_version": 1,
        "skill": "industry-bottleneck-audit",
        "files": sorted(source_files),
    }
    (target_abs / MANIFEST_NAME).write_text(
        json.dumps(manifest_payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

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
