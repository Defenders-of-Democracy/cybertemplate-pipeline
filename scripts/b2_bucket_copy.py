#!/usr/bin/env python3
"""
b2_bucket_copy.py — Copy backup bucket → working bucket + generate manifests

Architecture:
    your-backup-bucket (BACKUP)  — permanent archive, NEVER modified
    <working-bucket> (WORKING) — collaborator/CDN access, copied from backup

Usage:
    python scripts/b2_bucket_copy.py --working-bucket myproject-public   # Copy backup → working
    python scripts/b2_bucket_copy.py --working-bucket myproject-public --dry-run
    python scripts/b2_bucket_copy.py --working-bucket myproject-public --manifest-only
    python scripts/b2_bucket_copy.py --working-bucket myproject-public --timeout 3600

Output: forensic/b2_backup_manifest.json, forensic/b2_working_manifest.json
"""
import argparse
import hashlib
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
PID_FILE = REPO_ROOT / "scripts" / ".b2_bucket_copy.pid"
FSL_LOG = REPO_ROOT / "forensic" / "forensic-script-log.md"
BACKUP_MANIFEST = REPO_ROOT / "forensic" / "b2_backup_manifest.json"
WORKING_MANIFEST = REPO_ROOT / "forensic" / "b2_working_manifest.json"
VERIFY_DIR = REPO_ROOT / "forensic" / "b2_verify"
DEFAULT_TIMEOUT = 1800  # 30 minutes for large buckets

# Backup bucket is PERMANENT — read-only, never modified
BACKUP_BUCKET = "your-backup-bucket"
# Working bucket is set via --working-bucket flag (named after your report/domain)
WORKING_BUCKET = None  # Must be provided via CLI

# Theme classification rules: (theme_name, [patterns to match in key])
THEME_RULES = [
    ("china-treasury-certs", ["china", "treasury", "cert", "certificate"]),
    ("shodan-infrastructure", ["shodan", "scan"]),
    ("example-access", ["example", "example-access"]),
    ("prometheus-metrics", ["example-target", "prometheus", "threatassessment", "threat-assessment", "prisma"]),
    ("screen-recordings", [".mp4", ".mkv", ".webm", "recording", "screenrecording"]),
    ("bookmark-exports", ["bookmark", "bookmark"]),
    ("bgp-routing", ["bgp", "heritage", "routing"]),
    ("azure-gov", ["azure", ".gov", "azure-gov"]),
]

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


def classify_theme(key):
    """Classify a B2 object key into a theme based on path/filename patterns."""
    key_lower = key.lower()
    for theme, patterns in THEME_RULES:
        if any(p in key_lower for p in patterns):
            return theme
    return "other"


def classify_category(key):
    """Classify object into a broad category based on extension/path."""
    key_lower = key.lower()
    if any(key_lower.endswith(ext) for ext in [".mp4", ".mkv", ".webm", ".avi"]):
        return "video_evidence"
    if any(key_lower.endswith(ext) for ext in [".xlsx", ".xls", ".csv"]):
        return "tabular_data"
    if any(key_lower.endswith(ext) for ext in [".pdf"]):
        return "document"
    if any(key_lower.endswith(ext) for ext in [".json", ".jsonl"]):
        return "structured_data"
    if any(key_lower.endswith(ext) for ext in [".html", ".mhtml"]):
        return "web_archive"
    if any(key_lower.endswith(ext) for ext in [".png", ".jpg", ".jpeg", ".gif", ".svg"]):
        return "image"
    if any(key_lower.endswith(ext) for ext in [".zip", ".tar", ".gz", ".7z", ".rar"]):
        return "archive"
    return "other"


def b2_list_bucket(bucket_name, timeout=120):
    """List all objects in a B2 bucket using the CLI. Returns list of dicts."""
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
                obj = json.loads(line)
                objects.append(obj)
            except json.JSONDecodeError:
                continue
        return objects
    except FileNotFoundError:
        print("ERROR: 'b2' CLI not found. Install: pip install b2")
        sys.exit(1)
    except subprocess.TimeoutExpired:
        print(f"ERROR: Listing {bucket_name} timed out after {timeout}s")
        return None


