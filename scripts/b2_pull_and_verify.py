#!/usr/bin/env python3
"""
b2_pull_and_verify.py — One-command B2 sync + hash verification

Usage:
    python scripts/b2_pull_and_verify.py              # Sync all + verify
    python scripts/b2_pull_and_verify.py --verify-only # Just verify local files
    python scripts/b2_pull_and_verify.py --dry-run     # Show what would sync

This is the "easy button" for collaborators pulling data from B2.
It handles: sync, hash verification, and COC logging.

Prerequisites:
    pip install b2
    b2 authorize-account <keyID> <applicationKey>
"""
import argparse
import hashlib
import json
import os
import signal
import subprocess
import sys
import atexit
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PID_FILE = REPO_ROOT / "scripts" / ".b2_pull_and_verify.pid"
B2_MANIFEST = REPO_ROOT / "forensic" / "b2_manifest.json"
RAWDATA_MANIFEST = REPO_ROOT / "forensic" / "rawdata_manifest.json"
FSL_LOG = REPO_ROOT / "forensic" / "forensic-script-log.md"
DEFAULT_TIMEOUT = 600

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


def sha256_file(filepath):
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_against_manifest():
    """Verify local rawdata/ files against rawdata_manifest.json."""
    if not RAWDATA_MANIFEST.exists():
        print("WARNING: forensic/rawdata_manifest.json not found. Skipping verification.")
        return 0, 0, 0

    manifest = json.load(open(RAWDATA_MANIFEST))
    files = manifest.get("files", {})

    ok = fail = skip = 0
    for rel_path, meta in files.items():
        if shutdown:
            print("Shutting down...")
            break
        expected = meta.get("sha256")
        if not expected:
            skip += 1
            continue
        full_path = REPO_ROOT / rel_path
        if not full_path.is_file():
            skip += 1
            continue
        actual = sha256_file(str(full_path))
        if actual == expected:
            ok += 1
        else:
            fail += 1
            print(f"  MISMATCH: {rel_path}")
            print(f"    expected: {expected}")
            print(f"    actual:   {actual}")

    return ok, fail, skip


def verify_b2_manifest():
    """Verify files listed in b2_manifest.json (if sha256 populated)."""
    if not B2_MANIFEST.exists():
        return 0, 0, 0

    manifest = json.load(open(B2_MANIFEST))
    objects = manifest.get("objects", [])

    ok = fail = skip = 0
    for obj in objects:
        if shutdown:
            break
        expected = obj.get("sha256")
        local_path = obj.get("local_path")
        if not expected or not local_path:
            skip += 1
            continue
        full_path = REPO_ROOT / local_path
        if not full_path.is_file():
            skip += 1
            continue
        actual = sha256_file(str(full_path))
        if actual == expected:
            ok += 1
        else:
            fail += 1
            print(f"  MISMATCH: {local_path}")

    return ok, fail, skip


def log_fsl_entry(action, result_summary):
    """Append FSL entry to forensic-script-log.md."""
    if not FSL_LOG.exists():
        return

    # Find next FSL number
    content = FSL_LOG.read_text(encoding="utf-8")
    import re
    numbers = [int(m.group(1)) for m in re.finditer(r"FSL-(\d+)", content)]
    next_num = max(numbers) + 1 if numbers else 1

    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    entry = f"""
### FSL-{next_num:03d}: {action}
- **Date:** {now}
- **Script:** `scripts/b2_pull_and_verify.py`
- **Operator:** (collaborator)
- **Result:** {result_summary}
"""
    with open(FSL_LOG, "a", encoding="utf-8") as f:
        f.write(entry)
    print(f"Logged FSL-{next_num:03d} in forensic/forensic-script-log.md")


def main():
    parser = argparse.ArgumentParser(description="B2 sync + hash verification (easy button)")
    parser.add_argument("--verify-only", action="store_true",
                        help="Skip B2 sync, just verify local files")
    parser.add_argument("--dry-run", action="store_true",
                        help="Show what would be done without doing it")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT,
                        help=f"Timeout in seconds (default: {DEFAULT_TIMEOUT})")
    args = parser.parse_args()

    write_pid()

    print("=" * 60)
    print("B2 Pull & Verify — Chain of Custody")
    print("=" * 60)

    # Step 1: B2 sync (unless --verify-only)
    if not args.verify_only:
        print("\n[1/3] Syncing from B2 bucket...")
        if args.dry_run:
            print("  DRY RUN: would run 'b2 sync b2://your-backup-bucket/ rawdata/ --skipNewer'")
        else:
            try:
                result = subprocess.run(
                    ["b2", "sync", "b2://your-backup-bucket/", "rawdata/", "--skipNewer"],
                    cwd=str(REPO_ROOT),
                    capture_output=True, text=True,
                    timeout=args.timeout
                )
                if result.returncode == 0:
                    print("  B2 sync complete.")
                    if result.stdout.strip():
                        print(f"  {result.stdout.strip()}")
                else:
                    print(f"  B2 sync failed: {result.stderr.strip()}")
                    print("  Continuing with verification of existing files...")
            except FileNotFoundError:
                print("  WARNING: 'b2' CLI not found. Install: pip install b2")
                print("  Skipping sync, continuing with verification...")
            except subprocess.TimeoutExpired:
                print(f"  B2 sync timed out after {args.timeout}s")
    else:
        print("\n[1/3] Skipping B2 sync (--verify-only)")

    # Step 2: Verify hashes
    print("\n[2/3] Verifying file hashes against manifests...")

    if args.dry_run:
        print("  DRY RUN: would verify rawdata files against rawdata_manifest.json")
        print("  DRY RUN: would verify B2 objects against b2_manifest.json")
        ok, fail, skip = 0, 0, 0
    else:
        print("  Checking rawdata_manifest.json...")
        ok1, fail1, skip1 = verify_against_manifest()
        print(f"  rawdata: {ok1} verified, {fail1} FAILED, {skip1} skipped")

        print("  Checking b2_manifest.json...")
        ok2, fail2, skip2 = verify_b2_manifest()
        print(f"  b2: {ok2} verified, {fail2} FAILED, {skip2} skipped")

        ok = ok1 + ok2
        fail = fail1 + fail2
        skip = skip1 + skip2

    # Step 3: Log COC entry
    print("\n[3/3] Logging COC entry...")
    if args.dry_run:
        print("  DRY RUN: would log FSL entry")
    elif not args.verify_only:
        summary = f"{ok} files verified, {fail} mismatches, {skip} skipped"
        log_fsl_entry("B2 pull + hash verification", summary)

    # Summary
    print("\n" + "=" * 60)
    if fail > 0:
        print(f"WARNING: {fail} file(s) have hash mismatches!")
        print("DO NOT use mismatched files. Contact the researcher.")
        sys.exit(1)
    else:
        print(f"All clear. {ok} files verified, {skip} skipped.")
        print("Your local data matches the forensic manifests.")
    print("=" * 60)


if __name__ == "__main__":
    main()
