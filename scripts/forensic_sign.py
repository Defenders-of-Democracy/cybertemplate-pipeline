#!/usr/bin/env python3
"""
forensic_sign.py — Sign forensic/ (and optionally rawdata/) before commit/push.

Run this:
  - Before every commit — capture "before" state (pre-commit hook uses prefix before-commit).
  - After every commit — capture "after" state (post-commit hook uses prefix after-commit). Compare before vs after to **prove it's the same file** (matching SHA-256) or to see exactly what changed; once pushed, the commit is viewable on GitHub.
  - Before and after moving or editing important items — run manually with a descriptive prefix.

Uses hash_tracker to create HMAC (+ optional PGP) snapshots in each target's
.hash_snapshots/ so the state is sealed before commit/push.

Usage:
  python scripts/forensic_sign.py [--pgp] [--rawdata] [--dry-run] [--prefix NAME]

  --pgp       Add OpenPGP signature (uses OPENPGP_KEY_ID or ~/.pgp_keys/key_config.json).
  --rawdata   Also snapshot rawdata/ (can be large).
  --dry-run   Print what would be signed, do not run hash_tracker.
  --prefix    Snapshot name prefix (default: prepush, or FORENSIC_SIGN_PREFIX env).
              Use before-commit / after-commit for before-vs-after commit comparison.

Finding hash_tracker (in order):
  1. scripts/hash_tracker.py (next to this script)
  2. HASH_TRACKER_PATH env
  3. ~/.claude/scripts/hash_tracker.py
  4. scripts/2d_hash_tracker.py (CyberOps-style name)
"""
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


def find_hash_tracker():
    script_dir = Path(__file__).resolve().parent
    repo_root = script_dir.parent
    candidates = [
        script_dir / "hash_tracker.py",
        os.environ.get("HASH_TRACKER_PATH", ""),
        str(Path.home() / ".claude" / "scripts" / "hash_tracker.py"),
        script_dir / "2d_hash_tracker.py",
    ]
    for c in candidates:
        if c and Path(c).exists():
            return Path(c)
    return None


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Sign forensic/ (and optionally rawdata/) before commit/push")
    parser.add_argument("--pgp", action="store_true", help="Add OpenPGP signature")
    parser.add_argument("--rawdata", action="store_true", help="Also snapshot rawdata/")
    parser.add_argument("--dry-run", action="store_true", help="Do not run hash_tracker")
    parser.add_argument("--prefix", default=os.environ.get("FORENSIC_SIGN_PREFIX", "prepush"),
                        help="Snapshot name prefix (default: prepush)")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    forensic_dir = repo_root / "forensic"
    rawdata_dir = repo_root / "rawdata"

    if not forensic_dir.is_dir():
        print("forensic/ not found; nothing to sign.", file=sys.stderr)
        sys.exit(0)

    # Write repo state into forensic/ so it is included in the snapshot (attests which commit/tree).
    repo_state_path = forensic_dir / "repo_state.json"
    try:
        rp = subprocess.run(
            ["git", "rev-parse", "HEAD", "HEAD^{tree}", "--abbrev=40"],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            timeout=5,
        )
        if rp.returncode == 0:
            lines = rp.stdout.strip().splitlines()
            commit_hash = lines[0].strip() if len(lines) > 0 else None
            tree_hash = lines[1].strip() if len(lines) > 1 else None
            branch_r = subprocess.run(
                ["git", "rev-parse", "--abbrev-ref", "HEAD"],
                cwd=str(repo_root),
                capture_output=True,
                text=True,
                timeout=5,
            )
            branch = branch_r.stdout.strip() if branch_r.returncode == 0 else None
            state = {
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                "commit": commit_hash,
                "tree": tree_hash,
                "branch": branch,
            }
            with open(repo_state_path, "w", encoding="utf-8") as f:
                json.dump(state, f, indent=2)
        elif repo_state_path.exists():
            os.remove(repo_state_path)
    except Exception:
        if repo_state_path.exists():
            try:
                os.remove(repo_state_path)
            except Exception:
                pass

    hash_tracker = find_hash_tracker()
    if not hash_tracker:
        print("ERROR: hash_tracker not found. Copy 2d_hash_tracker.py to scripts/hash_tracker.py or set HASH_TRACKER_PATH.",
              file=sys.stderr)
        sys.exit(1)

    now = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    snap_name = f"{args.prefix}-{now}"

    dirs_to_sign = [forensic_dir]
    if args.rawdata and rawdata_dir.is_dir():
        dirs_to_sign.append(rawdata_dir)

    env = os.environ.copy()
    if args.pgp:
        env.setdefault("USE_OPENPGP", "true")

    failed = 0
    for directory in dirs_to_sign:
        cmd = [sys.executable, str(hash_tracker), "snapshot", "--name", snap_name]
        if args.pgp:
            cmd.append("--pgp")
        if args.dry_run:
            print(f"  [DRY RUN] would sign: {directory.relative_to(repo_root)}")
            continue
        try:
            r = subprocess.run(cmd, cwd=str(directory), env=env, capture_output=True, text=True, timeout=120)
            if r.returncode != 0:
                print(f"  ERR {directory.name}: {r.stderr.strip()[:200]}", file=sys.stderr)
                failed += 1
            else:
                print(f"  OK  {directory.name}  -> .hash_snapshots/{snap_name}.json")
        except subprocess.TimeoutExpired:
            print(f"  ERR {directory.name}: timeout", file=sys.stderr)
            failed += 1
        except Exception as e:
            print(f"  ERR {directory.name}: {e}", file=sys.stderr)
            failed += 1

    if failed:
        sys.exit(1)
    if not args.dry_run and dirs_to_sign:
        print(f"Signed {len(dirs_to_sign)} dir(s) as {snap_name}")


if __name__ == "__main__":
    main()
