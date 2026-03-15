#!/usr/bin/env python3
"""
HASH GUARDIAN -- Chain-of-custody SHA-256 manifest for all rawdata/ source files.

Usage:
    python scripts/hash_guardian.py [--timeout SECONDS]

Output:
    scripts/audit_results/hash_manifest.json

Computes SHA-256 (chunked 8KB) for every file under rawdata/,
cross-references WebArchive/Bookmark hashes.json metadata,
verifies prior run manifest input hashes (RUN-001, RUN-002),
and detects duplicate files (same hash, different paths).

Process management:
    - Writes PID file to prevent duplicate runs
    - Handles SIGTERM/SIGINT for graceful shutdown
    - Auto-cleans stale PID files from crashed processes
    - Configurable timeout (default: 600s / 10min)
"""

import hashlib
import json
import os
import sys
import signal
import atexit
import subprocess
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

# -- Config --
REPO_ROOT = Path(__file__).resolve().parent.parent
RAWDATA_DIR = REPO_ROOT / "rawdata"
RUNS_DIR = REPO_ROOT / "scripts" / "audit_results" / "runs"
OUTPUT_FILE = REPO_ROOT / "scripts" / "audit_results" / "hash_manifest.json"
PID_FILE = REPO_ROOT / "scripts" / ".hash_guardian.pid"
CHUNK_SIZE = 8192  # 8KB blocks for large-file safety
DEFAULT_TIMEOUT = 600  # 10 minutes max runtime

# -- Process management --
_shutdown_requested = False


def _signal_handler(signum, frame):
    """Handle SIGTERM/SIGINT for graceful shutdown."""
    global _shutdown_requested
    sig_name = signal.Signals(signum).name
    print(f"\n[HASH GUARDIAN] Received {sig_name} — shutting down gracefully...")
    _shutdown_requested = True


def _write_pid_file():
    """Write PID file. Cleans stale PIDs from dead processes."""
    if PID_FILE.exists():
        try:
            old_pid = int(PID_FILE.read_text().strip())
            # Check if old process is still alive
            try:
                os.kill(old_pid, 0)  # signal 0 = check existence
                print(f"[HASH GUARDIAN] Another instance running (PID {old_pid}). Exiting.")
                sys.exit(1)
            except (OSError, ProcessLookupError):
                # Old process is dead — stale PID file, clean it up
                print(f"[HASH GUARDIAN] Cleaning stale PID file (old PID {old_pid} is dead)")
                PID_FILE.unlink()
        except (ValueError, OSError):
            PID_FILE.unlink(missing_ok=True)

    PID_FILE.write_text(str(os.getpid()))


def _remove_pid_file():
    """Remove PID file on exit."""
    PID_FILE.unlink(missing_ok=True)


def sha256_file(filepath: Path) -> str:
    """Compute SHA-256 of a file using chunked reads (8KB blocks)."""
    h = hashlib.sha256()
    try:
        with open(filepath, "rb") as f:
            while True:
                chunk = f.read(CHUNK_SIZE)
                if not chunk:
                    break
                h.update(chunk)
        return h.hexdigest()
    except (PermissionError, OSError) as e:
        return f"ERROR:{e}"


def get_git_commit() -> str:
    """Get current short git commit hash."""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True, text=True, cwd=str(REPO_ROOT)
        )
        return result.stdout.strip() if result.returncode == 0 else "unknown"
    except Exception:
        return "unknown"


def scan_rawdata() -> tuple:
    """Walk rawdata/ recursively, hash every file."""
    files = {}
    errors = []
    total_size = 0
    count = 0

    for root, dirs, filenames in os.walk(RAWDATA_DIR):
        if _shutdown_requested:
            print(f"  [SHUTDOWN] Stopping scan after {count} files")
            break
        for fname in filenames:
            if _shutdown_requested:
                break
            filepath = Path(root) / fname
            try:
                size = filepath.stat().st_size
            except OSError as e:
                errors.append({"file": str(filepath), "error": str(e)})
                continue

            rel_path = str(filepath.relative_to(REPO_ROOT)).replace("\\", "/")
            sha = sha256_file(filepath)
            ext = filepath.suffix.lower() if filepath.suffix else "(none)"

            files[rel_path] = {
                "sha256": sha,
                "size_bytes": size,
                "extension": ext,
                "source": "original"
            }

            total_size += size
            count += 1

            if count % 100 == 0:
                print(f"  [{count}] Hashed: {rel_path[:80]}... ({size:,} bytes)")

    print(f"\nScan complete: {count} files, {total_size:,} bytes total")
    return files, errors, total_size


def find_duplicates(files: dict) -> list:
    """Find files with identical SHA-256 hashes (same content, different paths)."""
    hash_to_paths = defaultdict(list)
    for path, info in files.items():
        if not info["sha256"].startswith("ERROR:"):
            hash_to_paths[info["sha256"]].append(path)

    duplicates = []
    for sha, paths in hash_to_paths.items():
        if len(paths) > 1:
            size = files[paths[0]]["size_bytes"]
            duplicates.append({
                "sha256": sha,
                "files": sorted(paths),
                "size_bytes": size,
                "count": len(paths)
            })

    duplicates.sort(key=lambda d: (-d["count"], -d["size_bytes"]))
    return duplicates


