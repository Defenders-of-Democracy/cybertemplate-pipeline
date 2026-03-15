#!/usr/bin/env python3
"""
b2_verify_sync.py — Daily/on-demand verification: backup vs working bucket

Architecture:
    your-backup-bucket (BACKUP)  — permanent archive, NEVER modified, source of truth
    <working-bucket> (WORKING) — collaborator/CDN access, should match backup

Usage:
    python scripts/b2_verify_sync.py --working-bucket myproject-public
    python scripts/b2_verify_sync.py --working-bucket myproject-public --theme prometheus-metrics
    python scripts/b2_verify_sync.py --working-bucket myproject-public --quick
    python scripts/b2_verify_sync.py --working-bucket myproject-public --timeout 600

Output: forensic/b2_verify/verify-YYYY-MM-DD.json (+ optional theme manifests)
"""
import argparse
import json
import os
import re
import signal
import subprocess
import sys
import atexit
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PID_FILE = REPO_ROOT / "scripts" / ".b2_verify_sync.pid"
FSL_LOG = REPO_ROOT / "forensic" / "forensic-script-log.md"
BACKUP_MANIFEST = REPO_ROOT / "forensic" / "b2_backup_manifest.json"
WORKING_MANIFEST = REPO_ROOT / "forensic" / "b2_working_manifest.json"
VERIFY_DIR = REPO_ROOT / "forensic" / "b2_verify"
DEFAULT_TIMEOUT = 600

BACKUP_BUCKET = "your-backup-bucket"
WORKING_BUCKET = None  # Must be provided via --working-bucket

shutdown = False


def handler(sig, frame):
    global shutdown
    shutdown = True


signal.signal(signal.SIGTERM, handler)
signal.signal(signal.SIGINT, handler)


def write_pid():
    if PID_FILE.exists():
        old_pid = int(PID_FILE.read_text().strip())
        try:
            os.kill(old_pid, 0)
            print(f"Already running (PID {old_pid}). Exiting.")
            sys.exit(1)
        except (OSError, ProcessLookupError):
            PID_FILE.unlink()
    PID_FILE.write_text(str(os.getpid()))


def remove_pid():
    PID_FILE.unlink(missing_ok=True)


atexit.register(remove_pid)


def b2_list_bucket(bucket_name, timeout=120):
    """List all objects in a B2 bucket. Returns list of dicts or None on error."""
    try:
        result = subprocess.run(
            ["b2", "ls", "--recursive", "--json", bucket_name],
            capture_output=True, text=True, timeout=timeout
        )
        if result.returncode != 0:
            print(f"  ERROR listing {bucket_name}: {result.stderr.strip()}")
            return None
        objects = []
        for line in result.stdout.strip().split("\n"):
            line = line.strip()
            if not line:
                continue
            try:
                objects.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return objects
    except FileNotFoundError:
        print("ERROR: 'b2' CLI not found. Install: pip install b2")
        sys.exit(1)
    except subprocess.TimeoutExpired:
        print(f"ERROR: Listing {bucket_name} timed out")
        return None


def verify_buckets(backup_objects, working_objects, theme_filter=None):
    """Compare backup and working bucket objects. Returns verification report."""
    # Build lookups
    backup_by_key = {}
    for obj in backup_objects:
        key = obj.get("fileName", "")
        backup_by_key[key] = {
            "sha1": obj.get("contentSha1"),
            "size": obj.get("contentLength", obj.get("size", 0)),
        }

    working_by_key = {}
    for obj in working_objects:
        key = obj.get("fileName", "")
        working_by_key[key] = {
            "sha1": obj.get("contentSha1"),
            "size": obj.get("contentLength", obj.get("size", 0)),
        }

    # If theme filter, load theme manifest to get relevant keys
    if theme_filter:
        theme_file = VERIFY_DIR / f"theme-{theme_filter}.json"
        if theme_file.exists():
            theme_data = json.load(open(theme_file))
            theme_keys = set(theme_data.get("files", []))
            backup_by_key = {k: v for k, v in backup_by_key.items() if k in theme_keys}
        else:
            print(f"  WARNING: Theme manifest not found: {theme_file.name}")
            print(f"  Run b2_bucket_copy.py first to generate theme manifests.")

    matches = 0
    mismatches = []
    missing_in_working = []
    extra_in_working = []
    sha1_unknown = 0

    for key, backup_info in backup_by_key.items():
        if shutdown:
            break
        if key not in working_by_key:
            missing_in_working.append(key)
            continue

        working_info = working_by_key[key]

        # Compare SHA1
        b_sha1 = backup_info["sha1"]
        w_sha1 = working_info["sha1"]
        if b_sha1 and w_sha1:
            if b_sha1 == w_sha1:
                matches += 1
            else:
                mismatches.append({
                    "key": key,
                    "backup_sha1": b_sha1,
                    "working_sha1": w_sha1,
                    "backup_size": backup_info["size"],
                    "working_size": working_info["size"],
                })
        else:
            # SHA1 not available — compare by size as fallback
            if backup_info["size"] == working_info["size"]:
                matches += 1
                sha1_unknown += 1
            else:
                mismatches.append({
                    "key": key,
                    "reason": "size_mismatch_no_sha1",
                    "backup_size": backup_info["size"],
                    "working_size": working_info["size"],
                })

    # Check for extra files in working that aren't in backup
    for key in working_by_key:
        if key not in backup_by_key:
            extra_in_working.append(key)

    return {
        "files_checked": len(backup_by_key),
        "matches": matches,
        "sha1_unknown": sha1_unknown,
        "mismatches": len(mismatches),
        "mismatch_details": mismatches[:50],  # Cap detail output
        "missing_in_working": len(missing_in_working),
        "missing_keys": missing_in_working[:50],
        "extra_in_working": len(extra_in_working),
        "extra_keys": extra_in_working[:50],
        "result": "PASS" if len(mismatches) == 0 and len(missing_in_working) == 0 else "FAIL",
    }


