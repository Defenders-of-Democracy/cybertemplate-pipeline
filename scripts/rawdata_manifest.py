#!/usr/bin/env python3
"""
rawdata_manifest.py — Write forensic/rawdata_manifest.json (path, size, sha256) for every file in rawdata/.

Run after ingestion or at milestones; then run forensic_sign.py. The manifest is included in the
forensic snapshot so you have a signed record of rawdata contents without hashing rawdata on every commit.

Usage (from repo root):
  python scripts/rawdata_manifest.py [--output PATH] [--run-id RUN-NNN]

  --output  Default: forensic/rawdata_manifest.json
  --run-id  Run ID for first_seen_run field (default: "genesis" for existing files)
"""
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path


def file_sha256(path: Path, chunk_mb: int = 8) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(chunk_mb * (1 << 20)), b""):
            h.update(chunk)
    return h.hexdigest()


def load_existing_manifest(out_path: Path) -> dict:
    """Load existing manifest to preserve first_seen_run values."""
    if not out_path.exists():
        return {}
    try:
        data = json.loads(out_path.read_text(encoding="utf-8"))
        return {f["path"]: f for f in data.get("files", [])}
    except Exception:
        return {}


def main():
    import argparse
    p = argparse.ArgumentParser(description="Write rawdata file manifest to forensic/ for signed custody.")
    p.add_argument("--output", default=None, help="Output JSON path (default: forensic/rawdata_manifest.json)")
    p.add_argument("--run-id", default="genesis", help="Run ID for new files' first_seen_run field (default: genesis)")
    p.add_argument("--total-size", action="store_true", help="Also report total size in output")
    args = p.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    rawdata = repo_root / "rawdata"
    forensic = repo_root / "forensic"

    if not rawdata.is_dir():
        print("rawdata/ not found; nothing to do.", flush=True)
        return

    out_path = Path(args.output) if args.output else forensic / "rawdata_manifest.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # Load existing to preserve first_seen_run per file
    existing = load_existing_manifest(out_path)

    entries = []
    total_bytes = 0
    for f in sorted(rawdata.rglob("*")):
        if not f.is_file():
            continue
        rel = f.relative_to(rawdata)
        rel_str = str(rel).replace("\\", "/")
        try:
            st = f.stat()
            sha = file_sha256(f)
            # Subdirectory group: first path component (or "." for root files)
            parts = rel.parts
            subdir = parts[0] if len(parts) > 1 else "."
            # Preserve first_seen_run if file was seen before
            prev = existing.get(rel_str, {})
            first_seen = prev.get("first_seen_run", args.run_id)
            total_bytes += st.st_size
            entries.append({
                "path": rel_str,
                "size_bytes": st.st_size,
                "sha256": sha,
                "date_modified_utc": datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).isoformat(),
                "first_seen_run": first_seen,
                "subdirectory_group": subdir,
            })
        except OSError as e:
            print(f"  skip {rel}: {e}", flush=True)

    manifest = {
        "schema_version": "1.1",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "source_dir": str(rawdata),
        "file_count": len(entries),
        "total_size_bytes": total_bytes,
        "files": entries,
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    size_gb = total_bytes / (1 << 30)
    print(f"Wrote {len(entries)} entries ({size_gb:.2f} GB) to {out_path}. Run forensic_sign.py to include in snapshot.")


if __name__ == "__main__":
    main()
