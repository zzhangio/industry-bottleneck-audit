#!/usr/bin/env python3
"""Unit tests for migrate_bundle_v012.py, validate_loop_profiles.py, and install_skill.py."""

from __future__ import annotations

import copy
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPTS_DIR.parent
sys.path.insert(0, str(SCRIPTS_DIR))

import install_skill  # noqa: E402
import migrate_bundle_v012  # noqa: E402
import validate_audit_bundle  # noqa: E402
import validate_loop_profiles  # noqa: E402


class MigrateBundleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.base = json.loads(
            (SKILL_DIR / "examples" / "minimal-audit-bundle.json").read_text(encoding="utf-8")
        )

    def test_migrates_legacy_draft1_bundle_to_valid_draft3(self) -> None:
        legacy = copy.deepcopy(self.base)
        legacy["schema_version"] = "1.0-draft.1"
        legacy["mode"] = "dynamic"
        legacy.pop("adoption_paths")
        legacy.pop("topology_transitions")
        legacy["sources"][0]["source_type"] = "research_lab"
        legacy["nodes"][0].pop("constraint_role")
        legacy["nodes"][0]["scores"]["B_struct"] = None
        legacy["companies"][0]["scores"]["P_own"] = None

        migrated = migrate_bundle_v012.migrate(legacy)
        self.assertEqual(migrated["schema_version"], "1.0-draft.3")
        self.assertEqual(migrated["sources"][0]["source_type"], "company")
        self.assertIn("constraint_role", migrated["nodes"][0])
        self.assertEqual(migrated["nodes"][0]["scores"]["B_struct"]["status"], "unknown")
        self.assertEqual(migrated["companies"][0]["scores"]["P_own"]["status"], "unknown")
        self.assertEqual(len(migrated["scale_balances"]), 1)

        errors, warnings = validate_audit_bundle.validate_bundle(migrated)
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])

    def test_handles_missing_scores_and_empty_nodes_without_crashing(self) -> None:
        partial = {
            "schema_version": "1.0-draft",
            "mode": "dynamic",
            "structure": {"classification": "non_cone_network / mixed"},
            "nodes": [{"node_id": "N1"}],
            "companies": [{"company_id": "C1"}],
            "snapshots": [],
            "sources": [],
        }
        migrated = migrate_bundle_v012.migrate(partial)
        self.assertEqual(migrated["structure"]["classification"], "non_cone_network")
        self.assertEqual(len(migrated["nodes"][0]["scores"]), len(migrate_bundle_v012.SCORE_KEYS))
        self.assertEqual(len(migrated["companies"][0]["scores"]), 4)
        self.assertNotIn("scale_balances", migrated)


