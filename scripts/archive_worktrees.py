#!/usr/bin/env python3
"""
archive_worktrees.py — Archive worktrees to forensic/worktree-archives/, hash, and sign.

Excludes: rawdata/, .git, .hash_snapshots, __pycache__, .venv, node_modules, and
other common non-source dirs so archives stay small and reproducible.

Usage (from repo root):
  python scripts/archive_worktrees.py [--no-sign] [--pgp]

  --no-sign   Create archives and manifest only; do not run forensic_sign on forensic/
  --pgp       Pass --pgp to forensic_sign for OpenPGP snapshot
"""
import hashlib
import os
import re
import subprocess
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path


# Paths (relative to each worktree root) to exclude from archives. Case-insensitive where applicable.
EXCLUDE_DIRS = {
    ".git",
    ".hash_snapshots",
    "__pycache__",
    ".venv",
    "venv",
    "node_modules",
    "rawdata",  # user requested: exclude raw data
}


def _should_include(relative_path: str) -> bool:
    parts = Path(relative_path).parts
    for part in parts:
        if part.lower() in {d.lower() for d in EXCLUDE_DIRS}:
            return False
    return True


def get_worktrees(repo_root: Path):
    """Return list of (worktree_path, branch) for each worktree, excluding main repo."""
    r = subprocess.run(
        ["git", "worktree", "list"],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        timeout=10,
    )
    if r.returncode != 0:
        raise SystemExit(f"git worktree list failed: {r.stderr.strip()}")
    worktrees = []
    main_path = repo_root.resolve()
    for line in r.stdout.strip().splitlines():
        line = line.strip()
        if not line:
            continue
        # Format: "PATH  COMMIT  [BRANCH]" or "PATH  COMMIT"
        parts = line.split()
        if len(parts) < 2:
            continue
        path = Path(parts[0].strip())
        if not path.is_absolute() and repo_root:
            path = (repo_root / path).resolve()
        if path == main_path:
            continue
        branch = parts[2] if len(parts) >= 3 else path.name
        worktrees.append((path, branch))
    return worktrees


def slug(s: str) -> str:
    """Branch name to safe filename slug (e.g. claude/bold-dijkstra -> bold-dijkstra)."""
    s = s.replace("\\", "/").split("/")[-1]
    return re.sub(r"[^\w\-]", "-", s).strip("-") or "worktree"


def archive_worktree(worktree_path: Path, dest_zip: Path) -> None:
    """Zip worktree directory, excluding EXCLUDE_DIRS and rawdata."""
    if not worktree_path.is_dir():
        raise FileNotFoundError(f"Worktree path not found: {worktree_path}")
    with zipfile.ZipFile(dest_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        for root, dirs, files in os.walk(worktree_path, topdown=True):
            # Don't descend into excluded dirs
            dirs[:] = [d for d in dirs if d.lower() not in {x.lower() for x in EXCLUDE_DIRS}]
            for f in files:
                full = Path(root) / f
                try:
                    rel = full.relative_to(worktree_path)
                except ValueError:
                    continue
                if not _should_include(str(rel)):
                    continue
                zf.write(full, str(rel))


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Archive worktrees to forensic/worktree-archives/, hash, sign")
    parser.add_argument("--no-sign", action="store_true", help="Do not run forensic_sign after archiving")
    parser.add_argument("--pgp", action="store_true", help="Add OpenPGP signature when signing")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    forensic = repo_root / "forensic"
    archives_base = forensic / "worktree-archives"
    if not forensic.is_dir():
        print("forensic/ not found.", file=sys.stderr)
        sys.exit(1)

    worktrees = get_worktrees(repo_root)
    if not worktrees:
        print("No additional worktrees to archive (only main repo present).")
        sys.exit(0)

    now = datetime.now(timezone.utc)
    run_id = now.strftime("%Y-%m-%d_%H%M%S")
    out_dir = archives_base / run_id
    out_dir.mkdir(parents=True, exist_ok=True)

    manifest_entries = []
    for worktree_path, branch in worktrees:
        if not worktree_path.is_dir():
            print(f"  SKIP (missing): {worktree_path}", file=sys.stderr)
            continue
        name_slug = slug(branch)
        zip_name = f"{name_slug}-{now.strftime('%Y%m%d')}.zip"
        dest_zip = out_dir / zip_name
        print(f"  Archiving: {worktree_path.name} -> {zip_name}")
        try:
            archive_worktree(worktree_path, dest_zip)
        except Exception as e:
            print(f"  ERR: {e}", file=sys.stderr)
            continue
        size = dest_zip.stat().st_size
        sha = sha256_file(dest_zip)
        manifest_entries.append({
            "archive": zip_name,
            "branch": branch,
            "worktree_path": str(worktree_path),
            "sha256": sha,
            "size_bytes": size,
        })
        print(f"    sha256: {sha[:32]}...  size: {size} bytes")

    manifest_path = out_dir / "manifest.json"
    manifest = {
        "created_utc": now.isoformat(),
        "run_id": run_id,
        "archives": manifest_entries,
    }
    with open(manifest_path, "w", encoding="utf-8") as f:
        import json
        json.dump(manifest, f, indent=2)
    print(f"  Manifest: {manifest_path}")

    if not args.no_sign:
        sign_script = repo_root / "scripts" / "forensic_sign.py"
        if not sign_script.exists():
            print("forensic_sign.py not found; skipping sign.", file=sys.stderr)
        else:
            cmd = [sys.executable, str(sign_script), "--prefix", f"worktree-archives-{run_id}"]
            if args.pgp:
                cmd.append("--pgp")
            r = subprocess.run(cmd, cwd=str(repo_root), timeout=120)
            if r.returncode != 0:
                print("forensic_sign failed.", file=sys.stderr)
                sys.exit(1)
            print("Forensic snapshot created (forensic/ signed).")

    print(f"Archives in: {out_dir}")


if __name__ == "__main__":
    main()
