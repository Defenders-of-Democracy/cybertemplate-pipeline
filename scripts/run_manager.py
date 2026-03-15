#!/usr/bin/env python3
"""
Run Manager — Creates, queries, and advances pipeline run IDs.

Every pipeline execution gets a sequential RUN-NNN identifier that links:
  - Git commit hash (exact code version)
  - Input file SHA-256 hashes (exact data version)
  - Output file list (what was produced)
  - Phase log (what steps ran)
  - Environment info (Python version, platform, model)

Usage:
  python run_manager.py new "Title of this run"       # Create RUN-004, print ID
  python run_manager.py status                         # Show all runs
  python run_manager.py status RUN-002                 # Show specific run
  python run_manager.py add-output RUN-004 file.json   # Register output file
  python run_manager.py add-phase RUN-004 CLEAN        # Register completed phase
  python run_manager.py close RUN-004                  # Mark run as COMPLETE
  python run_manager.py current                        # Show latest open run
"""

import json
import sys
import hashlib
import subprocess
from pathlib import Path
from datetime import datetime, timezone

AUDIT_DIR = Path(__file__).parent / "audit_results"
RUNS_DIR = AUDIT_DIR / "runs"
INDEX_FILE = RUNS_DIR / "index.json"


def load_index():
    if INDEX_FILE.exists():
        return json.loads(INDEX_FILE.read_text(encoding="utf-8"))
    return {"schema_version": "1.0", "next_run_id": 1, "runs": []}


