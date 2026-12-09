#!/usr/bin/env python3
"""Package the submission-ready KPB v2.0 codebase, verified results, and checksums.

Generates:
  - configs/final_artifact_manifest.json
  - MANIFEST.sha256 (standard sha256sum / shasum -a 256 format)
  - dist/aiaa4220_habitat_kpb_v2_submission.zip (+ .sha256)

Verifies every archived file's SHA-256 directly from the written ZIP archive.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE_PREFIX = "aiaa4220_habitat_kpb_v2/"
INCLUDE_TOP_FILES = [
    "00_START_HERE.md",
    "README.md",
    "pyproject.toml",
    "requirements-pip.txt",
    ".gitignore",
]
INCLUDE_DIRS = ["src", "scripts", "tests", "configs", "docs", "references", "results", "deliverables"]
EXCLUDED_PARTS = {"__pycache__", ".pytest_cache", "reproduction", "dev", "dist", "logs", ".env", "vendor", "data", "videos"}
EXCLUDED_NAMES = {
    ".DS_Store",
    "MANIFEST.sha256",
    "final_artifact_manifest.json",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def current_git_commit() -> str:
    try:
        return subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
    except Exception:
        return "unknown"


def collect_files() -> list[Path]:
    files: list[Path] = []
    for name in INCLUDE_TOP_FILES:
        p = ROOT / name
        if not p.exists():
            raise FileNotFoundError(f"Missing required top-level file: {name}")
        files.append(p)

    for folder in INCLUDE_DIRS:
        base = ROOT / folder
        if not base.exists():
            raise FileNotFoundError(f"Missing required directory: {folder}")
        for path in base.rglob("*"):
            if not path.is_file() or path.is_symlink():
                continue
            rel = path.relative_to(ROOT)
            if any(part in EXCLUDED_PARTS for part in rel.parts):
                continue
            if path.suffix == ".pyc" or path.name in EXCLUDED_NAMES:
                continue
            files.append(path)

    return sorted(set(files))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "dist" / "aiaa4220_habitat_kpb_v2_submission.zip",
        help="Output ZIP archive path.",
    )
    parser.add_argument(
        "--source-commit",
        default=None,
        help="Git commit hash to record (defaults to current HEAD).",
    )
    args = parser.parse_args()

    source_commit = args.source_commit or current_git_commit()
    files = collect_files()

    required_results = [
        "docs/VERIFICATION_REPORT.md",
        "src/pointnav/kinesthetic_bug.py",
        "src/pointnav/kpb_depth.py",
        "configs/kpb_v2_selected.json",
        "scripts/make_report_figures.py",
        "deliverables/report.pdf",
        "deliverables/report.docx",
        "deliverables/demo.mp4",
        "results/all_official_test_300.csv",
        "results/primary_test_150.csv",
        "results/followup_test_150.csv",
        "results/generalization/official_val_100.csv",
        "results/generalization/unseen_apartment1_100.csv",
        "results/ablations/dev600_ablation.json",
        "results/ablations/primary_ablations_150.csv",
        "results/stress/stress_and_frontier_primary_150.csv",
        "results/stress/stress_and_frontier_summary.json",
        "results/stress/stress_and_frontier_plot.png",
        "results/audit/reproduction_check_kpb_v2.json",
        "results/audit/trace_replay_audit_v2.json",
        "results/case_studies/maps/castle_34.npz",
        "results/case_studies/maps/castle_71.npz",
        "results/case_studies/traces/kpb/castle_34.json.gz",
        "results/case_studies/traces/kpb/castle_71.json.gz",
        "results/case_studies/traces/baseline/castle_34.json.gz",
        "results/case_studies/traces/baseline/castle_71.json.gz",
        "results/unseen_cases/summary.json",
        "results/unseen_cases/maps/apartment_15.npz",
        "results/unseen_cases/maps/apartment_25.npz",
        "results/unseen_cases/maps/apartment_69.npz",
        "results/unseen_cases/maps/apartment_86.npz",
        "results/unseen_cases/traces/kpb/apartment_15.json.gz",
        "results/unseen_cases/traces/kpb/apartment_25.json.gz",
        "results/unseen_cases/traces/oracle/apartment_15.json.gz",
        "results/unseen_cases/traces/oracle/apartment_25.json.gz",
        "results/report_figures/fig1_baseline.png",
        "results/report_figures/fig2_method.png",
        "results/report_figures/fig3_primary.png",
        "results/report_figures/fig4_mechanism.png",
        "results/report_figures/fig5_cases.png",
        "results/report_figures/report_figure_stats.json",
    ]
    file_set = {str(p.relative_to(ROOT)) for p in files}
    for req in required_results:
        if req not in file_set:
            raise FileNotFoundError(f"Missing required submission artifact: {req}")

    records = {
        str(path.relative_to(ROOT)): {
            "bytes": path.stat().st_size,
            "sha256": sha256_file(path),
        }
        for path in files
    }

    manifest_path = ROOT / "configs" / "final_artifact_manifest.json"
    manifest_payload = {
        "project": "AIAA4220 Habitat PointNav — Dimensionless Kinesthetic Pledge-Bug (KPB v2.0)",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "pretest_original_commit": "39cc5b0d5424f9c745b71894d51ee9f02124cc62",
        "frozen_kpb_v1_commit": "5297263",
        "frozen_kpb_v2_commit": "ddbcc2e",
        "pre_packaging_commit": source_commit,
        "release_tag": "v2.0-final",
        "scope": (
            "AIAA 4220 Track 5 Habitat PointNav codebase: unmodified reactive baseline vs. "
            "frozen Dimensionless Kinesthetic Pledge-Bug (KPB v2.0), unit tests, frozen configs, "
            "500 held-out & unseen-building evaluation episodes, dev600 ablations, zero-retune "
            "stress tests, 300 compressed 2-float replay traces, unseen apartment_1 failure "
            "renders, 48 s silent demo video, and 6-page written report."
        ),
        "file_count_excluding_checksum_manifests": len(records),
        "files": records,
    }
    manifest_path.write_text(json.dumps(manifest_payload, indent=2) + "\n", encoding="utf-8")

    manifested_files = sorted(set(files + [manifest_path]))
    checksums_path = ROOT / "MANIFEST.sha256"
    checksums_path.write_text(
        "".join(f"{sha256_file(p)}  {p.relative_to(ROOT)}\n" for p in manifested_files),
        encoding="utf-8",
    )

    archive_files = sorted(set(manifested_files + [checksums_path]))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(args.output, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in archive_files:
            zf.write(p, ARCHIVE_PREFIX + str(p.relative_to(ROOT)))

    # Full ZIP integrity & byte-level SHA-256 verification
    with zipfile.ZipFile(args.output, "r") as zf:
        bad = zf.testzip()
        if bad is not None:
            raise ValueError(f"ZIP CRC integrity check failed: {bad}")
        for p in manifested_files:
            rel = str(p.relative_to(ROOT))
            actual = hashlib.sha256(zf.read(ARCHIVE_PREFIX + rel)).hexdigest()
            expected = sha256_file(p)
            if actual != expected:
                raise ValueError(f"ZIP content hash mismatch: {rel}")

    zip_digest = sha256_file(args.output)
    args.output.with_suffix(args.output.suffix + ".sha256").write_text(
        f"{zip_digest}  {args.output.name}\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "archive": str(args.output),
                "files": len(archive_files),
                "bytes": args.output.stat().st_size,
                "megabytes": round(args.output.stat().st_size / (1024 * 1024), 2),
                "sha256": zip_digest,
                "integrity": "PASSED",
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