def collect_webarchive_hashes(files: dict) -> dict:
    """Find all hashes.json files in rawdata and cross-reference."""
    xref = {
        "total_hashes_json_files": 0,
        "total_entries_checked": 0,
        "verified": 0,
        "mismatched": 0,
        "missing_files": 0,
        "details": []
    }

    for rel_path, info in files.items():
        if rel_path.endswith("/hashes.json"):
            xref["total_hashes_json_files"] += 1
            abs_path = REPO_ROOT / rel_path.replace("/", os.sep)
            parent_dir = abs_path.parent

            try:
                with open(abs_path, "r", encoding="utf-8") as f:
                    hashes_data = json.load(f)
            except (json.JSONDecodeError, OSError) as e:
                xref["details"].append({
                    "hashes_json": rel_path,
                    "status": "parse_error",
                    "error": str(e)
                })
                continue

            for filename, meta in hashes_data.items():
                if filename == "hashes.json":
                    continue
                xref["total_entries_checked"] += 1

                sibling_path = parent_dir / filename
                sibling_rel = str(sibling_path.relative_to(REPO_ROOT)).replace("\\", "/")

                if sibling_rel in files:
                    expected_hash = meta.get("sha256", "")
                    actual_hash = files[sibling_rel]["sha256"]
                    if expected_hash == actual_hash:
                        xref["verified"] += 1
                    else:
                        xref["mismatched"] += 1
                        xref["details"].append({
                            "hashes_json": rel_path,
                            "file": sibling_rel,
                            "expected_sha256": expected_hash,
                            "actual_sha256": actual_hash,
                            "status": "MISMATCH"
                        })
                else:
                    xref["missing_files"] += 1

    return xref


def verify_run_inputs() -> list:
    """Verify input file hashes from RUN-001 and RUN-002 manifests."""
    integrity_checks = []

    for run_file in ["RUN-001.json", "RUN-002.json"]:
        run_path = RUNS_DIR / run_file
        if not run_path.exists():
            integrity_checks.append({
                "run_id": run_file.replace(".json", ""),
                "status": "manifest_missing"
            })
            continue

        with open(run_path, "r", encoding="utf-8") as f:
            run_data = json.load(f)

        run_id = run_data.get("run_id", run_file.replace(".json", ""))

        for inp in run_data.get("inputs", []):
            file_path = inp.get("file", "")
            expected_hash = inp.get("sha256", "")
            if not expected_hash:
                continue

            abs_path = REPO_ROOT / file_path.replace("/", os.sep)
            if abs_path.exists():
                actual_hash = sha256_file(abs_path)
                status = "VERIFIED" if actual_hash == expected_hash else "MODIFIED"
            else:
                actual_hash = None
                status = "MISSING"

            integrity_checks.append({
                "run_id": run_id,
                "file": file_path,
                "expected_sha256": expected_hash,
                "actual_sha256": actual_hash,
                "status": status
            })

    return integrity_checks


def build_extension_summary(files: dict) -> dict:
    """Summarize file counts and sizes by extension."""
    ext_stats = defaultdict(lambda: {"count": 0, "total_bytes": 0})
    for info in files.values():
        ext = info["extension"]
        ext_stats[ext]["count"] += 1
        ext_stats[ext]["total_bytes"] += info["size_bytes"]
    return dict(sorted(ext_stats.items(), key=lambda x: -x[1]["total_bytes"]))


def build_directory_summary(files: dict) -> dict:
    """Summarize file counts by top-level rawdata subdirectory."""
    dir_stats = defaultdict(lambda: {"count": 0, "total_bytes": 0})
    for path, info in files.items():
        parts = path.split("/")
        if len(parts) >= 2:
            top_dir = parts[1]
        else:
            top_dir = "(root)"
        dir_stats[top_dir]["count"] += 1
        dir_stats[top_dir]["total_bytes"] += info["size_bytes"]
    return dict(sorted(dir_stats.items(), key=lambda x: -x[1]["total_bytes"]))