def save_index(index):
    INDEX_FILE.write_text(json.dumps(index, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def load_manifest(run_id):
    path = RUNS_DIR / f"{run_id}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return None


def save_manifest(manifest):
    path = RUNS_DIR / f"{manifest['run_id']}.json"
    path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def get_git_commit(short=False):
    """Return full 40-char SHA (or short 7-char if short=True)."""
    try:
        flag = "--short" if short else "HEAD"
        args = ["git", "rev-parse", "--short", "HEAD"] if short else ["git", "rev-parse", "HEAD"]
        result = subprocess.run(
            args,
            capture_output=True, text=True, cwd=AUDIT_DIR.parent.parent
        )
        return result.stdout.strip() if result.returncode == 0 else "unknown"
    except FileNotFoundError:
        return "unknown"


def git_tag(tag_name, message, cwd=None):
    """Create an annotated git tag. Returns True on success."""
    try:
        result = subprocess.run(
            ["git", "tag", tag_name, "-m", message],
            capture_output=True, text=True, cwd=cwd or AUDIT_DIR.parent.parent
        )
        if result.returncode != 0 and "already exists" not in result.stderr:
            print(f"  git tag warning: {result.stderr.strip()}", flush=True)
            return False
        return True
    except FileNotFoundError:
        return False


def sha256_manifest(path):
    """Return SHA-256 of a file if it exists, else None."""
    p = Path(path)
    if not p.exists():
        return None
    h = __import__("hashlib").sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def get_git_branch():
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            capture_output=True, text=True, cwd=AUDIT_DIR.parent.parent
        )
        return result.stdout.strip() if result.returncode == 0 else "unknown"
    except FileNotFoundError:
        return "unknown"


def sha256_file(filepath):
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def cmd_new(title):
    """Create a new run, return its ID."""
    index = load_index()
    run_num = index["next_run_id"]
    run_id = f"RUN-{run_num:03d}"
    now = datetime.now(timezone.utc).isoformat()

    git_commit_full = get_git_commit(short=False)
    git_commit_short = get_git_commit(short=True)

    # Hash manifest files at run open time for COC reference
    repo_root = AUDIT_DIR.parent.parent
    rawdata_sha = sha256_manifest(repo_root / "forensic" / "rawdata_manifest.json")
    b2_sha = sha256_manifest(repo_root / "forensic" / "b2_manifest.json")

    manifest = {
        "run_id": run_id,
        "title": title,
        "started": now,
        "completed": None,
        "git_commit": git_commit_full,
        "git_commit_short": git_commit_short,
        "git_branch": get_git_branch(),
        "git_tag": f"run/{run_id}",
        "environment": {
            "python": sys.version.split()[0],
            "platform": sys.platform,
        },
        "manifest_hashes_at_open": {
            "rawdata_manifest_sha256": rawdata_sha,
            "b2_manifest_sha256": b2_sha,
        },
        "phases": [],
        "inputs": [],
        "outputs": [],
        "notes": "",
    }
    save_manifest(manifest)

    index["runs"].append({
        "run_id": run_id,
        "title": title,
        "started": now,
        "completed": None,
        "git_commit": git_commit_full,
        "phases": [],
        "status": "RUNNING",
        "manifest": f"{run_id}.json",
    })
    index["next_run_id"] = run_num + 1
    save_index(index)

    # Create git tag for this run
    tagged = git_tag(f"run/{run_id}", f"Pipeline {run_id}: {title} [opened]")
    if tagged:
        print(f"{run_id} (tagged run/{run_id})")
    else:
        print(f"{run_id}")
    return run_id


def cmd_status(run_id=None):
    """Show run status."""
    index = load_index()

    if run_id:
        manifest = load_manifest(run_id)
        if not manifest:
            print(f"Run {run_id} not found")
            sys.exit(1)
        print(json.dumps(manifest, indent=2))
    else:
        print(f"{'RUN':<10} {'STATUS':<10} {'PHASES':<6} {'STARTED':<20} {'TITLE'}")
        print("-" * 80)
        for r in index["runs"]:
            phases = len(r.get("phases", []))
            started = r["started"][:19] if r.get("started") else "?"
            print(f"{r['run_id']:<10} {r['status']:<10} {phases:<6} {started:<20} {r['title']}")


def cmd_add_input(run_id, filepath, label=None):
    """Register an input file with its SHA-256."""
    manifest = load_manifest(run_id)
    if not manifest:
        print(f"Run {run_id} not found")
        sys.exit(1)

    p = Path(filepath)
    if not p.exists():
        print(f"File not found: {filepath}")
        sys.exit(1)

    entry = {
        "file": str(p),
        "sha256": sha256_file(p),
        "size_bytes": p.stat().st_size,
        "label": label or p.name,
    }
    manifest["inputs"].append(entry)
    save_manifest(manifest)
    print(f"Added input: {p.name} ({entry['sha256'][:12]}...)")


def cmd_add_output(run_id, filepath, phase=None, description=None):
    """Register an output file."""
    manifest = load_manifest(run_id)
    if not manifest:
        print(f"Run {run_id} not found")
        sys.exit(1)

    p = Path(filepath)
    entry = {
        "file": str(p),
        "phase": phase or "UNKNOWN",
        "description": description or p.name,
    }
    if p.exists():
        entry["sha256"] = sha256_file(p)
        entry["size_bytes"] = p.stat().st_size

    manifest["outputs"].append(entry)
    save_manifest(manifest)
    print(f"Added output: {p.name}")


def cmd_add_phase(run_id, phase_name, agent="unknown"):
    """Register a completed phase."""
    manifest = load_manifest(run_id)
    if not manifest:
        print(f"Run {run_id} not found")
        sys.exit(1)

    now = datetime.now(timezone.utc).isoformat()
    manifest["phases"].append({
        "phase": phase_name,
        "status": "COMPLETE",
        "timestamp": now,
        "agent": agent,
    })
    save_manifest(manifest)

    # Update index
    index = load_index()
    for r in index["runs"]:
        if r["run_id"] == run_id:
            r["phases"].append(phase_name)
            break
    save_index(index)

    print(f"{run_id}: phase {phase_name} COMPLETE")


def cmd_close(run_id):
    """Mark a run as COMPLETE."""
    manifest = load_manifest(run_id)
    if not manifest:
        print(f"Run {run_id} not found")
        sys.exit(1)

    now = datetime.now(timezone.utc).isoformat()
    git_commit_full = get_git_commit(short=False)
    git_commit_short = get_git_commit(short=True)

    manifest["completed"] = now
    manifest["git_commit_closed"] = git_commit_full
    manifest["git_commit_closed_short"] = git_commit_short
    # Keep opening commit; add closing commit
    if "git_commit" not in manifest:
        manifest["git_commit"] = git_commit_full

    # Record tooling snapshot at close
    repo_root = AUDIT_DIR.parent.parent
    rawdata_sha = sha256_manifest(repo_root / "forensic" / "rawdata_manifest.json")
    b2_sha = sha256_manifest(repo_root / "forensic" / "b2_manifest.json")
    manifest.setdefault("manifest_hashes_at_close", {})
    manifest["manifest_hashes_at_close"]["rawdata_manifest_sha256"] = rawdata_sha
    manifest["manifest_hashes_at_close"]["b2_manifest_sha256"] = b2_sha

    save_manifest(manifest)

    index = load_index()
    for r in index["runs"]:
        if r["run_id"] == run_id:
            r["status"] = "COMPLETE"
            r["completed"] = now
            r["git_commit_closed"] = git_commit_full
            break
    save_index(index)

    # Update tag to closing commit
    phases_str = "+".join(p["phase"] if isinstance(p, dict) else str(p) for p in manifest.get("phases", []))
    tag_msg = f"Pipeline {run_id}: {manifest.get('title', '')} [closed at {now[:10]}]"
    if phases_str:
        tag_msg = f"Pipeline {run_id}: {phases_str} [closed at {now[:10]}]"
    # Force-update the tag to closing commit
    try:
        subprocess.run(
            ["git", "tag", "-f", f"run/{run_id}", git_commit_full, "-m", tag_msg],
            capture_output=True, cwd=AUDIT_DIR.parent.parent
        )
    except FileNotFoundError:
        pass

    print(f"{run_id}: CLOSED at {now} (commit {git_commit_short})")


def cmd_current():
    """Show the latest open (RUNNING) run."""
    index = load_index()
    for r in reversed(index["runs"]):
        if r["status"] == "RUNNING":
            print(r["run_id"])
            return
    print("No open runs")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(0)

    cmd = sys.argv[1]

    if cmd == "new":
        title = sys.argv[2] if len(sys.argv) > 2 else "Untitled run"
        cmd_new(title)
    elif cmd == "status":
        run_id = sys.argv[2] if len(sys.argv) > 2 else None
        cmd_status(run_id)
    elif cmd == "add-input":
        if len(sys.argv) < 4:
            print("Usage: run_manager.py add-input RUN-NNN filepath [label]")
            sys.exit(1)
        label = sys.argv[4] if len(sys.argv) > 4 else None
        cmd_add_input(sys.argv[2], sys.argv[3], label)
    elif cmd == "add-output":
        if len(sys.argv) < 4:
            print("Usage: run_manager.py add-output RUN-NNN filepath [phase] [description]")
            sys.exit(1)
        phase = sys.argv[4] if len(sys.argv) > 4 else None
        desc = sys.argv[5] if len(sys.argv) > 5 else None
        cmd_add_output(sys.argv[2], sys.argv[3], phase, desc)
    elif cmd == "add-phase":
        if len(sys.argv) < 4:
            print("Usage: run_manager.py add-phase RUN-NNN PHASE_NAME [agent]")
            sys.exit(1)
        agent = sys.argv[4] if len(sys.argv) > 4 else "unknown"
        cmd_add_phase(sys.argv[2], sys.argv[3], agent)
    elif cmd == "close":
        if len(sys.argv) < 3:
            print("Usage: run_manager.py close RUN-NNN")
            sys.exit(1)
        cmd_close(sys.argv[2])
    elif cmd == "current":
        cmd_current()
    else:
        print(f"Unknown command: {cmd}")
        print(__doc__)
        sys.exit(1)


if __name__ == "__main__":
    main()
