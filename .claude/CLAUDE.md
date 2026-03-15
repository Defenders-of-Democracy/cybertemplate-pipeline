# Project — Agent Rules (Template)

Use this file as the main agent instructions when this folder is copied into your project as `.claude`. Customize the sections below for your topic; the pipeline and stack stay the same.

## Read First

- **ARCHITECTURE.md** (repo root) — canonical source: mission, current phase, investigation framework, stack, key files, run history.
- **docs/WORKFLOWS.md** — pipeline steps, script reference, reproducibility rules.

## Stack (do not change)

- **Frontend:** Vanilla HTML/CSS/JS, D3.js v7, Observable Plot v0.6 (CDN only, no build step)
- **Backend:** Python 3.12+ (UV) · `server.py` (5000) · `api_server.py` (8765)
- **Design tokens:** `assets/theme.css` — all colors here; never hardcode
- **Do not introduce:** webpack, vite, npm, rollup, or any build tooling

## Evidence Data (immutable)

- `evidence_manifest.json` — never hand-edit (built by `scripts/build_manifest.py`)
- `evidence-meta/*.json` — never hand-edit (built by `scripts/ingest_rawdata.py`)
- `archives/*.html` — never modify (captured web archives)
- **Chain of custody:** all new evidence → `rawdata/` → run `scripts/ingest_rawdata.py`

## Standard Pipeline

Every data source follows: **AUDIT → EXTRACT → TRANSFORM → DASHBOARD → REPORT → STAT → ADMIN → PUBLISH**. See `docs/WORKFLOWS.md`. Use `/data-ingest` or `/workflows` (skills in this folder) to run the pipeline with agents.

## Admin Coverage Rule

Every new feature must have corresponding admin panel management: new page → tab in `admin.html` + API in `api_server.py`; new data type → admin UI to view/edit/delete. Use the `admin-sync` subagent to verify after feature additions.

## Session Hygiene

- Reference files by path and line (e.g. `evidence-browser.html:45`), not pasted content
- Two or more independent tasks → run in parallel
- Five or more similar file operations → consider Batch API
- Commit with clear messages; do not force-push main

## Skills (this folder)

| Skill | Use For |
|-------|--------|
| `/data-ingest` | Full pipeline: ingest → clean → transform → stat → assess → curate |
| `/workflows` | Pipeline and script reference |
| `/stat` | Anti-p-hacking statistical analysis |
| `/vision-ingest` | Video/screenshots → structured JSON |
| `/token-optimizer` | Token usage and cost optimization |
| `/wsl` | WSL/Linux commands when on Windows |

## Agents

Custom agents live in `.claude/agents/`. For the full data-ingest agent set (evidence-curator, data-scientist, etc.), run the plugin installer once — see **README.md** in this folder.
