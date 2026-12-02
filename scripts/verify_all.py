#!/usr/bin/env python3
"""One-command full offline codebase & results verification suite for KPB v2.0.

Runs without Habitat-Sim or GPU on any standard Python 3.9+ environment:
  Gate 1: Python syntax/compilation audit across src/, scripts/, tests/
  Gate 2: Frozen core SHA-256 provenance & AST 2-float sensor-isolation audit
  Gate 3: Hygiene check (zero hardcoded personal/server paths in source code)
  Gate 4: Automated unit test suite (zero-dep tests always; analysis tests if pandas available)
  Gate 5: Offline 300-episode / 18,538-step 2-float trace-replay isolation audit
  Gate 6: Raw CSV <-> Summary JSON numerical consistency & zero-regression cross-check
  Gate 7: MANIFEST.sha256 file-by-file integrity verification (when present or required)
"""

from __future__ import annotations

import argparse
import ast
import csv
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import py_compile
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
SCRIPTS = ROOT / "scripts"
for p in (SRC, SCRIPTS):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from audit_trace_isolation import audit_traces  # noqa: E402


FROZEN_CORE_SHA256 = {
    "src/pointnav/kinesthetic_bug.py": "bf7f0f1467b50f54dca4ef22ae5f64be49dba58e910c534156fafc995650dcab",
    "src/pointnav/kpb_depth.py": "4d4ec2333cd599097ae547381ba565d3f936fdd4b752e5f3a746bddc77bcedb6",
    "configs/kpb_v2_selected.json": "cd0a8a05509a37964b487529461197b3711d6773a3d0542652184416d716ecff",
    "configs/episode_lists.json": "8d181ccaa299adf7b6be40a5b311474d5953752c70df5d2123129e532727a63d",
}

ALLOWED_KPB_IMPORTS = {"__future__", "controllers", "dataclasses", "math", "numbers", "typing"}
FORBIDDEN_KPB_TOKENS = (
    "habitat",
    "navmesh",
    "shortest_path",
    "get_agent_state",
    "depth",
    "rgb",
)
FORBIDDEN_PERSONAL_PATHS = ("/Users/", "/Knowin_2/", "/root/miniconda3")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def gate_1_syntax() -> dict:
    py_files = sorted(
        p
        for folder in ("src", "scripts", "tests")
        for p in (ROOT / folder).rglob("*.py")
        if "__pycache__" not in p.parts
    )
    errors = []
    for p in py_files:
        try:
            py_compile.compile(str(p), doraise=True)
        except py_compile.PyCompileError as exc:
            errors.append(f"{p.relative_to(ROOT)}: {exc}")
    return {
        "gate": "1_python_syntax",
        "passed": len(errors) == 0 and len(py_files) > 0,
        "files_checked": len(py_files),
        "errors": errors,
    }


def gate_2_frozen_and_ast_isolation() -> dict:
    hash_errors = []
    for rel, expected in FROZEN_CORE_SHA256.items():
        path = ROOT / rel
        if not path.exists():
            hash_errors.append(f"Missing frozen file: {rel}")
            continue
        actual = sha256_file(path)
        if actual != expected:
            hash_errors.append(f"Hash mismatch for {rel}: expected {expected}, got {actual}")

    kpb_src = (ROOT / "src/pointnav/kinesthetic_bug.py").read_text(encoding="utf-8")
    tree = ast.parse(kpb_src)
    imports = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module.split(".")[0])
    extra_imports = sorted(imports - ALLOWED_KPB_IMPORTS)

    code_identifiers = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            code_identifiers.add(node.id.lower())
        elif isinstance(node, ast.Attribute):
            code_identifiers.add(node.attr.lower())
    forbidden_hits = sorted(
        ident
        for ident in code_identifiers
        if any(tok in ident for tok in FORBIDDEN_KPB_TOKENS)
    )

    passed = not hash_errors and not extra_imports and not forbidden_hits
    return {
        "gate": "2_frozen_provenance_and_ast_isolation",
        "passed": passed,
        "frozen_files_verified": len(FROZEN_CORE_SHA256) - len(hash_errors),
        "kpb_imports": sorted(imports),
        "extra_imports": extra_imports,
        "forbidden_token_hits": forbidden_hits,
        "hash_errors": hash_errors,
    }


def gate_3_hygiene() -> dict:
    hits = []
    for folder in ("src", "scripts", "tests"):
        for p in sorted((ROOT / folder).rglob("*")):
            if not p.is_file() or "__pycache__" in p.parts or p.suffix == ".pyc":
                continue
            if p.name == "verify_all.py":
                continue
            text = p.read_text(encoding="utf-8", errors="ignore")
            for tok in FORBIDDEN_PERSONAL_PATHS:
                if tok in text:
                    hits.append(f"{p.relative_to(ROOT)} contains '{tok}'")
    return {
        "gate": "3_code_hygiene_no_hardcoded_paths",
        "passed": len(hits) == 0,
        "violations": hits,
    }


