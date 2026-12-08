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
    def test_install_upgrade_idempotent_and_cleans_stale_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "industry-bottleneck-audit"
            with redirect_stdout(io.StringIO()):
                install_skill.install_skill(SKILL_DIR, target)
            self.assertTrue((target / "SKILL.md").is_file())
            self.assertFalse((target / "industry-bottleneck-audit").exists())

            stale = target / "references" / "obsolete-file.md"
            stale.write_text("stale", encoding="utf-8")
            with redirect_stdout(io.StringIO()):
                install_skill.install_skill(SKILL_DIR, target)
            self.assertFalse(stale.exists())
            self.assertTrue((target / "SKILL.md").is_file())


if __name__ == "__main__":
    unittest.main()
