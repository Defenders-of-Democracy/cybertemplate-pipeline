# Applying CyberTemplate to Other Topics

This doc assesses how **self-contained** the repo is and what to **replace or add** when reusing it for a different investigation or topic. **No topic content is changed here** — only a checklist so the next person can adapt the repo in a few steps.

---

## What Is Already Topic-Agnostic (Keep As-Is)

These work for any investigation or data-heavy project:

| Area | What | Notes |
|------|------|--------|
| **Pipeline** | AUDIT → EXTRACT → TRANSFORM → DASHBOARD → REPORT → STAT → ADMIN → PUBLISH | Same sequence for every data source. See `docs/WORKFLOWS.md`. |
| **Scripts** | `scripts/` (ingest_rawdata.py, build_manifest.py, api_server.py, normalize_csv.py, run_manager.py, etc.) | Paths and config drive behavior; logic is generic. |
| **Output layout** | `scripts/audit_results/`, RUN-NNN manifests, naming convention | Reproducibility and run tracking are generic. |
| **Stack** | Vanilla frontend, Python server, PostgreSQL, design tokens in `assets/theme.css` | No topic-specific deps. |
| **.claude template** | `example-dot-claude/` (CLAUDE.md, skills/, agents/) | Copy to `.claude`; customize CLAUDE.md for your mission. |
| **Data-ingest** | Skill + plugin: `/data-ingest`, `/workflows`, `/stat`, `/vision-ingest` | Same pipeline; point at your `rawdata/` and scripts. |
| **ARCHITECTURE.md** | Structure: Mission, Current Phase, Framework, Stack, Key Files, Pipeline, Decisions, Doc Map | Keep sections; replace mission/framework/phase text. |
| **Evidence rules** | Chain of custody: rawdata → ingest scripts → evidence-meta → manifest; no hand-editing | Universal. |
| **Admin rule** | Every feature → admin panel coverage | Universal. |

---

## What To Replace Per Topic

| Item | Purpose | What to do |
|------|---------|------------|
| **project_config.json** | Site title, hypotheses (H1–H5), sectors, nav links, key_metrics, timeline_tracks | Replace with your investigation’s title, hypotheses, sectors, and nav. Structure (hypotheses, sectors, nav_links) stays. |
| **rawdata/** | Source evidence (CSVs, XLSX, JSON, HTML, etc.) | Clear or replace with your own data; keep folder and run ingest scripts. |
| **docs/Glossary.md** | Investigation terminology | Replace with your topic’s terms and definitions. |
| **docs/Index.md** | Evidence-to-hypothesis mapping | Replace with your evidence and hypothesis IDs. |
| **docs/gaps.md** | Evidence gap analysis | Replace with your gaps and priorities. |
| **ARCHITECTURE.md** (narrative) | Mission, current phase, hypothesis names, run history | Rewrite mission and phase; keep structure and pipeline diagrams. |
| **CLAUDE.md** (in .claude) | Agent rules, stack, evidence, optional Guardian Network | Copy from `example-dot-claude/CLAUDE.md` and tailor to your project; remove or shorten guardian-net if not used. |
| **Topic-specific HTML** | e.g. example-network-russia.html, example-target-customers.html | Add/remove report and dashboard pages to match your topic; link from nav in project_config. |

---

## What To Add (Recommended)

| Addition | Why |
|----------|-----|
| **Your run history** | In ARCHITECTURE.md and/or scripts/audit_results/runs/ — track RUN-NNN for your ingestions. |
| **Your forensic-script-log** | `forensic/forensic-script-log.md` — log every transformation before running (reproducibility). Keep in `forensic/`; sign before/after edits and before commit/push. |
| **Your ingestion plan** | e.g. `docs/INGESTION-PLAN.md` — list data sources and sprint order. |
| **Env/config** | e.g. `ops/env/` or `.env.example` for API keys, DB URL, feature flags — no secrets in repo. |
| **APPLY-TO-OTHER-TOPICS.md** | Keep this file; update only if the repo structure changes. |

---

## Minimal “New Topic” Checklist

1. **Clone or fork** the repo.
2. **Replace** `project_config.json` (title, hypotheses, sectors, nav).
3. **Replace** `rawdata/` with your evidence (or start empty and add as you go).
4. **Replace** `docs/Glossary.md` and `docs/Index.md` (and `docs/gaps.md` if used).
5. **Rewrite** the mission and current phase in `ARCHITECTURE.md`; leave pipeline and stack sections intact.
6. **Copy** `example-dot-claude` → your project’s `.claude`; edit `CLAUDE.md` for your context.
7. **Optional:** Run `data-ingest-claude-plugin/install.ps1` (or install.sh) for full agents.
8. **Run** `/data-ingest` or `/workflows` in Claude Code against your repo.

---

## Self-Containment Summary

- **Pipeline, scripts, and .claude template** are topic-agnostic and reusable.
- **Topic-specific** pieces are clearly separated: `project_config.json`, `rawdata/`, `docs/Glossary.md`, `docs/Index.md`, and the narrative parts of `ARCHITECTURE.md`.
- **To apply to another topic:** replace the topic-specific files and text; keep the layout, pipeline, and automation. No need to change the core codebase or ingestion logic.
