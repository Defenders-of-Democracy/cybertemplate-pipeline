# Forensic — Chain of Custody & Logs

This folder holds **forensic and audit artifacts only**. It is separate from `docs/` so these files are never mixed with general documentation or edited casually.

## Provenance layers (efficient custody without re-hashing the whole repo)

| Layer | What | How | When |
|-------|------|-----|------|
| **Evidence & logs** | This folder (`forensic/`) | `forensic_sign.py` → HMAC snapshot in `.hash_snapshots/` | Pre-commit + post-commit (hooks), or manual |
| **Repo state** | Git commit + tree | `repo_state.json` written into `forensic/` on each sign; then included in snapshot | Every sign (automatic) |
| **Scripts run (methods)** | Which scripts, which version | **Run manifest:** `scripts/forensic_run.py` appends script path + SHA-256 + timestamp + args to `run_manifest.json`. **Snapshot:** `forensic_run.py snapshot` writes `methods_snapshot.json` with all script hashes. FSL + `analysis-run-log.md` still used for narrative. | Record runs via `forensic_run.py record` or `run`; optional `snapshot` before pipelines; sign after |
| **rawdata** | Input data custody | Option A: `forensic_sign.py --rawdata` (full snapshot). Option B: `scripts/rawdata_manifest.py` → `rawdata_manifest.json` in forensic, then sign | Milestones only (e.g. after ingestion), not every commit |
| **Repo as a whole** | Full tree attestation | Git commit SHA (+ `repo_state.json` in snapshot) | Every commit; push to GitHub = public record |

So: you **don’t** hash the entire repo on every run. You sign **forensic/** (which includes `repo_state.json` = Git commit + tree). That gives you “this evidence + logs, at this repo state.” rawdata is optional and for milestones; full repo is attested by the commit you push.

## Contents

| File | Purpose |
|------|---------|
| `forensic-script-log.md` | Master audit trail of every script/transformation (FSL-NNN). Log here **before** execution. |
| `analysis-run-log.md` | Run registry and script inventory for analyses. |
| `repo_state.json` | Written on each sign: Git commit, tree, branch, timestamp. Proves which repo version the snapshot refers to. |
| `run_manifest.json` | Append-only log: each entry = script path, SHA-256 of script file, timestamp, optional args. Filled when scripts record runs via `scripts/forensic_run.py record` or `run`. |
| `methods_snapshot.json` | Optional; from `scripts/forensic_run.py snapshot`. All scripts in `scripts/` and their SHA-256 at one point in time. |
| `rawdata_manifest.json` | Optional; from `scripts/rawdata_manifest.py`. List of rawdata files with size + SHA-256 for milestone custody. |
| `worktree-archives/` | Forensic copies of worktrees used to complete data ingestion work; kept so you have a signed, hashed snapshot if questions come up later. |
| `restic-logs/` | Copy of each restic backup run log (progress and results); created automatically by `scripts/restic-backup.ps1`. |
| `.hash_snapshots/` | HMAC (+ optional PGP) snapshots of this folder (created by signing script). |
| `hash_snapshots_archive/` | Archived pre-ingestion hash snapshots from rawdata staging (see below). |

**Worktree archives** — The worktrees under `.claude/worktrees/` are used to complete the data ingestion work. `worktree-archives/` holds forensic copies (zip + manifest with SHA-256) so you have a signed, hashed snapshot if questions come up later. Archives exclude `rawdata/`. Create them from repo root with `python scripts/archive_worktrees.py` (optionally `--no-sign` or `--pgp`).

**Run manifest (methods)** — To prove "this script version was used": (1) **Append on run** — from a script call `record_run(__file__, args=sys.argv[1:])` (add repo root to `sys.path` and `from scripts.forensic_run import record_run`), or run `python scripts/forensic_run.py record scripts/foo.py [--args '["--x","y"]']`, or `python scripts/forensic_run.py run scripts/foo.py -- arg1 arg2` to run then record. (2) **Snapshot** — before a pipeline run `python scripts/forensic_run.py snapshot` to write `methods_snapshot.json` with every script in `scripts/` and its SHA-256. Then run `forensic_sign.py` so the manifest(s) are included in the signed snapshot.

**rawdata manifest (milestones)** — To record rawdata file list + hashes without full rawdata snapshot each time: run `python scripts/rawdata_manifest.py` (writes `forensic/rawdata_manifest.json`), then run `forensic_sign.py`. Use after ingestion or at milestones; then the signed snapshot includes the manifest.

## hash_snapshots_archive — Pre-ingestion staging record

`forensic/hash_snapshots_archive/` holds 23 hash snapshots created **before and during** raw evidence was staged for upload and ingestion. These snapshots were taken by `scripts/hash_tracker.py` on the local Windows machine as files were being organized, moved, and uploaded to Replit and cybertemplate, before any pipeline script touched them.

**What they prove:** The SHA-256 of each file recorded in a staging snapshot matches the SHA-256 in `forensic/rawdata_manifest.json`. This closes the gap between "file arrived on my computer" and "file entered the pipeline" — proving no substitution or modification happened during staging.

18 of the 23 snapshots carry a PGP signature (key `A68E9D4AB211EBE2`, ed25519). The signature timestamps predate ingestion commits, making them tamper-evident: the signed hash of a file cannot be backdated.

**Typical snapshot sequence for a dataset:**
1. `before_move` — snapshot taken before reorganizing files on disk
2. `before_upload` — snapshot taken before uploading to Replit or cybertemplate
3. `after_move` / `after_upload` — snapshot taken after, confirming no change during transfer

`_catalog.json` indexes all 23 snapshots with their SHA-256, PGP status, creation timestamp, and which directory was snapshotted. `forensic/genesis_manifest.json` references the catalog SHA-256 to anchor the entire archive to the genesis commit.

## Signing rules

- **Pre-commit and post-commit** — Hooks run automatically (`githooks/pre-commit`, `githooks/post-commit`). Enable with `git config core.hooksPath githooks`. Pre-commit captures a **before** snapshot; post-commit captures an **after** snapshot. Compare them to **prove it's the same file** (matching SHA-256) or to see exactly what changed. Once pushed, the commit is viewable on GitHub. See `githooks/README.md`.
- **Before and after important moves or edits** — For any important change (moving evidence, editing the script log, adding FSL entries), run a sign **before** the change and **after** the change so you have a before/after snapshot.

## Do not

- Move forensic files into `docs/` or mix with other docs.
- Edit `forensic-script-log.md` or `analysis-run-log.md` without re-running the sign script after the edit (so the new state is snapshotted).

## How to sign

From repo root:

```powershell
python scripts/forensic_sign.py
```

Optional: `--pgp` to add OpenPGP signature; `--rawdata` to also snapshot `rawdata/`. Hooks run the sign script automatically on pre-commit (before) and post-commit (after).
