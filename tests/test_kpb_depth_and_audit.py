"""Unit tests for KPB-Depth, package exports, AST sensor isolation, and audit scripts."""

from __future__ import annotations

import ast
import gzip
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
SCRIPTS = ROOT / "scripts"
for p in (SRC, SCRIPTS):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import pointnav  # noqa: E402
from pointnav import (  # noqa: E402
    KPBConfig,
    KPBDepthConfig,
    KPBDepthController,
    KinestheticPledgeBugController,
    ReactiveDepthController,
    extract_narrow_3bin_depth,
)
from pointnav.controllers import FORWARD, LEFT, RIGHT, STOP  # noqa: E402
from audit_trace_isolation import audit_traces  # noqa: E402

HAS_NUMPY = importlib.util.find_spec("numpy") is not None


class PackageAndIsolationTests(unittest.TestCase):
    def test_public_package_exports(self) -> None:
        for name in pointnav.__all__:
            self.assertTrue(hasattr(pointnav, name), f"Missing export {name}")

    def test_kpb_core_ast_stdlib_only_and_sensor_isolated(self) -> None:
        src = (ROOT / "src" / "pointnav" / "kinesthetic_bug.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        allowed = {"__future__", "controllers", "dataclasses", "math", "numbers", "typing"}
        imports = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.add(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.add(node.module.split(".")[0])
        self.assertTrue(imports <= allowed, f"Unexpected imports in kinesthetic_bug.py: {imports - allowed}")
        identifiers = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Name):
                identifiers.add(node.id.lower())
            elif isinstance(node, ast.Attribute):
                identifiers.add(node.attr.lower())
        for forbidden in ("habitat", "navmesh", "shortest_path", "get_agent_state", "depth", "rgb"):
            hits = [ident for ident in identifiers if forbidden in ident]
            self.assertEqual(hits, [], f"Forbidden identifier matching '{forbidden}' found in kinesthetic_bug.py: {hits}")


class DepthFrontierTests(unittest.TestCase):
    def test_reactive_depth_stops_aligns_and_steers_toward_wider_side(self) -> None:
        ctrl = ReactiveDepthController(clear_m=0.45)
        self.assertEqual(ctrl.act_with_depth((0.15, 0.0), (1.0, 0.10, 1.0)), STOP)
        ctrl.reset()
        self.assertEqual(ctrl.act_with_depth((2.0, 0.0), (1.2, 0.30, 0.4)), LEFT)
        self.assertEqual(ctrl.act_with_depth((2.0, 0.0), (0.3, 0.30, 1.4)), RIGHT)
        self.assertEqual(ctrl.act_with_depth((2.0, 0.0), (1.0, 1.0, 1.0)), FORWARD)

    def test_depth_validation_rejects_invalid_inputs(self) -> None:
        ctrl = ReactiveDepthController()
        with self.assertRaises(ValueError):
            ctrl.act_with_depth((1.0, 0.0), (1.0, 1.0))
        with self.assertRaises(ValueError):
            ctrl.act_with_depth((1.0, 0.0), (-0.1, 1.0, 1.0))

    def test_kpb_depth_proactive_trigger_and_reset_determinism(self) -> None:
        ctrl = KPBDepthController(KPBConfig(), KPBDepthConfig(nav_clear_m=0.40, max_visual_skips=4))
        # Open path moves forward normally
        self.assertEqual(ctrl.act_with_depth((3.0, 0.0), (2.0, 2.0, 2.0)), FORWARD)
        # Blocked center with wider left clearance triggers proactive probe without colliding
        action_1 = ctrl.act_with_depth((2.75, 0.0), (2.5, 0.25, 0.4))
        self.assertIn(action_1, (LEFT, RIGHT))
        self.assertEqual(ctrl.state, "cone_probe")
        # Reset restores identical deterministic behavior
        ctrl.reset()
        self.assertEqual(ctrl.state, "navigate")
        self.assertEqual(ctrl.act_with_depth((3.0, 0.0), (2.0, 2.0, 2.0)), FORWARD)

    @unittest.skipUnless(HAS_NUMPY, "numpy required for image array extraction")
    def test_extract_narrow_3bin_depth_ignores_zero_holes(self) -> None:
        import numpy as np

        img = np.full((100, 100, 1), 0.5, dtype=np.float32)  # 5.0 m everywhere
        img[40:60, :39, 0] = 0.2   # left = 2.0 m
        img[40:60, 39:61, 0] = 0.08  # center = 0.8 m
        img[40:60, 45:55, 0] = 0.0   # rendering hole (<= 0.01 m) must be ignored
        img[40:60, 61:, 0] = 0.35  # right = 3.5 m
        dl, dc, dr = extract_narrow_3bin_depth(img, max_depth_m=10.0)
        self.assertAlmostEqual(dl, 2.0, places=3)
        self.assertAlmostEqual(dc, 0.8, places=3)
        self.assertAlmostEqual(dr, 3.5, places=3)


class AuditScriptTests(unittest.TestCase):
    def test_audit_trace_isolation_pass_and_detect_mismatch(self) -> None:
        cfg_path = ROOT / "configs" / "kpb_v2_selected.json"
        cfg_raw = json.loads(cfg_path.read_text(encoding="utf-8"))
        cfg_raw["cone_schedule_deg"] = tuple(cfg_raw["cone_schedule_deg"])
        ctrl = KinestheticPledgeBugController(KPBConfig(**cfg_raw))
        ctrl.reset()

        obs_seq = [(3.0, 0.0), (2.75, 0.0), (2.50, 0.0), (0.15, 0.0)]
        steps = []
        for idx, pg in enumerate(obs_seq, start=1):
            act = ctrl.act(pg)
            steps.append({"step": idx, "pointgoal": list(pg), "action": act})

        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            trace_file = tdir / "synthetic_ep.json.gz"
            with gzip.open(trace_file, "wt", encoding="utf-8") as fh:
                json.dump({"key": "synthetic", "steps": steps}, fh)

            ok = audit_traces(cfg_path, [tdir])
            self.assertEqual(ok["status"], "VERIFIED")
            self.assertEqual(ok["episodes_replayed"], 1)
            self.assertEqual(ok["steps_replayed"], len(obs_seq))
            self.assertEqual(ok["action_mismatches"], 0)

            # Corrupt one recorded action and verify auditor catches it
            bad_steps = [dict(s) for s in steps]
            bad_steps[0]["action"] = (bad_steps[0]["action"] + 1) % 4
            with gzip.open(trace_file, "wt", encoding="utf-8") as fh:
                json.dump({"key": "synthetic", "steps": bad_steps}, fh)
            bad = audit_traces(cfg_path, [tdir])
            self.assertEqual(bad["status"], "MISMATCH")
            self.assertEqual(bad["action_mismatches"], 1)


if __name__ == "__main__":
    unittest.main()
