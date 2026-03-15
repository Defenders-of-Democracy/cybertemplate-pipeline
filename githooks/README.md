# Git hooks — before vs after commit

Hooks run `scripts/forensic_sign.py` so **forensic/** (and optionally rawdata) is snapshotted **before** and **after** each commit. Compare the two snapshots to **prove it's the same file** (matching SHA-256 hashes) or to see exactly what changed. Once you push, the commit is viewable on GitHub.

## Hooks

| Hook | Snapshot prefix | When |
|------|-----------------|------|
| **pre-commit** | `before-commit-*` | Right before the commit is recorded |
| **post-commit** | `after-commit-*` | Right after the commit is recorded |

Snapshots go to `forensic/.hash_snapshots/` (and `rawdata/.hash_snapshots/` if you use `--rawdata`). Use `hash_tracker compare` from the `forensic/` (or `rawdata/`) directory to compare a before-commit snapshot with an after-commit snapshot — matching hashes prove the same file; differences show exactly what changed.

## Enable hooks

From repo root (one-time):

```bash
git config core.hooksPath githooks
```

Requires Git Bash on Windows (or any sh). Hooks run from repo root.

## Skip once

- **Commit without signing:** `git commit --no-verify` (skips pre-commit; post-commit still runs after the commit).
- To skip post-commit you’d need to temporarily move or rename `githooks/post-commit`.

## Manual snapshot

Run anytime (e.g. before/after moving or editing important items):

```powershell
python scripts/forensic_sign.py --prefix my-checkpoint
```

Optional: `--pgp` for OpenPGP signature, `--rawdata` to also snapshot `rawdata/`.
