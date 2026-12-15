import copy
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("render_audit_visual", HERE / "render_audit_visual.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)

NODE_BIN = shutil.which("node")

DOM_HARNESS_JS = r"""
const fs = require("fs");
const vm = require("vm");

const payload = JSON.parse(fs.readFileSync(0, "utf8"));
const script = payload.script;
const actions = payload.actions || [];

function makeEl(tag, id = "") {
  const el = {
    tagName: tag.toUpperCase(),
    id,
    className: "",
    textContent: "",
    innerHTML: "",
    dataset: {},
    style: {},
    attrs: {},
    children: [],
    offsetHeight: 116,
    scrollWidth: 960,
    scrollHeight: 540,
    onclick: null,
    onkeydown: null,
    classList: {
      add(...cs) {
        const set = new Set(el.className.split(/\s+/).filter(Boolean));
        cs.forEach(c => set.add(c));
        el.className = [...set].join(" ");
      },
      remove(...cs) {
        const set = new Set(el.className.split(/\s+/).filter(Boolean));
        cs.forEach(c => set.delete(c));
        el.className = [...set].join(" ");
      },
      toggle(c, force) {
        const set = new Set(el.className.split(/\s+/).filter(Boolean));
        const has = set.has(c);
        const next = force === undefined ? !has : Boolean(force);
        if (next) set.add(c); else set.delete(c);
        el.className = [...set].join(" ");
      },
    },
    setAttribute(k, v) { el.attrs[k] = String(v); },
    getAttribute(k) { return el.attrs[k] ?? null; },
    appendChild(child) { el.children.push(child); return child; },
    scrollIntoView() {},
    getBoundingClientRect() {
      const left = parseFloat(el.style.left || "0") || 0;
      const top = parseFloat(el.style.top || "0") || 0;
      const width = el.className.includes("node") ? 200 : 960;
      const height = el.className.includes("node") ? 116 : 540;
      return { left, top, right: left + width, bottom: top + height, width, height };
    },
    querySelectorAll(sel) {
      if (sel === ".edge-group") {
        const matches = [...String(el.innerHTML).matchAll(/data-edge="([^"]+)"/g)];
        return matches.map(m => ({ dataset: { edge: m[1] }, onclick: null, onkeydown: null }));
      }
      return [];
    },
  };
  return el;
}

const byId = {};
for (const id of [
  "title", "largestUnknown", "meta", "summary", "memorySentence", "auditExit",
  "graph", "edges", "detail", "relationList", "claimRows", "timelineItems",
  "scaleBalancesSection", "companyRows", "adoptionPathsSection", "sourceList",
  "overview", "claims", "timeline", "companies", "sources",
]) {
  byId[id] = makeEl(id === "edges" ? "svg" : "div", id);
}

const langButtons = ["plain", "technical"].map(lang => {
  const b = makeEl("button");
  b.dataset.language = lang;
  if (lang === "plain") b.className = "active";
  return b;
});

const tabButtons = ["overview", "claims", "timeline", "companies", "sources"].map((view, idx) => {
  const b = makeEl("button");
  b.className = idx === 0 ? "tab active" : "tab";
  b.dataset.view = view;
  return b;
});

const document = {
  getElementById(id) { return byId[id] || null; },
  createElement(tag) { return makeEl(tag); },
  querySelector(sel) {
    const nodeMatch = sel.match(/^\.node\[data-id="(.+)"\]$/);
    if (nodeMatch) {
      return byId.graph.children.find(c => c.dataset.id === nodeMatch[1]) || null;
    }
    if (sel === '.node[aria-current="true"]') {
      return byId.graph.children.find(c => c.attrs["aria-current"] === "true") || null;
    }
    return null;
  },
  querySelectorAll(sel) {
    if (sel === ".tab") return tabButtons;
    if (sel === ".view") return ["overview", "claims", "timeline", "companies", "sources"].map(id => byId[id]);
    if (sel === "[data-language]") return langButtons;
    if (sel === ".node") return byId.graph.children;
    if (sel === ".relation") {
      const matches = [...String(byId.relationList.innerHTML).matchAll(/data-edge="([^"]+)"/g)];
      return matches.map(m => ({ dataset: { edge: m[1] }, onclick: null }));
    }
    return [];
  },
};

const ctx = {
  document,
  window: { addEventListener() {} },
  CSS: { escape: s => String(s) },
  matchMedia: () => ({ matches: false }),
  requestAnimationFrame: fn => fn(),
  setTimeout: fn => fn(),
  console,
};

vm.createContext(ctx);
vm.runInContext(script, ctx);

for (const act of actions) {
  if (act.type === "selectEdge") {
    ctx.showEdge(act.id, true);
  } else if (act.type === "setLanguage") {
    const btn = langButtons.find(b => b.dataset.language === act.language);
    if (btn && btn.onclick) btn.onclick();
  }
}

const edgeFlows = {};
for (const m of String(byId.edges.innerHTML).matchAll(/data-edge="([^"]+)"\s+data-flow="([^"]+)"/g)) {
  edgeFlows[m[1]] = m[2];
}
const nodePositions = Object.fromEntries(
  byId.graph.children.map(n => [n.dataset.id, parseFloat(n.style.left || "0")])
);

const layoutSnapshot = vm.runInContext(
  "({rank: layoutState.rank, feedbackEdgeIds: [...layoutState.feedbackEdgeIds].sort()})",
  ctx
);

const result = {
  auditExit: byId.auditExit.innerHTML,
  detail: byId.detail.innerHTML,
  timelineItems: byId.timelineItems.innerHTML,
  scaleBalancesSection: byId.scaleBalancesSection.innerHTML,
  adoptionPathsSection: byId.adoptionPathsSection.innerHTML,
  relationList: byId.relationList.innerHTML,
  edgesSvg: byId.edges.innerHTML,
  rank: layoutSnapshot.rank,
  feedbackEdgeIds: layoutSnapshot.feedbackEdgeIds,
  edgeFlows,
  nodePositions,
};
process.stdout.write(JSON.stringify(result));
"""


def _run_rendered_html(html_text: str, actions: list[dict] | None = None) -> dict:
    match = re.search(r"<script>([\s\S]*?)</script>", html_text)
    if not match:
        raise AssertionError("Rendered HTML is missing <script> block")
    proc = subprocess.run(
        [NODE_BIN, "-e", DOM_HARNESS_JS],
        input=json.dumps({"script": match.group(1), "actions": actions or []}),
        text=True,
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(f"Node execution failed:\n{proc.stderr}")
    return json.loads(proc.stdout)


def _make_node(node_id: str, label: str) -> dict:
    return {
        "node_id": node_id,
        "label": label,
        "function": f"Function of {label}",
        "owner": "Owner",
        "qualification": "Qualification",
        "effective_width_basis": "Basis",
        "substitutes": [],
        "constraint_role": {
            "gate_level": "medium",
            "gate_mechanism": "Gate mechanism",
            "release_condition": "Release",
            "leverage_level": "medium",
            "leverage_mechanism": "Leverage mechanism",
            "activation_dependency": "Dependency",
            "observable": "Observable",
        },
        "scores": {
            "B_struct": 2, "B_now": 2, "P_joint": 2, "P_own": 2,
            "P_cycle": 2, "P_now": 2, "E": 3,
        },
        "evidence_ids": ["S1"],
        "unknowns": [],
    }


def _make_edge(edge_id: str, src: str, dst: str, status: str = "observed", edge_role: str | None = None) -> dict:
    edge = {
        "edge_id": edge_id,
        "from": src,
        "to": dst,
        "transmitted_object": f"{src} to {dst}",
        "mechanism": "Mechanism",
        "status": status,
        "lag": "1 cycle",
        "counterforces": [],
        "evidence_ids": ["S1"],
        "falsifier": "Falsifier",
    }
    if edge_role is not None:
        edge["edge_role"] = edge_role
    return edge


class RenderAuditVisualTests(unittest.TestCase):
    def setUp(self):
        self.example = HERE.parent / "examples" / "minimal-audit-bundle.json"
        self.base = json.loads(self.example.read_text(encoding="utf-8"))

    def test_standalone_html_contains_core_views_and_bundle(self):
        rendered = MODULE.render_bundle(self.base)
        self.assertIn("Synthetic qualified-service example", rendered)
        self.assertIn('id="graph"', rendered)
        self.assertIn('id="claims"', rendered)
        self.assertIn('id="timeline" role="tabpanel"', rendered)
        self.assertIn('id="companies" role="tabpanel"', rendered)
        self.assertIn('id="sources" role="tabpanel"', rendered)
        self.assertIn('id="relationList"', rendered)
        self.assertIn('id="scaleBalancesSection"', rendered)
        self.assertIn('id="adoptionPathsSection"', rendered)
        self.assertIn("hypothesesByVersion", rendered)
        self.assertIn("computeRanks", rendered)
        self.assertIn("showEdge", rendered)
        self.assertIn("status:p.status", rendered)
        self.assertIn("evidenceBlock(c.evidence_ids)", rendered)
        self.assertIn("exitClaim.claim_id", rendered)
        self.assertIn("b.offsetHeight+32", rendered)
        self.assertIn("full.length>34", rendered)
        self.assertIn("scroll-margin-top:72px", rendered)
        self.assertIn('"audit_id":"example-qualified-service"', rendered)
        self.assertNotIn("__AUDIT_DATA__", rendered)

    def test_checked_in_example_html_matches_renderer(self):
        expected = MODULE.render_bundle(self.base)
        actual = (HERE.parent / "examples" / "minimal-audit-visual.html").read_text(encoding="utf-8")
        self.assertEqual(actual, expected)

    def test_script_writes_utf8_html(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "preview.html"
            example = HERE.parent / "examples" / "minimal-audit-bundle.json"
            result = subprocess.run(
                [sys.executable, "-B", str(HERE / "render_audit_visual.py"), str(example), str(output)],
                capture_output=True,
                encoding="utf-8",
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(output.read_text(encoding="utf-8"), MODULE.render_bundle(self.base))

    @unittest.skipUnless(NODE_BIN, "node is required for JS behavior tests")
    def test_behavior_versioned_hypothesis_lookup_ignores_array_order(self):
        for newest_first in (False, True):
            with self.subTest(newest_first=newest_first):
                bundle = copy.deepcopy(self.base)
                h1_v1 = copy.deepcopy(bundle["hypotheses"][0])
                h1_v1["successor_constraint"] = "V1 successor constraint"
                h1_v2 = copy.deepcopy(h1_v1)
                h1_v2["version"] = 2
                h1_v2["successor_constraint"] = "V2 successor constraint"
                bundle["hypotheses"] = [h1_v2, h1_v1] if newest_first else [h1_v1, h1_v2]
                bundle["claims"][0]["hypothesis_id"] = "H1"
                bundle["claims"][0]["hypothesis_version"] = 1

                res = _run_rendered_html(MODULE.render_bundle(bundle))
                self.assertIn("V1 successor constraint", res["auditExit"])
                self.assertNotIn("V2 successor constraint", res["auditExit"])

    @unittest.skipUnless(NODE_BIN, "node is required for JS behavior tests")
    def test_behavior_explicit_feedback_edge_is_invariant_to_node_and_edge_order(self):
        # Primary flow intentionally goes Z -> A, while feedback returns A -> Z.
        node_z = _make_node("Z_UPSTREAM", "Upstream producer")
        node_a = _make_node("A_DOWNSTREAM", "Downstream platform")
        e_primary = _make_edge("E_FWD", "Z_UPSTREAM", "A_DOWNSTREAM", status="observed", edge_role="primary")
        e_feedback = _make_edge("E_FB", "A_DOWNSTREAM", "Z_UPSTREAM", status="observed", edge_role="feedback")

        results = []
        for nodes_order in ([node_z, node_a], [node_a, node_z]):
            for edges_order in ([e_primary, e_feedback], [e_feedback, e_primary]):
                bundle = copy.deepcopy(self.base)
                bundle["nodes"] = copy.deepcopy(nodes_order)
                bundle["edges"] = copy.deepcopy(edges_order)
                bundle["structure"]["minimum_cut"] = ["A_DOWNSTREAM"]
                bundle["structure"]["alternatives"] = []
                results.append(_run_rendered_html(MODULE.render_bundle(bundle)))

        for res in results:
            self.assertEqual(res["rank"], {"Z_UPSTREAM": 0, "A_DOWNSTREAM": 1})
            self.assertLess(res["nodePositions"]["Z_UPSTREAM"], res["nodePositions"]["A_DOWNSTREAM"])
            self.assertEqual(res["feedbackEdgeIds"], ["E_FB"])
            self.assertEqual(res["edgeFlows"], {"E_FWD": "primary", "E_FB": "feedback"})
            self.assertIn('data-edge="E_FB" data-flow="feedback"', res["relationList"])

    @unittest.skipUnless(NODE_BIN, "node is required for JS behavior tests")
    def test_behavior_unlabeled_bidirectional_loop_is_invariant_to_permutations(self):
        # Without edge_role, observed beats conditional; permuting nodes & edges must not flip layout.
        n_a = _make_node("N_ALPHA", "Alpha")
        n_b = _make_node("N_BETA", "Beta")
        e_obs = _make_edge("E2", "N_BETA", "N_ALPHA", status="observed")
        e_cond = _make_edge("E1", "N_ALPHA", "N_BETA", status="conditional")

        snapshots = []
        for nodes_order in ([n_a, n_b], [n_b, n_a]):
            for edges_order in ([e_obs, e_cond], [e_cond, e_obs]):
                bundle = copy.deepcopy(self.base)
                bundle["nodes"] = copy.deepcopy(nodes_order)
                bundle["edges"] = copy.deepcopy(edges_order)
                bundle["structure"]["minimum_cut"] = ["N_ALPHA"]
                bundle["structure"]["alternatives"] = []
                snapshots.append(_run_rendered_html(MODULE.render_bundle(bundle)))

        baseline = snapshots[0]
        self.assertEqual(baseline["rank"], {"N_BETA": 0, "N_ALPHA": 1})
        self.assertEqual(baseline["feedbackEdgeIds"], ["E1"])
        self.assertEqual(baseline["edgeFlows"], {"E2": "primary", "E1": "feedback"})
        for other in snapshots[1:]:
            self.assertEqual(other["rank"], baseline["rank"])
            self.assertEqual(other["feedbackEdgeIds"], baseline["feedbackEdgeIds"])
            self.assertEqual(other["edgeFlows"], baseline["edgeFlows"])
            self.assertEqual(other["nodePositions"], baseline["nodePositions"])

    @unittest.skipUnless(NODE_BIN, "node is required for JS behavior tests")
    def test_behavior_upstream_entry_into_cycle_preserves_main_flow_order(self):
        # N1 -> Z_HUB <-> A_OUT, with scrambled node order AND reverse edge IDs (E2 is back-edge, E3 is forward).
        n1 = _make_node("N1", "Demand")
        z_hub = _make_node("Z_HUB", "Platform hub")
        a_out = _make_node("A_OUT", "Audience result")
        edges = [
            _make_edge("E2", "A_OUT", "Z_HUB", status="observed"),
            _make_edge("E3", "Z_HUB", "A_OUT", status="observed"),
            _make_edge("E1", "N1", "Z_HUB", status="observed"),
        ]
        bundle = copy.deepcopy(self.base)
        bundle["nodes"] = [a_out, z_hub, n1]
        bundle["edges"] = edges
        bundle["structure"]["minimum_cut"] = ["Z_HUB"]
        bundle["structure"]["alternatives"] = []

        res = _run_rendered_html(MODULE.render_bundle(bundle))
        self.assertEqual(res["rank"], {"N1": 0, "Z_HUB": 1, "A_OUT": 2})
        self.assertEqual(res["edgeFlows"]["E1"], "primary")
        self.assertEqual(res["edgeFlows"]["E3"], "primary")
        self.assertEqual(res["edgeFlows"]["E2"], "feedback")

    @unittest.skipUnless(NODE_BIN, "node is required for JS behavior tests")
    def test_behavior_language_toggle_preserves_selected_edge(self):
        res = _run_rendered_html(
            MODULE.render_bundle(self.base),
            actions=[
                {"type": "selectEdge", "id": "E2"},
                {"type": "setLanguage", "language": "technical"},
                {"type": "setLanguage", "language": "plain"},
            ],
        )
        self.assertIn("Substitution pressure", res["detail"])
        self.assertIn("E2", res["detail"])

    @unittest.skipUnless(NODE_BIN, "node is required for JS behavior tests")
    def test_behavior_draft3_sections_render_content(self):
        bundle = copy.deepcopy(self.base)
        bundle["topology_transitions"] = [{
            "transition_id": "TT-DEMO",
            "as_of": "2026-10-29",
            "before_snapshot_id": "SNAP1",
            "after_snapshot_id": None,
            "event_id": None,
            "claim_ids": ["C1"],
            "from_classification": "divergent_network",
            "to_classification": "emergent_cluster_cone",
            "transition_stage": "convergence_candidate",
            "status": "conditional",
            "event_anchor": "Shared interface anchor",
            "mechanisms": ["interface_convergence"],
            "affected_node_ids": ["N1"],
            "shared_interface_or_state": "Typed API contract",
            "viability_change": "Lower integration cost",
            "observables": ["Reuse across vendors"],
            "counterforces": [],
            "falsifier": "No reuse observed",
            "evidence_ids": ["S1"],
            "review_trigger": "2027-04-30",
        }]
        unknown = {"status": "unknown", "value": "Unmeasured", "basis": "No data", "evidence_ids": []}
        bundle["scale_balances"] = [{
            "scale_balance_id": "SB-DEMO",
            "node_id": "N2",
            "before_snapshot_id": "SNAP1",
            "after_snapshot_id": None,
            "boundary_and_unit": "Qualified orders per month",
            "qualified_volume": copy.deepcopy(unknown),
            "unit_labor": copy.deepcopy(unknown),
            "total_labor_or_headcount": copy.deepcopy(unknown),
            "role_and_wage_mix": copy.deepcopy(unknown),
            "organization_or_site_count": copy.deepcopy(unknown),
            "unit_cost": copy.deepcopy(unknown),
            "total_spend_or_revenue": copy.deepcopy(unknown),
            "queue_or_service_level": copy.deepcopy(unknown),
            "released_capacity_destination": copy.deepcopy(unknown),
            "rebound_or_induced_demand": copy.deepcopy(unknown),
            "classification": ["unresolved"],
            "comparability_notes": "Baseline only",
            "unknowns": ["Post-change volume"],
        }]
        bundle["adoption_paths"] = [{
            "adoption_path_id": "AP-DEMO",
            "capability_scope": "task",
            "adoption_position": "beneath",
            "initiating_actor": "Ops team",
            "old_function_holder": "Manual reviewer",
            "required_context": "Case state",
            "delegated_right_ids": [],
            "retained_right_ids": ["R1"],
            "jurisdiction_shift": "partial",
            "integration_burden": "Calibration required",
            "evidence_ids": ["S1"],
            "observable": "First-pass automation rises",
            "falsifier": "Manual queue unchanged",
        }]

        res = _run_rendered_html(MODULE.render_bundle(bundle))
        self.assertIn("TT-DEMO", res["timelineItems"])
        self.assertIn("Typed API contract", res["timelineItems"])
        self.assertIn("SB-DEMO", res["scaleBalancesSection"])
        self.assertIn("Qualified orders per month", res["scaleBalancesSection"])
        self.assertIn("AP-DEMO", res["adoptionPathsSection"])
        self.assertIn("Ops team", res["adoptionPathsSection"])


if __name__ == "__main__":
    unittest.main()