def b2_copy_file(src_bucket, dst_bucket, file_name, file_id=None):
    """Server-side copy of a single file between B2 buckets."""
    cmd = ["b2", "copy-file-by-name", src_bucket, dst_bucket, file_name, file_name]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        return result.returncode == 0, result.stderr.strip()
    except subprocess.TimeoutExpired:
        return False, "timeout"


def build_backup_manifest(objects):
    """Build the backup bucket manifest (ground truth)."""
    now = datetime.now(timezone.utc).isoformat()
    entries = []
    theme_counts = {}

    for obj in objects:
        key = obj.get("fileName", "")
        size = obj.get("contentLength", obj.get("size", 0))
        content_sha1 = obj.get("contentSha1", None)
        upload_ts = obj.get("uploadTimestamp", 0)
        upload_utc = datetime.fromtimestamp(upload_ts / 1000, tz=timezone.utc).isoformat() if upload_ts else None

        theme = classify_theme(key)
        category = classify_category(key)
        theme_counts[theme] = theme_counts.get(theme, 0) + 1

        entries.append({
            "key": key,
            "sha256": None,  # Populated during verification pass
            "content_sha1": content_sha1,
            "size_bytes": size,
            "uploaded_utc": upload_utc,
            "category": category,
            "theme": theme,
        })

    manifest = {
        "schema_version": "2.0",
        "manifest_type": "b2_backup_ground_truth",
        "bucket": BACKUP_BUCKET,
        "description": "PERMANENT archive — write-once, never modified. SHA-256 values are ground truth for all COC verification.",
        "generated_at_utc": now,
        "generated_by": "scripts/b2_bucket_copy.py",
        "total_objects": len(entries),
        "total_size_bytes": sum(e["size_bytes"] for e in entries),
        "theme_summary": theme_counts,
        "objects": entries,
    }
    return manifest