def gate_4_unit_tests() -> dict:
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    modules = [
        "test_controllers",
        "test_progress_recovery",
        "test_kinesthetic_bug",
        "test_kpb_depth_and_audit",
    ]
    has_pandas = importlib.util.find_spec("pandas") is not None and importlib.util.find_spec("numpy") is not None
    if has_pandas:
        modules.append("test_analysis")

    tests_dir = str(ROOT / "tests")
    if tests_dir not in sys.path:
        sys.path.insert(0, tests_dir)
    for mod in modules:
        suite.addTests(loader.loadTestsFromName(mod))

    runner = unittest.TextTestRunner(verbosity=0)
    result = runner.run(suite)
    return {
        "gate": "4_unit_tests",
        "passed": result.wasSuccessful() and result.testsRun > 0,
        "modules": modules,
        "tests_run": result.testsRun,
        "failures": len(result.failures),
        "errors": len(result.errors),
        "pandas_available": has_pandas,
    }


def gate_5_trace_replay() -> dict:
    audit = audit_traces(
        ROOT / "configs" / "kpb_v2_selected.json",
        [
            ROOT / "results" / "traces" / "primary",
            ROOT / "results" / "traces" / "followup",
        ],
    )
    passed = (
        audit["status"] == "VERIFIED"
        and audit["episodes_replayed"] == 300
        and audit["steps_replayed"] == 18538
        and audit["action_mismatches"] == 0
    )
    return {
        "gate": "5_offline_trace_replay_isolation",
        "passed": passed,
        "episodes_replayed": audit["episodes_replayed"],
        "steps_replayed": audit["steps_replayed"],
        "action_mismatches": audit["action_mismatches"],
    }


def _check_csv_vs_summary(csv_path: Path, summary_path: Path, label: str) -> list[str]:
    errors: list[str] = []
    rows_by_m: dict[str, list[dict]] = {}
    with csv_path.open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            rows_by_m.setdefault(r["method"], []).append(r)

    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    pooled = {r["method"]: r for r in summary["summary"] if r["group_type"] == "pooled"}
    for m, s in pooled.items():
        rs = rows_by_m.get(m, [])
        if len(rs) != s["n"]:
            errors.append(f"{label}/{m}: row count {len(rs)} != summary n {s['n']}")
            continue
        for col, skey in [
            ("success", "success_mean"),
            ("spl", "spl_mean"),
            ("soft_spl", "soft_spl_mean"),
            ("collisions", "collisions_mean"),
            ("action_count", "action_count_mean"),
            ("distance_to_goal", "distance_to_goal_mean"),
        ]:
            mean_val = sum(float(r[col]) for r in rs) / len(rs)
            if not math.isclose(mean_val, float(s[skey]), abs_tol=1e-9, rel_tol=0.0):
                errors.append(f"{label}/{m}/{col}: csv={mean_val} != summary={s[skey]}")
    return errors