def main():
    import argparse
    parser = argparse.ArgumentParser(description="HASH GUARDIAN — SHA-256 manifest generator")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT,
                        help=f"Max runtime in seconds (default: {DEFAULT_TIMEOUT})")
    args = parser.parse_args()

    # Process management: PID file + signal handlers + atexit cleanup
    _write_pid_file()
    atexit.register(_remove_pid_file)
    signal.signal(signal.SIGTERM, _signal_handler)
    signal.signal(signal.SIGINT, _signal_handler)
    if hasattr(signal, "SIGALRM"):
        signal.signal(signal.SIGALRM, lambda s, f: (_ for _ in ()).throw(
            TimeoutError(f"Hash guardian exceeded {args.timeout}s timeout")))
        signal.alarm(args.timeout)

    start_time = datetime.now(timezone.utc)
    print("=" * 72)
    print(f"HASH GUARDIAN (PID {os.getpid()}, timeout {args.timeout}s)")
    print(f"Timestamp: {start_time.isoformat()}")
    print(f"Rawdata dir: {RAWDATA_DIR}")
    print("=" * 72)

    print("\n[1/5] Scanning rawdata/ recursively and computing SHA-256 hashes...")
    files, errors, total_size = scan_rawdata()

    print("\n[2/5] Detecting duplicate files (same SHA-256)...")
    duplicates = find_duplicates(files)
    dup_count = sum(d["count"] for d in duplicates)
    dup_unique = len(duplicates)
    print(f"  Found {dup_unique} duplicate groups ({dup_count} total files)")

    print("\n[3/5] Cross-referencing WebArchive/Bookmark hashes.json metadata...")
    webarchive_xref = collect_webarchive_hashes(files)
    print(f"  Checked {webarchive_xref['total_hashes_json_files']} hashes.json files")
    print(f"  Entries verified: {webarchive_xref['verified']}")
    print(f"  Mismatches: {webarchive_xref['mismatched']}")
    print(f"  Missing files: {webarchive_xref['missing_files']}")

    print("\n[4/5] Verifying RUN-001 and RUN-002 input file integrity...")
    integrity_checks = verify_run_inputs()
    for check in integrity_checks:
        status_icon = "OK" if check["status"] == "VERIFIED" else "!!"
        fname = check.get('file', 'N/A')
        print(f"  [{status_icon}] {fname} -> {check['status']}")

    print("\n[5/5] Building hash manifest...")
    git_commit = get_git_commit()

    size_human = f"{total_size / (1024**3):.2f} GB" if total_size > 1024**3 else f"{total_size / (1024**2):.1f} MB"

    manifest = {
        "_run": {
            "run_id": "RUN-004",
            "phase": "HASH_GUARDIAN",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "git_commit": git_commit
        },
        "manifest_date": datetime.now(timezone.utc).isoformat(),
        "total_files": len(files),
        "total_size_bytes": total_size,
        "total_size_human": size_human,
        "extension_summary": build_extension_summary(files),
        "directory_summary": build_directory_summary(files),
        "files": files,
        "duplicates": duplicates,
        "duplicate_summary": {
            "duplicate_groups": dup_unique,
            "total_duplicate_files": dup_count,
            "wasted_bytes": sum(d["size_bytes"] * (d["count"] - 1) for d in duplicates)
        },
        "webarchive_bookmark_cross_reference": webarchive_xref,
        "integrity_checks": integrity_checks,
        "errors": errors
    }

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)

    print(f"\nManifest written to: {OUTPUT_FILE}")
    print(f"  Total files: {len(files)}")
    print(f"  Total size: {size_human}")
    print(f"  Duplicate groups: {dup_unique}")
    verified_count = sum(1 for c in integrity_checks if c['status'] == 'VERIFIED')
    print(f"  Integrity checks: {len(integrity_checks)} ({verified_count} verified)")
    print(f"  WebArchive cross-refs: {webarchive_xref['verified']} verified, "
          f"{webarchive_xref['mismatched']} mismatched")
    print(f"  Errors: {len(errors)}")

    # Update RUN-004 manifest
    run004_path = RUNS_DIR / "RUN-004.json"
    if run004_path.exists():
        with open(run004_path, "r", encoding="utf-8") as f:
            run004 = json.load(f)
        run004["phases"].append({
            "phase": "HASH_GUARDIAN",
            "status": "COMPLETE",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "agent": "hash_guardian.py",
            "total_files_hashed": len(files),
            "total_size_bytes": total_size,
            "duplicate_groups": dup_unique,
            "integrity_checks_passed": verified_count,
            "integrity_checks_total": len(integrity_checks),
            "webarchive_verified": webarchive_xref["verified"],
            "webarchive_mismatched": webarchive_xref["mismatched"]
        })
        run004["outputs"].append({
            "file": "scripts/audit_results/hash_manifest.json",
            "phase": "HASH_GUARDIAN",
            "description": f"SHA-256 manifest: {len(files)} files, {size_human}, "
                          f"{dup_unique} duplicate groups, {len(integrity_checks)} integrity checks"
        })
        with open(run004_path, "w", encoding="utf-8") as f:
            json.dump(run004, f, indent=2, ensure_ascii=False)
        print(f"\nUpdated {run004_path}")

    print("\n" + "=" * 72)
    print("HASH GUARDIAN COMPLETE")
    print("=" * 72)


if __name__ == "__main__":
    try:
        main()
    except TimeoutError as e:
        print(f"\n[HASH GUARDIAN] {e}")
        print("Partial results may have been written. Re-run with --timeout to increase.")
        sys.exit(2)
    except KeyboardInterrupt:
        print("\n[HASH GUARDIAN] Interrupted by user")
        sys.exit(130)
    finally:
        _remove_pid_file()