def build_working_manifest(backup_manifest, working_objects):
    """Build the working bucket manifest with provenance links to backup."""
    now = datetime.now(timezone.utc).isoformat()

    # Build lookup from backup
    backup_lookup = {}
    for obj in backup_manifest.get("objects", []):
        backup_lookup[obj["key"]] = obj

    entries = []
    for obj in working_objects:
        key = obj.get("fileName", "")
        size = obj.get("contentLength", obj.get("size", 0))
        content_sha1 = obj.get("contentSha1", None)

        backup_entry = backup_lookup.get(key, {})
        sha1_match = (content_sha1 == backup_entry.get("content_sha1")) if content_sha1 and backup_entry.get("content_sha1") else None

        entries.append({
            "key": key,
            "size_bytes": size,
            "content_sha1": content_sha1,
            "backup_key": key,
            "backup_sha256": backup_entry.get("sha256"),
            "backup_sha1_match": sha1_match,
            "last_verified_utc": now,
            "category": backup_entry.get("category", classify_category(key)),
            "theme": backup_entry.get("theme", classify_theme(key)),
            "sync_log": [
                {
                    "action": "server_side_copy",
                    "from_bucket": BACKUP_BUCKET if backup_entry else "original_upload",
                    "to_bucket": WORKING_BUCKET,
                    "timestamp_utc": now,
                    "operator": "b2_bucket_copy.py",
                    "sha1_verified": sha1_match,
                }
            ],
        })

    manifest = {
        "schema_version": "2.0",
        "manifest_type": "b2_working_with_provenance",
        "bucket": WORKING_BUCKET,
        "backup_bucket": BACKUP_BUCKET,
        "description": "Working bucket — collaborators pull from here. Every file links back to backup SHA for provenance.",
        "generated_at_utc": now,
        "generated_by": "scripts/b2_bucket_copy.py",
        "total_objects": len(entries),
        "total_size_bytes": sum(e["size_bytes"] for e in entries),
        "objects": entries,
    }
    return manifest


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
- **Script:** `scripts/b2_bucket_copy.py`
- **Operator:** researcher
- **Backup bucket:** `{BACKUP_BUCKET}`
- **Working bucket:** `{WORKING_BUCKET}`
- **Result:** {result_summary}
"""
    with open(FSL_LOG, "a", encoding="utf-8") as f:
        f.write(entry)
    print(f"Logged FSL-{next_num:03d}")


def main():
    global WORKING_BUCKET

    parser = argparse.ArgumentParser(description="B2 backup→working copy + manifest generation")
    parser.add_argument("--working-bucket", type=str, required=True,
                        help="Name of the working/public bucket (e.g., your-working-bucket)")
    parser.add_argument("--dry-run", action="store_true",
                        help="List objects and show plan without copying")
    parser.add_argument("--manifest-only", action="store_true",
                        help="Just regenerate manifests from existing bucket contents")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT,
                        help=f"Timeout in seconds (default: {DEFAULT_TIMEOUT})")
    args = parser.parse_args()

    WORKING_BUCKET = args.working_bucket

    write_pid()

    print("=" * 60)
    print("B2 Backup → Working Copy + Manifest Generation")
    print(f"  Backup (READ-ONLY): {BACKUP_BUCKET}")
    print(f"  Working (target):   {WORKING_BUCKET}")
    print("=" * 60)

    src_bucket = BACKUP_BUCKET
    dst_bucket = WORKING_BUCKET

    # Step 1: List backup bucket (source of truth)
    print(f"\n[1/4] Listing backup bucket: {src_bucket}")
    src_objects = b2_list_bucket(src_bucket, timeout=args.timeout)
    if src_objects is None:
        print("FATAL: Could not list backup bucket. Check credentials.")
        sys.exit(1)
    print(f"  Found {len(src_objects)} objects in {src_bucket}")

    # Step 2: List destination bucket (to skip existing)
    print(f"\n[2/4] Listing destination bucket: {dst_bucket}")
    dst_objects = b2_list_bucket(dst_bucket, timeout=args.timeout)
    if dst_objects is None:
        dst_objects = []
        print("  Destination bucket empty or not yet created.")
    else:
        print(f"  Found {len(dst_objects)} objects in {dst_bucket}")

    dst_keys = {obj.get("fileName", "") for obj in dst_objects}
    to_copy = [obj for obj in src_objects if obj.get("fileName", "") not in dst_keys]
    print(f"  Need to copy: {len(to_copy)} objects ({len(src_objects) - len(to_copy)} already exist)")

    if args.dry_run:
        print("\n  DRY RUN — would copy:")
        for obj in to_copy[:20]:
            size_mb = obj.get("contentLength", obj.get("size", 0)) / 1024 / 1024
            print(f"    {obj.get('fileName', '?')} ({size_mb:.1f} MB)")
        if len(to_copy) > 20:
            print(f"    ... and {len(to_copy) - 20} more")
        print(f"\n  Total: {len(to_copy)} objects to copy")
        return

    # Step 3: Copy files (server-side, no download needed)
    if not args.manifest_only and to_copy:
        print(f"\n[3/4] Server-side copying {len(to_copy)} objects: {src_bucket} -> {dst_bucket}")
        copied = 0
        errors = []
        for i, obj in enumerate(to_copy):
            if shutdown:
                print("Shutting down gracefully...")
                break
            key = obj.get("fileName", "")
            ok, err = b2_copy_file(src_bucket, dst_bucket, key)
            if ok:
                copied += 1
            else:
                errors.append((key, err))
            if (i + 1) % 50 == 0:
                print(f"  Progress: {i + 1}/{len(to_copy)} ({copied} copied, {len(errors)} errors)")

        print(f"  Copy complete: {copied} copied, {len(errors)} errors")
        if errors:
            print("  Errors:")
            for key, err in errors[:10]:
                print(f"    {key}: {err}")

        # Re-list destination for accurate manifest
        print("  Re-listing destination bucket for manifest...")
        dst_objects = b2_list_bucket(dst_bucket, timeout=args.timeout) or dst_objects
    else:
        print("\n[3/4] Skipping copy (--manifest-only or nothing to copy)")

    # Step 4: Generate manifests
    print("\n[4/4] Generating manifests...")

    backup_objects = src_objects
    working_objects = dst_objects

    # If manifest_only, list both buckets fresh
    if args.manifest_only:
        print("  Listing both buckets for manifests...")
        backup_objects = b2_list_bucket(BACKUP_BUCKET, timeout=args.timeout) or []
        working_objects = b2_list_bucket(WORKING_BUCKET, timeout=args.timeout) or []

    backup_manifest = build_backup_manifest(backup_objects)
    BACKUP_MANIFEST.write_text(json.dumps(backup_manifest, indent=2), encoding="utf-8")
    print(f"  Wrote {BACKUP_MANIFEST.relative_to(REPO_ROOT)} ({backup_manifest['total_objects']} objects)")

    working_manifest = build_working_manifest(backup_manifest, working_objects)
    WORKING_MANIFEST.write_text(json.dumps(working_manifest, indent=2), encoding="utf-8")
    print(f"  Wrote {WORKING_MANIFEST.relative_to(REPO_ROOT)} ({working_manifest['total_objects']} objects)")

    # Generate initial verification
    VERIFY_DIR.mkdir(parents=True, exist_ok=True)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    verify_file = VERIFY_DIR / f"verify-{today}.json"
    verify_data = {
        "date": today,
        "backup_bucket": BACKUP_BUCKET,
        "working_bucket": WORKING_BUCKET,
        "backup_objects": backup_manifest["total_objects"],
        "working_objects": working_manifest["total_objects"],
        "files_checked": min(backup_manifest["total_objects"], working_manifest["total_objects"]),
        "sha1_matches": sum(1 for o in working_manifest["objects"] if o.get("backup_sha1_match") is True),
        "sha1_unknown": sum(1 for o in working_manifest["objects"] if o.get("backup_sha1_match") is None),
        "mismatches": sum(1 for o in working_manifest["objects"] if o.get("backup_sha1_match") is False),
        "result": "PASS" if not any(o.get("backup_sha1_match") is False for o in working_manifest["objects"]) else "FAIL",
        "generated_by": "scripts/b2_bucket_copy.py",
    }
    verify_file.write_text(json.dumps(verify_data, indent=2), encoding="utf-8")
    print(f"  Wrote {verify_file.relative_to(REPO_ROOT)}")

    # Generate per-theme manifests
    themes = {}
    for obj in backup_manifest["objects"]:
        theme = obj["theme"]
        if theme not in themes:
            themes[theme] = []
        themes[theme].append(obj)

    for theme, items in themes.items():
        theme_file = VERIFY_DIR / f"theme-{theme}.json"
        theme_data = {
            "theme": theme,
            "total_files": len(items),
            "total_size_bytes": sum(i["size_bytes"] for i in items),
            "categories": {},
            "files": [i["key"] for i in items],
        }
        for item in items:
            cat = item["category"]
            theme_data["categories"][cat] = theme_data["categories"].get(cat, 0) + 1
        theme_file.write_text(json.dumps(theme_data, indent=2), encoding="utf-8")
    print(f"  Wrote {len(themes)} theme manifests in forensic/b2_verify/")

    # Log FSL entry
    summary = (
        f"Dual-bucket setup complete. "
        f"Backup: {backup_manifest['total_objects']} objects in {BACKUP_BUCKET}. "
        f"Working: {working_manifest['total_objects']} objects in {WORKING_BUCKET}. "
        f"Verification: {verify_data['result']}"
    )
    log_fsl_entry("B2 dual-bucket setup + manifest generation", summary)

    print("\n" + "=" * 60)
    print(f"Backup manifest:  forensic/b2_backup_manifest.json  ({backup_manifest['total_objects']} objects)")
    print(f"Working manifest: forensic/b2_working_manifest.json ({working_manifest['total_objects']} objects)")
    print(f"Verification:     forensic/b2_verify/verify-{today}.json ({verify_data['result']})")
    print(f"Theme manifests:  forensic/b2_verify/theme-*.json ({len(themes)} themes)")
    print("=" * 60)


if __name__ == "__main__":
    main()