def gate_6_results_consistency() -> dict:
    errors: list[str] = []
    pairs = [
        ("primary_150", ROOT / "results/primary_test_150.csv", ROOT / "results/analysis_primary_150/summary.json"),
        ("followup_150", ROOT / "results/followup_test_150.csv", ROOT / "results/analysis_followup_150/summary.json"),
        ("all_300", ROOT / "results/all_official_test_300.csv", ROOT / "results/analysis_all_300/summary.json"),
        ("val_100", ROOT / "results/generalization/official_val_100.csv", ROOT / "results/analysis_val_100/summary.json"),
        ("apartment1_100", ROOT / "results/generalization/unseen_apartment1_100.csv", ROOT / "results/analysis_apartment1_100/summary.json"),
    ]
    for label, csv_p, sum_p in pairs:
        errors.extend(_check_csv_vs_summary(csv_p, sum_p, label))

    # Cross-check zero regressions across all 500 episodes (all_300 + val_100 + apartment1_100)
    regressions_vs_baseline = 0
    regressions_vs_recovery = 0
    rescues_vs_baseline = 0
    rescues_vs_recovery = 0
    for csv_p in [
        ROOT / "results/all_official_test_300.csv",
        ROOT / "results/generalization/official_val_100.csv",
        ROOT / "results/generalization/unseen_apartment1_100.csv",
    ]:
        by_key: dict[tuple[str, str, str, str], dict] = {}
        with csv_p.open(encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                by_key[(r["split"], r["episode_id"], r["scene_id"], r["method"])] = r
        ep_keys = {(k[0], k[1], k[2]) for k in by_key}
        for ek in ep_keys:
            k_ok = float(by_key[(*ek, "kpb")]["success"]) > 0.5
            b_ok = float(by_key[(*ek, "baseline")]["success"]) > 0.5
            r_ok = float(by_key[(*ek, "recovery")]["success"]) > 0.5
            if k_ok and not b_ok:
                rescues_vs_baseline += 1
            if not k_ok and b_ok:
                regressions_vs_baseline += 1
            if k_ok and not r_ok:
                rescues_vs_recovery += 1
            if not k_ok and r_ok:
                regressions_vs_recovery += 1

    if regressions_vs_baseline != 0 or regressions_vs_recovery != 0:
        errors.append(
            f"Unexpected regressions: vs_baseline={regressions_vs_baseline}, vs_recovery={regressions_vs_recovery}"
        )

    # Cross-check stress_and_frontier CSV vs JSON
    stress_csv = ROOT / "results/stress/stress_and_frontier_primary_150.csv"
    stress_json = ROOT / "results/stress/stress_and_frontier_summary.json"
    stress_groups: dict[tuple[str, str], list[dict]] = {}
    with stress_csv.open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            stress_groups.setdefault((r["condition"], r["method"]), []).append(r)
    for item in json.loads(stress_json.read_text(encoding="utf-8")):
        rs = stress_groups.get((item["condition"], item["method"]), [])
        if len(rs) != item["n"]:
            errors.append(f"stress/{item['condition']}/{item['method']}: n mismatch")
            continue
        for col, skey in [("success", "success_mean"), ("spl", "spl_mean"), ("collisions", "collisions_mean")]:
            mv = sum(float(r[col]) for r in rs) / len(rs)
            if not math.isclose(mv, float(item[skey]), abs_tol=1e-9, rel_tol=0.0):
                errors.append(f"stress/{item['condition']}/{item['method']}/{col}: mismatch")

    # Cross-check dev600 ablation and determinism audit
    dev600 = json.loads((ROOT / "results/ablations/dev600_ablation.json").read_text(encoding="utf-8"))
    if len(dev600) != 10 or any(len(v) != 600 for v in dev600.values()):
        errors.append("dev600_ablation.json shape mismatch")

    repro = json.loads((ROOT / "results/audit/reproduction_check_kpb_v2.json").read_text(encoding="utf-8"))
    if repro.get("verification_status") != "VERIFIED" or repro.get("episodes_verified") != 50 or repro.get("mismatches"):
        errors.append("reproduction_check_kpb_v2.json is not VERIFIED")

    return {
        "gate": "6_results_numerical_consistency",
        "passed": len(errors) == 0,
        "corpora_verified": len(pairs) + 2,
        "rescues_vs_baseline_500ep": rescues_vs_baseline,
        "regressions_vs_baseline_500ep": regressions_vs_baseline,
        "rescues_vs_recovery_500ep": rescues_vs_recovery,
        "regressions_vs_recovery_500ep": regressions_vs_recovery,
        "errors": errors,
    }


def gate_7_manifest(require_manifest: bool) -> dict:
    manifest = ROOT / "MANIFEST.sha256"
    if not manifest.exists():
        return {
            "gate": "7_manifest_sha256",
            "passed": not require_manifest,
            "skipped": not require_manifest,
            "files_verified": 0,
            "errors": ["MANIFEST.sha256 not found"] if require_manifest else [],
        }
    errors = []
    verified = 0
    for line in manifest.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        expected_hash, rel = line.split("  ", 1)
        target = ROOT / rel
        if not target.exists():
            errors.append(f"Missing manifest file: {rel}")
            continue
        actual_hash = sha256_file(target)
        if actual_hash != expected_hash:
            errors.append(f"Checksum mismatch: {rel}")
            continue
        verified += 1
    return {
        "gate": "7_manifest_sha256",
        "passed": len(errors) == 0 and verified > 0,
        "skipped": False,
        "files_verified": verified,
        "errors": errors,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-manifest", action="store_true", help="Fail if MANIFEST.sha256 is absent.")
    parser.add_argument("--output", type=Path, default=None, help="Optional path to write JSON report.")
    args = parser.parse_args()

    gates = [
        gate_1_syntax(),
        gate_2_frozen_and_ast_isolation(),
        gate_3_hygiene(),
        gate_4_unit_tests(),
        gate_5_trace_replay(),
        gate_6_results_consistency(),
        gate_7_manifest(args.require_manifest),
    ]
    all_passed = all(g["passed"] for g in gates)
    report = {
        "overall_status": "PASSED" if all_passed else "FAILED",
        "gates_passed": sum(1 for g in gates if g["passed"]),
        "gates_total": len(gates),
        "gates": gates,
    }

    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    print("=" * 72)
    print(f"KPB v2.0 FULL VERIFICATION SUITE — {report['overall_status']} ({report['gates_passed']}/{report['gates_total']})")
    print("=" * 72)
    for g in gates:
        tag = "PASS" if g["passed"] else "FAIL"
        print(f"  [{tag}] {g['gate']}")
        for k, v in g.items():
            if k in ("gate", "passed"):
                continue
            if v in ([], 0) and k in ("errors", "violations", "hash_errors", "extra_imports", "forbidden_token_hits", "failures", "action_mismatches"):
                continue
            print(f"         {k}: {v}")
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
