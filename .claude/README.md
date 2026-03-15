# Example `.claude` — Start Here in a Few Clicks

This folder is a **ready-to-use `.claude` template** for the CyberTemplate pipeline. Copy it into your project (or clone the repo and rename) so Claude Code has project memory, skills, and agent instructions from day one.

## Quick start (3 steps)

1. **Copy this folder into your project as `.claude`**
   - From repo root: copy `example-dot-claude` → your project’s `.claude` (or merge contents into an existing `.claude`).
   - Ensure at least `CLAUDE.md`, `skills/`, and this README are present.

2. **Point Claude at the repo**
   - Open your project (the repo that contains `ARCHITECTURE.md`, `rawdata/`, `scripts/`, `docs/WORKFLOWS.md`) in Claude Code so it can read those files.

3. **Run the pipeline**
   - In Claude Code, say **`/data-ingest`** or **`/workflows`** to use the ingestion pipeline and script reference.

That’s it. No plugin install required for the **skill-only** path.

---

## Two ways to use data-ingest

| Option | What you get | How |
|--------|----------------|-----|
| **Skill only (this folder)** | `/data-ingest`, `/workflows`, `/stat`, `/vision-ingest`, `/token-optimizer`, `/wsl` | Already in `skills/`. Copy this folder to `.claude` and go. |
| **Full plugin** | Same skills + all agent definitions (evidence-curator, data-scientist, data-engineer, etc.) installed under `~/.claude` | From repo root run: `.\data-ingest-claude-plugin\install.ps1` (Windows) or `./data-ingest-claude-plugin/install.sh` (macOS/Linux). |

- **Skill only:** Minimal. Best if you already have agents or want to rely on Cursor/Custom subagent types.
- **Full plugin:** One-click install of skills + agents for Claude Code/Desktop. Use if you want the full 8-agent pipeline without configuring agents yourself.

Both use the **same pipeline logic**; the plugin just adds the agent roster. See `docs/DATA-INGEST-CLAUDE-CLI-CONVERSION-CHANGELOG.md` for details.

---

## What’s in this folder

| Path | Purpose |
|------|--------|
| **CLAUDE.md** | Main agent instructions (stack, evidence rules, pipeline). Customize for your topic. |
| **README.md** | This file — how to use the template. |
| **GETTING-STARTED.md** | Short checklist and links for first run. |
| **skills/** | data-ingest, workflows, stat, vision-ingest, token-optimizer, wsl. |
| **agents/** | README + optional copies of plugin agents; for full set run plugin installer. |
| **TOKEN-OPTIMIZATION/** | Extra token-optimization material and scripts. |
| **reference/** | Optional reading (sprint plans, subagent notes, examples). |
| **0-ObsidianCyberOps/** | Sample Obsidian vault (optional reference). |
| **data-ingestion-pipeline-plugin/** | Legacy plugin bundle; prefer `../data-ingest-claude-plugin` for install. |

---

## Repo layout (expected)

The pipeline assumes this structure (see `ARCHITECTURE.md` and `docs/WORKFLOWS.md`):

- **rawdata/** — Drop new evidence here; never hand-edit `evidence-meta/` or `evidence_manifest.json`.
- **scripts/** — All extraction and pipeline scripts; outputs under `scripts/audit_results/`.
- **docs/WORKFLOWS.md** — Canonical pipeline and script reference.
- **project_config.json** — Site meta and hypothesis/framework config (customize per topic).

To use this template on **another topic**, keep the pipeline and scripts; replace `project_config.json`, `rawdata/` contents, and any topic-specific docs (e.g. glossary). See **docs/APPLY-TO-OTHER-TOPICS.md** in the repo for a checklist.