def log_fsl_entry(action, result_summary):
    """Append FSL entry to forensic-script-log.md."""
    if not FSL_LOG.exists():
        return
    content = FSL_LOG.read_text(encoding="utf-8")
    numbers = [int(m.group(1)) for m in re.finditer(r"FSL-(\d+)", content)]
    next_num = max(numbers) + 1 if numbers else 1
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    entry = f"""
### FSL-{next_num:03d}: {action}
- **Date:** {now}
- **Script:** `scripts/b2_verify_sync.py`
- **Operator:** automated
- **Result:** {result_summary}
"""
    with open(FSL_LOG, "a", encoding="utf-8") as f:
        f.write(entry)
    print(f"Logged FSL-{next_num:03d}")


def main():
    global WORKING_BUCKET

    parser = argparse.ArgumentParser(description="B2 dual-bucket verification")
    parser.add_argument("--working-bucket", type=str, required=True,
                        help="Name of the working/public bucket to verify against backup")
    parser.add_argument("--theme", type=str, default=None,
                        help="Verify only files in this theme (e.g., prometheus-metrics)")
    parser.add_argument("--quick", action="store_true",
                        help="Quick mode: just compare object counts, skip hash comparison")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    args = parser.parse_args()

    WORKING_BUCKET = args.working_bucket

    write_pid()

    print("=" * 60)
    print("B2 Dual-Bucket Verification")
    if args.theme:
        print(f"Theme filter: {args.theme}")
    print("=" * 60)

    # Step 1: List both buckets
    print(f"\n[1/3] Listing backup bucket: {BACKUP_BUCKET}")
    backup_objects = b2_list_bucket(BACKUP_BUCKET, timeout=args.timeout)
    if backup_objects is None:
        print("FATAL: Could not list backup bucket.")
        sys.exit(1)
    print(f"  {len(backup_objects)} objects")

    print(f"\n[2/3] Listing working bucket: {WORKING_BUCKET}")
    working_objects = b2_list_bucket(WORKING_BUCKET, timeout=args.timeout)
    if working_objects is None:
        print("FATAL: Could not list working bucket.")
        sys.exit(1)
    print(f"  {len(working_objects)} objects")

    if args.quick:
        # Quick mode: just counts
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        VERIFY_DIR.mkdir(parents=True, exist_ok=True)
        report = {
            "date": today,
            "mode": "quick",
            "backup_bucket": BACKUP_BUCKET,
            "working_bucket": WORKING_BUCKET,
            "backup_objects": len(backup_objects),
            "working_objects": len(working_objects),
            "count_match": len(backup_objects) == len(working_objects),
            "result": "PASS" if len(backup_objects) == len(working_objects) else "CHECK",
        }
        verify_file = VERIFY_DIR / f"verify-{today}.json"
        verify_file.write_text(json.dumps(report, indent=2))
        print(f"\n  Quick check: backup={len(backup_objects)}, working={len(working_objects)}")
        print(f"  Result: {report['result']}")
        print(f"  Wrote: {verify_file.relative_to(REPO_ROOT)}")
        return

    # Step 3: Full verification
    print(f"\n[3/3] Comparing objects...")
    report = verify_buckets(backup_objects, working_objects, theme_filter=args.theme)

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    VERIFY_DIR.mkdir(parents=True, exist_ok=True)

    if args.theme:
        verify_file = VERIFY_DIR / f"verify-{today}-{args.theme}.json"
    else:
        verify_file = VERIFY_DIR / f"verify-{today}.json"

    full_report = {
        "date": today,
        "mode": "full",
        "theme": args.theme,
        "backup_bucket": BACKUP_BUCKET,
        "working_bucket": WORKING_BUCKET,
        "backup_total": len(backup_objects),
        "working_total": len(working_objects),
        **report,
        "generated_by": "scripts/b2_verify_sync.py",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
    }

    verify_file.write_text(json.dumps(full_report, indent=2), encoding="utf-8")

    # Print summary
    print(f"\n{'=' * 60}")
    print(f"  Files checked:      {report['files_checked']}")
    print(f"  Matches:            {report['matches']}")
    print(f"  SHA1 unknown:       {report['sha1_unknown']} (matched by size)")
    print(f"  Mismatches:         {report['mismatches']}")
    print(f"  Missing in working: {report['missing_in_working']}")
    print(f"  Extra in working:   {report['extra_in_working']}")
    print(f"  Result:             {report['result']}")
    print(f"\n  Wrote: {verify_file.relative_to(REPO_ROOT)}")
    print(f"{'=' * 60}")

    if report["mismatches"] > 0:
        print("\n  MISMATCH DETAILS:")
        for m in report["mismatch_details"][:10]:
            print(f"    {m['key']}")
        print("\n  WARNING: Mismatches detected! Working bucket may be corrupted.")
        print("  Run b2_bucket_copy.py --direction backup-to-working to restore.")

    # Log FSL
    summary = (
        f"Verification {report['result']}: "
        f"{report['matches']} matches, {report['mismatches']} mismatches, "
        f"{report['missing_in_working']} missing"
    )
    if args.theme:
        summary = f"[theme:{args.theme}] " + summary
    log_fsl_entry("B2 dual-bucket verification", summary)

    if report["result"] == "FAIL":
        sys.exit(1)


if __name__ == "__main__":
    main()
