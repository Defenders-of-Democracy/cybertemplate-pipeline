---
name: data-ingest
description: >-
  Orchestrates multi-source investigation data ingestion with 8 specialized
  subagents (Ingestor, Hash Guardian, Cleaner, Transformer, Stat Analyst,
  Evidence Assessor, Evidence Curator, Orchestrator). Use when the user
  invokes /data-ingest or asks to ingest, catalog, prioritize, clean, analyze,
  curate, or assess investigation data. Pipeline is AUDIT → EXTRACT → CLEAN →
  TRANSFORM → ANALYZE → ASSESS → CURATE. All analysis reproducible from base
  files. Chain-of-custody and anti-p-hacking built in.
---

# Data Ingestion — Advanced Skill (Claude CLI)

Multi-agent pipeline for evidence-grade investigation data: chain-of-custody hashing, normalization, cross-reference analysis, statistical rigor (anti-p-hacking), and evidence tiering. Raw data in `rawdata/` is never modified; all outputs go to `scripts/audit_results/`.

## When to Use

- User says **/data-ingest** or "run the ingestion pipeline", "ingest investigation data", "catalog raw data", "assess evidence", "curate evidence tiers".
- New XLSX, CSV, JSON, HTML, video frames, or PDFs added under `rawdata/`.
- Need a plain-language explanation of the process (e.g. for journalists or lawyers).

## Pipeline at a Glance

```
AUDIT → EXTRACT → CLEAN → TRANSFORM → ANALYZE → ASSESS → CURATE
  │         │        │         │          │         │        │
  ▼         ▼        ▼         ▼          ▼         ▼        ▼
inventory  parse   normalize  cross-ref  stats    quality   tiers
+ hashes   all     dedup      links      (p<.05)  scores    (1–4)
```

## How to Run (Claude Code — Agent Tool)

Use the **Agent** tool to launch subagents. Map each role to a **subagent_type**:

| Role | subagent_type | Purpose |
|------|----------------|---------|
| **Orchestrator** | multi-agent-coordinator | Tracks pipeline, coordinates handoffs, writes `pipeline_log.json`, explains in plain language |
| **Ingestor** | data-engineer | Extracts XLSX/CSV/JSON/HTML; runs `scripts/ingest_tabular.py`; outputs to `scripts/audit_results/` |
| **Hash Guardian** | security-auditor | SHA-256 all files in `rawdata/`, collect `hashes.json`, build `hash_manifest.json`, detect duplicates |
| **Cleaner** | data-engineer | Normalize dates (ISO 8601), IPs, domains; dedup; output `cleaned_*.json` |
| **Transformer** | data-engineer | Cross-reference IPs, certs, timestamps across sources; output `cross_references.json` |
| **Stat Analyst** | data-scientist | Pre-register hypotheses; run two methods per claim; report all tests; effect sizes; Bayesian complement; output `statistical_analysis.json` |
| **Evidence Assessor** | code-reviewer | Score evidence (Authenticity, Reliability, Relevance, Corroboration, Timeliness 1–5); argument strength per hypothesis; output `evidence_assessment.json` |
| **Evidence Curator** | knowledge-synthesizer | Tier evidence (1=smoking gun ≤15, 2–4); bundles; `evidence_tiers/*.json` + `promotion_log.json`; never modify base files |

**First step:** Launch the Orchestrator (multi-agent-coordinator) with the pipeline state and user goal. It coordinates the rest. Pass pipeline state from `scripts/audit_results/pipeline_log.json` if it exists, else "fresh start".

Full dispatch prompts and schemas: see [reference.md](reference.md) in this skill directory.

## Phase Checklist

Copy and track:

```
- [ ] AUDIT   — Inventory rawdata/; hash all files; hash_manifest.json
- [ ] EXTRACT — Run ingest scripts; tabular_ingestion.json, evidence metadata
- [ ] CLEAN   — Normalize, dedup; cleaned_*.json
- [ ] TRANSFORM — Cross-reference; cross_references.json
- [ ] ANALYZE — Stat Analyst (pre-register, dual methods); statistical_analysis.json
- [ ] ASSESS  — Evidence Assessor; evidence_assessment.json
- [ ] CURATE  — Evidence Curator; evidence_tiers/ + promotion_log.json
```

## Paths (Repo Layout)

| Path | Purpose |
|------|---------|
| `rawdata/` | Read-only input. Never modify. |
| `scripts/audit_results/` | All pipeline outputs (JSON, logs). |
| `scripts/ingest_tabular.py` | XLSX/CSV/metadata extraction. |
| `scripts/ingest_rawdata.py` | Scan rawdata → evidence-meta + archives (if used). |
| `scripts/build_manifest.py` | Build evidence_manifest.json from evidence-meta. |

Use Python 3.12+ for openpyxl (XLSX). CSV encoding cascade: utf-8 → utf-8-sig → latin-1 → cp1252.

## Reproducibility

- Every output must include `source_hashes` or equivalent linking back to base file SHA-256.
- Evidence Curator only writes index JSON; it never copies or moves files in `rawdata/`.
- Anyone with the repo and `rawdata/` can re-run scripts and get the same outputs.

## Stat Analyst Rules (Non-Negotiable)

When dispatching the Stat Analyst (data-scientist):

1. Pre-register hypothesis in writing before running any numbers.
2. At least two independent methods per claim (e.g. parametric + non-parametric).
3. Report all tests, including non-significant.
4. Pair p-values with effect sizes (e.g. Cohen's d).
5. Bayesian complement for findings that go in the public report.
6. Never use "proves"; use "consistent with", "strongly suggests".
7. Report p=0.049 the same as p=0.052.

## Quick Commands (User Intent)

| User says | Action |
|-----------|--------|
| `/data-ingest` or "run pipeline" | Assemble Orchestrator, report status, run next due phase. |
| `/data-ingest --audit` | Run AUDIT only (inventory + hash). |
| `/data-ingest --extract` | Run EXTRACT only. |
| `/data-ingest --explain` | Orchestrator produces plain-language summary (journalist-ready). |
| "Ingest the new CSV in rawdata/" | Launch Ingestor (data-engineer) for that path. |
| "Run stats on cross_references" | Launch Stat Analyst with pre-registration and dual methods. |

## Supporting Skills

- **/stat** — Statistical analysis only (anti-p-hacking protocol).
- **/vision-ingest** — Video/screenshot → frames → Vision API → structured JSON.
- **/workflows** — Full script inventory and AUDIT→PUBLISH pipeline reference.

For full dispatch prompts, hash_manifest schema, tier structure, and journalist template, see [reference.md](reference.md).