class LoopProfileValidatorTests(unittest.TestCase):
    def test_parse_and_loop_index(self) -> None:
        self.assertIsNone(validate_loop_profiles.parse_profile(""))
        self.assertIsNone(validate_loop_profiles.parse_profile("N/A"))
        scores = validate_loop_profiles.parse_profile("5/5/5/5/5/5/5/5")
        self.assertEqual(scores, [5] * 8)
        self.assertEqual(validate_loop_profiles.loop_index(scores), 100)
        self.assertEqual(validate_loop_profiles.loop_index([1] * 8), 20)
        with self.assertRaises(ValueError):
            validate_loop_profiles.parse_profile("5/5/5")
        with self.assertRaises(ValueError):
            validate_loop_profiles.parse_profile("6/5/5/5/5/5/5/5")

    def test_cli_accepts_valid_and_rejects_mismatched_csv(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            valid_csv = Path(tmp) / "valid.csv"
            valid_csv.write_text(
                "case_id,local_profile,local_lci,parent_profile,parent_lci\n"
                "C1,5/5/5/5/5/5/5/5,100,1/1/1/1/1/1/1/1,20\n"
                "C2,NA,,3/3/3/3/3/3/3/3,60\n",
                encoding="utf-8",
            )
            bad_csv = Path(tmp) / "bad.csv"
            bad_csv.write_text(
                "case_id,local_profile,local_lci,parent_profile,parent_lci\n"
                "C1,5/5/5/5/5/5/5/5,99,NA,\n",
                encoding="utf-8",
            )
            old_argv = sys.argv
            try:
                sys.argv = ["validate_loop_profiles.py", str(valid_csv)]
                buf = io.StringIO()
                with redirect_stdout(buf):
                    self.assertEqual(validate_loop_profiles.main(), 0)
                self.assertIn("PASS", buf.getvalue())

                sys.argv = ["validate_loop_profiles.py", str(bad_csv)]
                buf = io.StringIO()
                with redirect_stdout(buf):
                    self.assertEqual(validate_loop_profiles.main(), 1)
                self.assertIn("FAIL", buf.getvalue())
            finally:
                sys.argv = old_argv


class InstallSkillTests(unittest.TestCase):
    def test_output_is_neither_installed_nor_removed_by_an_upgrade(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, target = root / "source", root / "target"
            for directory, content in ((source, "new preview"), (target, "saved preview")):
                report = directory / "output" / "audit-preview.html"
                report.parent.mkdir(parents=True)
                report.write_text(content, encoding="utf-8")
            (source / "SKILL.md").write_text("skill fixture", encoding="utf-8")
            (source / "output" / "local-only.html").write_text("local report", encoding="utf-8")
            manifest_path = target / install_skill.MANIFEST_NAME
            manifest_path.write_text(json.dumps({"files": ["output/audit-preview.html"]}), encoding="utf-8")

            with redirect_stdout(io.StringIO()):
                install_skill.install_skill(source, target)

            self.assertEqual((target / "output" / "audit-preview.html").read_text(encoding="utf-8"), "saved preview")
            self.assertFalse((target / "output" / "local-only.html").exists())
            self.assertEqual(json.loads(manifest_path.read_text(encoding="utf-8"))["files"], ["SKILL.md"])

    def test_install_preserves_user_files_and_cleans_only_manifested_stale_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "industry-bottleneck-audit"
            # Pre-existing user file before any manifest exists must be preserved.
            preexisting = target / "references" / "my-local-notes.md"
            preexisting.parent.mkdir(parents=True, exist_ok=True)
            preexisting.write_text("keep me", encoding="utf-8")

            with redirect_stdout(io.StringIO()):
                install_skill.install_skill(SKILL_DIR, target)
            self.assertTrue((target / "SKILL.md").is_file())
            self.assertFalse((target / "industry-bottleneck-audit").exists())
            self.assertTrue(preexisting.is_file())

            # Add another user file after install (not in manifest) and simulate a removed release file in manifest.
            added_note = target / "my-scratchpad.md"
            added_note.write_text("also keep me", encoding="utf-8")

            stale = target / "references" / "legacy" / "obsolete-release-file.md"
            stale.parent.mkdir(parents=True, exist_ok=True)
            stale.write_text("old release file", encoding="utf-8")
            manifest_path = target / install_skill.MANIFEST_NAME
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["files"].append("references/legacy/obsolete-release-file.md")
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

            with redirect_stdout(io.StringIO()):
                install_skill.install_skill(SKILL_DIR, target)

            self.assertTrue(preexisting.is_file())
            self.assertTrue(added_note.is_file())
            self.assertFalse(stale.exists())
            self.assertFalse(stale.parent.exists())
            self.assertTrue((target / "SKILL.md").is_file())

    def test_corrupt_manifest_disables_cleanup_and_preserves_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "industry-bottleneck-audit"
            with redirect_stdout(io.StringIO()):
                install_skill.install_skill(SKILL_DIR, target)
            extra = target / "references" / "custom.md"
            extra.write_text("custom", encoding="utf-8")
            (target / install_skill.MANIFEST_NAME).write_text("{not-json", encoding="utf-8")

            with redirect_stdout(io.StringIO()):
                install_skill.install_skill(SKILL_DIR, target)
            self.assertTrue(extra.is_file())


if __name__ == "__main__":
    unittest.main()
