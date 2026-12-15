# Changelog

## Unreleased

- Added a public pre-push hook and CI checks for GitHub noreply commit emails.
- Moved the documented preview output outside the checkout, excluded generated previews from both installers, and added Windows installer CI coverage.
- Fixed validator missing-dependency path (`skill/` instead of `skills/`), self-test legacy-score warning, and defensive guards in `migrate_bundle_v012.py`.
- Fixed `render_audit_visual.py` hypothesis version indexing (`hypothesis_id@version`), explicit primary-vs-feedback edge separation (`edge_role` + order-invariant cyclic layout), edge language-toggle state, missing `tabpanel` roles, and added rendering for `1.0-draft.3` `topology_transitions`, `scale_balances`, and `adoption_paths`; resynchronized `examples/minimal-audit-visual.html` and added JS behavioral tests.
- Added cross-platform `scripts/prepublish_check.py` (ignoring only untracked local caches while rejecting tracked `.pyc`/`__pycache__`, with negative tests), `skill/industry-bottleneck-audit/scripts/install_skill.py` (with `.install-manifest.json`-scoped stale cleanup that preserves user-added files), unit tests for helper scripts, and GitHub Actions CI.
- Deduplicated `structure.classification` in `audit-bundle.schema.json`, removed unreferenced `demo/ai-short-drama-topology-v2-preview.png`, linked `demo/ai-short-drama-readme-card.html`, and removed leftover internal tool wording from the skill README.
- Simplified the current public package to reusable methods, examples, and acceptance criteria; removed development briefs and iteration logs from the current tree. This does not retract earlier published versions.
- Made visual acceptance model-independent and shortened conversation-source handling to evidence and permission boundaries.
- Added a JEV-like bounded-decision visual pair: a 1100 x 580 README card and a self-contained interactive three-state explanation.
- Kept capability evidence separate from conditional diffusion, category absorption, and single-vendor rent; exposed the strongest bypass, acceptance gate, exception paths, private feedback loop, and frozen public source ledger.

## 0.1.0-beta.3 - sanitized public snapshot

- Replaced the full-page README screenshot with a Markdown summary card and a separate interactive audit.
- Added an exact public-file allowlist and release-safety checks.
- Refined evaluation guidance and replaced superseded demo artifacts for the reviewed public snapshot.

## 0.1.0-beta.1 - review draft

- Packaged the full `industry-bottleneck-audit` skill with validators and examples.
- Added one industry-first example: AI short drama bottleneck migration.
- Added one technology-first example: bounded semantic decision models anchored by JEV.
- Added public installation, review, feedback, privacy, and publishing instructions.
- Kept non-public research material outside the public package.

