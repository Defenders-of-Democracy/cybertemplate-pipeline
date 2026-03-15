---
name: workflows
description: Reference the standardized data ingestion workflows, script inventory, and pipeline documentation for the CyberTemplate investigation project. Use when the user invokes /workflows, asks about ingestion pipelines, needs to run scripts, or wants to follow the standard AUDIT -> EXTRACT -> TRANSFORM -> DASHBOARD -> REPORT -> STAT -> ADMIN -> PUBLISH pipeline.
---

# CyberTemplate Workflows & Pipeline Reference

This skill provides access to the standardized data ingestion pipeline used across the CyberTemplate investigation project.

## Standard Pipeline

Every data source follows the same 8-step pipeline:

```
AUDIT -> EXTRACT -> TRANSFORM -> DASHBOARD -> REPORT -> STAT -> ADMIN -> PUBLISH
```

| Step | What | Agent | Output |
|------|------|-------|--------|
| 1. AUDIT | Read-only inventory (counts, sizes, types, hashes) | data-engineer | `scripts/audit_results/<source>_audit.json` |
| 2. EXTRACT | Run extraction scripts on raw data | data-engineer / ai-engineer | `scripts/audit_results/<source>_extracted.json` |
| 3. TRANSFORM | Dedup, normalize schemas, cross-reference manifest | data-engineer | `scripts/audit_results/<source>_transformed.json` |
| 4. DASHBOARD | Interactive HTML visualization (D3/vanilla) | fullstack-developer | `<source>.html` |
| 5. REPORT | Update investigation reports with findings | report-writer | `report.html` sections |
| 6. STAT | Anti-p-hacking statistical analysis | data-scientist | `docs/<source>-stat-analysis.md` |
| 7. ADMIN | Add admin panel coverage for new features | admin-sync | `admin.html` + `api_server.py` |
| 8. PUBLISH | Pin to IPFS, Bitcoin timestamp, update registry | ipfs-publisher | `guardian_registry.json` |

## Reproducibility Requirements

Every ingestion session MUST:
1. Log first — Create FSL-NNN entry in `forensic/forensic-script-log.md` BEFORE running any script
2. Hash inputs — Record SHA-256 of source files before processing
3. Script everything — All code in `scripts/`, no manual transformations
4. Output JSON — All intermediate results in `scripts/audit_results/`
5. Dedup against existing — Check `evidence_manifest.json`
6. Test with subset — Run on 5-10 items before full batch
7. Cost estimate — For any API calls, print cost estimate before proceeding
8. Git commit — One commit per completed pipeline step

## Extraction Methods by Data Type

| Data Type | Tool | API Cost |
|-----------|------|----------|
| XLSX spreadsheets | openpyxl (Python) | $0 (local) |
| CSV files | pandas (Python) | $0 (local) |
| HTML archives (Hunchly) | BeautifulSoup (Python) | $0 (local) |
| Screen recording frames | Claude Vision Batch API | ~$0.38/1,266 frames |
| PDF documents | Claude PDF API or pdfplumber | ~$0.15/30 PDFs |
| Prometheus HTML pages | BeautifulSoup (Python) | $0 (local) |

## When to Invoke This Skill

- Starting a new data ingestion task
- Need to check which scripts exist and what they do
- Following the standardized pipeline for a new data source
- Need cost estimates for API-based extraction
- Need to verify reproducibility requirements are met

## Full Reference

Read the full documentation at:
- `docs/WORKFLOWS.md` — Complete script inventory and pipeline details
- `docs/INGESTION-PLAN.md` — Data source inventory and sprint schedule
- `forensic/forensic-script-log.md` — Audit trail of all transformations
- `ARCHITECTURE.md` — Strategic anchor with evidence integrity pipeline
