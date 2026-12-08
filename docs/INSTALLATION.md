# Installation and use

## Codex installation

Cross-platform (Python 3, recommended — excludes Python caches, preserves user-added files while removing obsolete files recorded in the previous install manifest, and verifies SHA-256 hashes):

```bash
python3 skill/industry-bottleneck-audit/scripts/install_skill.py
```

Windows PowerShell:

```powershell
.\skill\industry-bottleneck-audit\scripts\install_skill.ps1
```

Both scripts copy the skill to `~/.codex/skills/industry-bottleneck-audit` (or `%USERPROFILE%\.codex\skills\industry-bottleneck-audit` on Windows), exclude Python caches, verify SHA-256 hashes, and record an `.install-manifest.json` so upgrades only clean up previously installed release files without deleting user-added notes (if no prior manifest exists, nothing is deleted). Use `--target <dir>` with `install_skill.py` to install into another agent's skill directory.

Start a new task after installation so the skill is discovered.

## Use without installation

An agent that can read local files may be told:

```text
Use the skill at skill/industry-bottleneck-audit/SKILL.md to analyze this case.
Read only the references needed by the selected depth.
```

Other agent products may not implement Codex skill discovery, but the Markdown instructions, references, schema, and validators remain portable.

## Optional dependencies

Quick Scan needs no Python package. Full Audit bundle validation requires:

```bash
python -m pip install -r skill/industry-bottleneck-audit/requirements.txt
```

No web-search credential is included. Use an available search provider or a user-supplied source packet and record what was actually used.

