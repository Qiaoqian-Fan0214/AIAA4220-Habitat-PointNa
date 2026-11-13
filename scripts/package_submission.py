"""Package source, actual results and final artifacts; exclude installed runtimes."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import zipfile


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    roots = ["src", "scripts", "tests", "configs", "references", "results", "logs", "artifacts", "deliverables"]
    files = [root / name for name in ["README.md", "pyproject.toml", "requirements-pip.txt", ".gitignore"]]
    for name in roots:
        for path in (root / name).rglob("*"):
            relative = path.relative_to(root)
            if not path.is_file() or path.is_symlink():
                continue
            if any(part in {"__pycache__", "node_modules", "build", "video_qa"} for part in relative.parts):
                continue
            if path.suffix == ".pyc" or path.name in {"MANIFEST.sha256", "final_artifact_manifest.json", "submission_bundle.zip", "submission_bundle.zip.sha256"}:
                continue
            files.append(path)
    files = sorted(set(files))
    required = ["report.docx", "report.pdf", "slides.pptx", "slides.pdf", "demo.mp4", "ACCEPTANCE_ZH.md", "DEFENSE_ZH.md"]
    for name in required:
        if root / "deliverables" / name not in files:
            raise FileNotFoundError(f"Missing final deliverable: {name}")
    records = {str(path.relative_to(root)): {"bytes": path.stat().st_size, "sha256": sha256(path)} for path in files}
    manifest = root / "configs/final_artifact_manifest.json"
    manifest.write_text(json.dumps({
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "pretest_commit": "39cc5b0d5424f9c745b71894d51ee9f02124cc62",
        "final_source_commit": args.source_commit,
        "scope": "Completed experiment and final artifacts. Installed environment, scene data and caches remain on the server; setup instructions and exact dependency/data hashes are included.",
        "file_count_excluding_checksum_manifests": len(records),
        "files": records,
    }, indent=2) + "\n")
    files.append(manifest)
    checksums = root / "MANIFEST.sha256"
    checksums.write_text("".join(f"{sha256(path)}  {path.relative_to(root)}\n" for path in sorted(files)))
    files.append(checksums)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(args.output, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in sorted(files):
            archive.write(path, "aiaa4220_habitat/" + str(path.relative_to(root)))
    with zipfile.ZipFile(args.output) as archive:
        bad_member = archive.testzip()
        if bad_member:
            raise ValueError(f"ZIP integrity check failed: {bad_member}")
        for relative, record in records.items():
            actual = hashlib.sha256(archive.read("aiaa4220_habitat/" + relative)).hexdigest()
            if actual != record["sha256"]:
                raise ValueError(f"Archive hash mismatch: {relative}")
    digest = sha256(args.output)
    args.output.with_suffix(args.output.suffix + ".sha256").write_text(f"{digest}  {args.output.name}\n")
    print(json.dumps({"archive": str(args.output), "files": len(files), "bytes": args.output.stat().st_size, "sha256": digest, "integrity": "passed"}, indent=2))


if __name__ == "__main__":
    main()
