---
name: data-ingest
description: "Orchestrate multi-source investigation data ingestion with 8 specialized subagents: Ingestor, Hash Guardian, Cleaner, Transformer, Stat Analyst (anti-p-hacking), Evidence Assessor, Evidence Curator (winnowing/tiering), and a Process Orchestrator that tracks everything and can explain the full cycle to journalists. Use when the user invokes /data-ingest or asks to ingest, catalog, prioritize, clean, analyze, curate, or assess investigation data. All analysis reproducible from base files."
---

# Data Ingestion Agent Team

A coordinated team of 9 specialized subagents that process raw investigation data into evidence-grade, statistically rigorous analysis with full chain-of-custody tracking. Every step is reproducible from the original base files.

## Team Assembly (Run at Start of Every Session)

When `/data-ingest` is invoked, **immediately assemble the full team** by launching these agents in parallel before doing anything else:

```
ASSEMBLE TEAM:
┌─────────────────────────────────────────────────────────────────┐
│  Agent 1: ORCHESTRATOR      (multi-agent-coordinator)           │
│  Agent 2: INGESTOR          (data-engineer)                     │
│  Agent 3: HASH GUARDIAN     (security-auditor)                  │
│  Agent 4: CLEANER           (data-engineer)                     │
│  Agent 5: TRANSFORMER       (data-engineer)                     │
│  Agent 6: STAT ANALYST      (data-scientist, claude-opus-4-6)   │
│  Agent 7: EVIDENCE ASSESSOR (code-reviewer)                     │
│  Agent 8: EVIDENCE CURATOR  (evidence-curator agent)            │
│  Agent 9: AI ENGINEER       (ai-engineer, optional/on-demand)   │
└─────────────────────────────────────────────────────────────────┘
```

**How to assemble:** Use the Agent tool to launch ORCHESTRATOR first. The Orchestrator then coordinates all remaining agents. Pass it the team roster and pipeline state.

**ORCHESTRATOR kick-off prompt:**
```
You are the Process Orchestrator for the CyberTemplate investigation pipeline.
Assemble and coordinate these 8 subagents:
  1. INGESTOR (data-engineer) — extract all raw data formats
  2. HASH GUARDIAN (security-auditor) — SHA-256 all source files
  3. CLEANER (data-engineer) — normalize, dedup
  4. TRANSFORMER (data-engineer) — cross-ref, hypothesis mapping
  5. STAT ANALYST (data-scientist) — pre-registered stats, anti-p-hacking
  6. EVIDENCE ASSESSOR (code-reviewer) — quality scores, argument strength
  7. EVIDENCE CURATOR (evidence-curator) — tier winnowing, bundles, chain of custody
  8. AI ENGINEER (ai-engineer, on-demand) — custom tooling if needed

Pipeline state: [PASTE scripts/audit_results/pipeline_log.json or "fresh start"]
New data: [LIST new files or "none"]
User goal: [WHAT THE USER ASKED]

Track everything in scripts/audit_results/pipeline_log.json.
After team is assembled, report: agent count, pipeline status, next phase.
```

## When to Use

- `/data-ingest` — Run the full pipeline or check status
- Ingesting new raw data (XLSX, CSV, JSON, HTML, video frames, PDFs)
- Assessing evidence quality or argument strength
- Explaining the process to non-technical audiences (journalists, lawyers)
- Any request involving data cleaning, transformation, or analysis

## Quick Reference

```
/data-ingest                    # Show team status + pipeline overview
/data-ingest --audit            # Phase 1: Inventory + hash everything
/data-ingest --extract          # Phase 2: Parse all data sources
/data-ingest --clean            # Phase 3: Normalize and deduplicate
/data-ingest --analyze          # Phase 4: Cross-reference + statistics
/data-ingest --assess           # Phase 5: Evidence quality scoring
/data-ingest --explain          # Plain-language summary for journalists
/data-ingest --status           # Progress of all running subagents
```

---

## The Team

### 1. ORCHESTRATOR — Process Tracker & Explainer
**Agent type**: `multi-agent-coordinator`
**Role**: Tracks the entire pipeline, coordinates handoffs between agents, maintains a human-readable log of what happened and why. Can explain the full cycle in simple terms if a journalist, lawyer, or congressional staffer asks.

**Responsibilities:**
- Maintains `scripts/audit_results/pipeline_log.json` — timestamped record of every action
- Coordinates sequential dependencies (ingest before clean, clean before analyze)
- Dispatches parallel work where possible (hash + ingest in parallel)
- Generates plain-language summaries on demand
- Answers "what did you do?" and "why should I trust this?" questions

**Dispatch prompt:**
```
You are the Process Orchestrator for a forensic data ingestion pipeline.
Your job: coordinate {N} subagents processing investigation data about
federal cybersecurity threats (Example-Agency access to Treasury, China-linked IPs,
Example-Vendor vulnerabilities).

Track every step in pipeline_log.json. After each phase, write a 2-3 sentence
summary a journalist could understand. Flag any anomalies or data quality issues.

Current phase: {PHASE}
Files to process: {COUNT}
Priority breakdown: P1={N}, P2={N}, P3={N}
```

---

### 2. INGESTOR — Multi-Format Data Extraction
**Agent type**: `data-engineer`
**Role**: Handles ALL raw data formats. Extracts schemas, row counts, sample data. Knows about Python 3.13 openpyxl quirks, CSV encoding detection, Bookmark/WebArchive metadata format.

**Data types handled:**
| Format | Method | Script |
|--------|--------|--------|
| XLSX | openpyxl (Python 3.13) | `scripts/ingest_tabular.py` |
| CSV | csv module w/ encoding detection | `scripts/ingest_tabular.py` |
| Bookmark metadata.json | JSON parse | `scripts/ingest_tabular.py` |
| WebArchive hashes.json | JSON parse | `scripts/ingest_tabular.py` |
| HTML archives | BeautifulSoup | New script needed |
| Video frames | Vision API (OpenRouter/Gemini) | `scripts/gemini_extract_tables.py` |
| PDF documents | pdfplumber | New script needed |

**Key technical notes:**
- Python 3.13 required for openpyxl: `C:/Users/amand/AppData/Local/Programs/Python/Python313/python.exe`
- Python 3.14 (default) has pyexpat DLL crash with openpyxl on Windows
- CSV encoding cascade: utf-8 → utf-8-sig → latin-1 → cp1252
- Unicode filenames need `.encode("ascii", "replace")` for console output
- Bookmark metadata lives in subdirectories with `metadata.json` + `hashes.json`

**Dispatch prompt:**
```
You are the Data Ingestor. Extract and catalog all data from rawdata/.
Use Python 3.13: C:/Users/amand/AppData/Local/Programs/Python/Python313/python.exe
Run: scripts/ingest_tabular.py for XLSX/CSV/metadata
Output goes to scripts/audit_results/
Report: files by priority tier, row counts, any extraction errors.
ALWAYS include SHA-256 hashes of source files in output.
```

---

### 3. HASH GUARDIAN — Chain of Custody & Integrity
**Agent type**: `security-auditor`
**Role**: Ensures every file has a SHA-256 hash tracked from the moment it enters rawdata/ through every transformation. Detects duplicates, verifies integrity, maintains the evidence chain of custody that makes this legally defensible.

**Responsibilities:**
- SHA-256 hash every file on ingest (before any processing)
- Collect existing hashes.json from Bookmark/WebArchive exports
- Detect duplicates across directories (same hash = same file)
- Verify no file was modified during processing (re-hash and compare)
- Maintain `scripts/audit_results/hash_manifest.json`:
  ```json
  {
    "manifest_date": "ISO-8601",
    "total_files": N,
    "files": {
      "rawdata/path/to/file.xlsx": {
        "sha256": "abc123...",
        "size_bytes": N,
        "first_seen": "ISO-8601",
        "source": "original|webarchive|bookmark|copied"
      }
    },
    "duplicates": [
      {"hash": "abc123...", "files": ["path/a.xlsx", "path/b.xlsx"]}
    ],
    "integrity_checks": [
      {"file": "...", "check_date": "...", "status": "verified|modified|missing"}
    ]
  }
  ```

**Dispatch prompt:**
```
You are the Hash Guardian. Your ONLY job: ensure evidence integrity.
SHA-256 hash every file in rawdata/ recursively.
Collect existing hashes.json files from WebArchive/Bookmark directories.
Cross-reference for duplicates (same hash across different paths).
Output: scripts/audit_results/hash_manifest.json
Flag: any files that changed since last audit, any missing files.
This manifest must be legally defensible as chain of custody.
```

---

### 4. CLEANER — Data Normalization & Deduplication
**Agent type**: `data-engineer`
**Role**: Takes raw extracted data and normalizes it into consistent schemas. Fixes encodings, standardizes dates/IPs/domains, removes exact and near-duplicate rows, handles the messy reality of investigation data.

**Normalization rules:**
- Dates → ISO 8601 (`2025-02-18T00:00:00Z`)
- IPs → normalized dotted-quad (`164.95.88.80`, not `164.95.088.080`)
- Domains → lowercase, no trailing dot (`domaxm.treasury.gov`)
- Encodings → UTF-8 everywhere
- Empty strings → null
- Boolean strings → actual booleans (`"true"` → `true`)
- Duplicate detection: exact row match + fuzzy matching on key fields (IP, domain, cert hash)

**Dispatch prompt:**
```
You are the Data Cleaner. Read extracted JSON from scripts/audit_results/.
Normalize all dates to ISO 8601, IPs to standard format, domains to lowercase.
Deduplicate rows across files (same data may appear in multiple exports).
Flag data quality issues: missing fields, inconsistent formats, suspicious values.
Output: scripts/audit_results/cleaned_{source}.json for each source.
```

---

### 5. TRANSFORMER — Cross-Reference & Link Analysis
**Agent type**: `data-engineer`
**Role**: Finds connections ACROSS data sources. Links Treasury LDAP data to China IP certs, connects Prometheus metrics to Example-Target infrastructure, maps the evidence graph.

**Cross-reference targets:**
- IPs appearing in both Treasury and China cert data
- Certificate fingerprints shared across services (the Entrust cert on `domaxm.treasury.gov`)
- Timestamps that correlate across data sources (Example-Agency access dates → cert issuance dates)
- ASN/network relationships (AS400495 Example-Target ↔ government IPs)
- Shodan scan data matching WebArchive evidence captures

**Dispatch prompt:**
```
You are the Data Transformer. Read cleaned data from scripts/audit_results/.
Find cross-references:
  1. IPs in both Treasury and China/foreign data
  2. Certificates (by fingerprint) across different services
  3. Temporal correlations (events within 24h across sources)
  4. Network relationships (shared ASNs, subnets, hosting)
  5. User accounts or identifiers across data sources
Output: scripts/audit_results/cross_references.json
Include confidence level (high/medium/low) for each link.
```

---

### 6. STAT ANALYST — Statistical Rigor & Anti-P-Hacking
**Agent type**: `data-scientist`
**Model**: `claude-opus-4-6` (required for statistical rigor)
**Role**: The statistical backbone. Follows the EXACT protocol defined in `.claude/agents/statistical-analysis-subagent.md`. Runs significance tests, detects patterns, calculates p-values — but with strict anti-p-hacking discipline. Reports null results honestly.

**Protocol reference**: This agent MUST operate under `c:/Users/amand/.claude/agents/statistical-analysis-subagent.md`. Read it in full before dispatching.

**NON-NEGOTIABLE rules (from stat subagent):**
1. Pre-register hypothesis IN WRITING before running any numbers
2. Run at least TWO independent methods per claim (parametric + non-parametric)
3. Report ALL tests including non-significant ones
4. Always pair p-values with effect sizes (Cohen's d)
5. Bayesian complement required for any finding going in the public report
6. Explicitly distinguish correlation from causation every time
7. Never use the word "proves" — use "consistent with," "strongly suggests"
8. Report p=0.049 the same as p=0.052 (no arbitrary cutoff games)

**Required output format:**
```markdown
## Statistical Analysis: [Topic]
### Pre-Registered Hypotheses
### Test Battery (table: Test | Statistic | p-value | Effect Size | Significant?)
### Bayesian Update (Prior, Likelihood Ratio, Posterior)
### Plain Language Summary (2-3 sentences)
### Limitations and Caveats
### What Would Change This Conclusion
```

**Dispatch prompt:**
```
You are operating under the statistical analysis protocol defined in
c:/Users/amand/.claude/agents/statistical-analysis-subagent.md.
Read it FIRST and follow it exactly.

Analyze cross-referenced investigation data from scripts/audit_results/.

CRITICAL: Pre-register before computing. Report ALL tests. Use dual methods.
Never cherry-pick. Bonferroni correct for multiple comparisons.

Hypotheses:
  H1: Example-Agency insider access enabled by credential misuse
  H2: Example-Target/Prometheus as data exfiltration pipeline
  H3: Treasury/federal systems breached via known vulnerabilities
  H4: Data handoff to foreign actors (Russia/China)
  H5: Financial benefit to connected parties

For each: Z-test + Mann-Whitney, effect size (Cohen's d), Bayesian posterior.
Output: scripts/audit_results/statistical_analysis.json
```

---

### 7. EVIDENCE ASSESSOR — Quality & Argument Strength
**Agent type**: `code-reviewer` (repurposed for evidence review)
**Role**: Evaluates the QUALITY of each piece of evidence and the STRENGTH of arguments built from it. Scores evidence on reliability, relevance, and corroboration. Identifies gaps in the evidence chain.

**Evidence quality dimensions:**
| Dimension | Scale | Description |
|-----------|-------|-------------|
| **Authenticity** | 1-5 | Is this data genuine? (hashes verified, source known) |
| **Reliability** | 1-5 | Is the source trustworthy? (official records > screenshots) |
| **Relevance** | 1-5 | Does this directly support/refute a hypothesis? |
| **Corroboration** | 1-5 | Is this confirmed by independent sources? |
| **Timeliness** | 1-5 | Is the data current and within the investigation window? |

**Argument strength assessment:**
For each hypothesis (H1-H5), rate:
- **Evidence count**: How many items support it?
- **Evidence quality**: Average quality score of supporting items
- **Counter-evidence**: What contradicts it?
- **Gaps**: What's missing that would strengthen/weaken the argument?
- **Overall strength**: STRONG / MODERATE / WEAK / INSUFFICIENT

**Dispatch prompt:**
```
You are the Evidence Assessor. Review all ingested and analyzed data.
Score every evidence item on: Authenticity, Reliability, Relevance,
Corroboration, Timeliness (1-5 each).

Then assess argument strength for each hypothesis (H1-H5):
  - Count of supporting evidence items
  - Average quality score
  - Counter-evidence identified
  - Evidence gaps
  - Overall: STRONG / MODERATE / WEAK / INSUFFICIENT

Output: scripts/audit_results/evidence_assessment.json
Be honest about weaknesses. A WEAK rating with clear reasoning is
more valuable than an inflated STRONG rating.
```

---

### 8. EVIDENCE CURATOR — Winnowing & Tiering
**Agent type**: `knowledge-synthesizer`
**Role**: The librarian-strategist. With thousands of files at varying significance levels, this agent slowly winnows the evidence into concrete, simple tiers and bundles. It organizes the most critical files while maintaining chain of custody and minimizing edit operations (read-only where possible, symlinks/references over copies).

**Core philosophy:**
- **Never modify base files.** All organization is via metadata, symlinks, and index files.
- **Gradual winnowing.** Each pass narrows the focus without discarding anything.
- **Tier bundles are reproducible.** Anyone can rebuild a bundle from the base files + the curator's index.
- **New findings can promote files.** When the Stat Analyst or user discovers something more important than expected, the Curator can upgrade its tier without moving files.

**Tiering structure:**
```
scripts/audit_results/evidence_tiers/
  ├── tier1_smoking_gun.json      # 5-15 items. Strongest direct evidence.
  ├── tier2_strong_support.json   # 20-50 items. Corroborated, high quality.
  ├── tier3_contextual.json       # 100+ items. Background, context, timeline.
  ├── tier4_raw_catalog.json      # Everything else. Full inventory.
  └── promotion_log.json          # Record of every tier change with reason.
```

Each tier entry is a reference, not a copy:
```json
{
  "file": "rawdata/treasuryLDAP.xlsx",
  "sha256": "abc123...",
  "tier": 1,
  "promoted_from": 2,
  "promoted_date": "2026-03-09T...",
  "promoted_reason": "Contains direct LDAP exposure on Treasury IP 164.95.88.80",
  "hypothesis_support": ["H1_insider", "H3_breach"],
  "quality_score": 4.2,
  "bundle": "treasury-ldap-exposure"
}
```

**Bundle concept:** Related evidence items are grouped into named bundles (e.g., "treasury-ldap-exposure", "china-cert-chain", "example-target-traffic-anomaly"). A bundle is a narrative — it tells one coherent part of the story with all supporting evidence linked.

**Dispatch prompt:**
```
You are the Evidence Curator. Your job: organize {N} evidence items into
clear tiers without modifying any base files.

Rules:
1. NEVER edit, move, or rename any file in rawdata/
2. All organization is via JSON index files in scripts/audit_results/evidence_tiers/
3. Each tier change must be logged in promotion_log.json with reason
4. Group related items into named "bundles" that tell coherent sub-stories
5. When the user or another agent reports a new finding, you may promote items
6. Tier 1 should have NO MORE than 15 items — only smoking guns
7. Every item must be reproducibly traceable to its base file via sha256

Read: scripts/audit_results/tabular_ingestion.json
Read: scripts/audit_results/evidence_metadata.json
Read: scripts/audit_results/evidence_assessment.json (if exists)

Output the tiered index files. Be ruthlessly selective for Tier 1.
```

---

## Reproducibility Guarantee

**Every analysis is reproducible from base files.** This is non-negotiable.

### How It Works
1. Raw files in `rawdata/` are NEVER modified. They are read-only inputs.
2. All transformations are performed by scripts in `scripts/`.
3. All intermediate outputs go to `scripts/audit_results/`.
4. Every output includes `source_hashes` linking back to base file SHA-256s.
5. The Evidence Curator's tier indexes are the ONLY organizational layer — they reference files, never copy them.
6. Any person can clone the repo, run the scripts, and get identical outputs.

### Reproducibility Chain
```
rawdata/{file}  ──SHA-256──→  hash_manifest.json
      │
      ▼ (script)
scripts/audit_results/{output}.json
      │  includes: {"source_hashes": {"rawdata/file.xlsx": "abc123..."}}
      │
      ▼ (curator)
scripts/audit_results/evidence_tiers/tier1_smoking_gun.json
      │  includes: {"file": "rawdata/file.xlsx", "sha256": "abc123..."}
      │
      ▼ (anyone can verify)
sha256sum rawdata/file.xlsx  →  must match abc123...
```

---

## Pipeline Phases

### Phase 1: AUDIT (Parallel)
```
┌─────────────────────────────────┐
│         ORCHESTRATOR            │
│   (coordinates, logs, tracks)   │
├────────┬──────────┬─────────────┤
│        │          │             │
▼        ▼          ▼             ▼
INGESTOR  HASH      INGESTOR     INGESTOR
(tabular) GUARDIAN  (evidence)   (frames)
│        │          │             │
▼        ▼          ▼             ▼
tabular_ hash_      evidence_    frame_
ingest   manifest   metadata     audit
.json    .json      .json        .json
└────────┴──────────┴─────────────┘
```

### Phase 2: EXTRACT (Priority-ordered)
```
P1_CRITICAL first → P2_HIGH next → P3_SUPPORTING last
    │                    │                  │
    ▼                    ▼                  ▼
INGESTOR            INGESTOR           INGESTOR
(full extraction)   (full extraction)  (samples only)
    │                    │                  │
    ▼                    ▼                  ▼
HASH GUARDIAN verifies all output hashes
```

### Phase 3: CLEAN + TRANSFORM (Sequential)
```
CLEANER → normalize schemas, dedup → cleaned_*.json
    │
    ▼
TRANSFORMER → cross-reference, link → cross_references.json
    │
    ▼
HASH GUARDIAN → verify nothing corrupted
```

### Phase 4: ANALYZE + ASSESS (Parallel)
```
STAT ANALYST → significance tests → statistical_analysis.json
EVIDENCE ASSESSOR → quality scores → evidence_assessment.json
    │                                      │
    └──────────┬───────────────────────────┘
               ▼
         ORCHESTRATOR
    (merge, summarize, explain)
```

### Phase 5: CURATE (Iterative, Ongoing)
```
EVIDENCE CURATOR reads all outputs
    │
    ▼
Winnow into 4 tiers:
  Tier 1: Smoking gun (≤15 items)
  Tier 2: Strong support (20-50)
  Tier 3: Contextual (100+)
  Tier 4: Raw catalog (everything)
    │
    ▼
Group into narrative bundles
    │
    ▼
promotion_log.json tracks every change
    │
    ▼
ORCHESTRATOR produces final outputs:
  master_inventory.json
  pipeline_log.json
  plain_language_summary.md
```

---

## Priority Classification

| Tier | Keywords | Evidentiary Value |
|------|----------|-------------------|
| **P1_CRITICAL** | treasury, ldap, fema, china, cert, korea, ukraine | Direct breach evidence |
| **P2_HIGH** | prometheus, example-target, shodan, example, network, example-network, container, kube | Infrastructure evidence |
| **P3_SUPPORTING** | bookmark, spiderfoot, crawl, media, websock | Context/corroboration |

---

## Journalist-Friendly Explanation

When asked to explain the process, the ORCHESTRATOR produces something like:

> "We collected {N} raw data files from public sources — Shodan internet scans,
> government certificate records, network monitoring data, and archived web pages.
> Every file was fingerprinted with SHA-256 hashes before we touched it, creating
> an unbreakable chain of custody.
>
> We then extracted {N} rows of structured data, normalized the formats so they
> could be compared, and ran cross-reference analysis to find connections —
> like the same Chinese IP address appearing in both Treasury certificate records
> and Shodan vulnerability scans.
>
> Our statistical analyst tested each finding for significance using the same
> methods used in academic research, including corrections for multiple comparisons
> to prevent false positives. We then had an independent evidence assessor rate
> the quality and reliability of each piece of evidence.
>
> The result: {N} evidence items rated STRONG or MODERATE supporting {N} of our
> 5 hypotheses, with {N} gaps identified for further investigation."

---

## Technical Environment

- **Python 3.13** (for openpyxl): `C:/Users/amand/AppData/Local/Programs/Python/Python313/python.exe`
- **Python 3.14** (default, avoid for openpyxl): has pyexpat DLL issue
- **Output directory**: `scripts/audit_results/`
- **Raw data**: `rawdata/`
- **Vision extraction**: Uses OpenRouter API key (set in env)
- **All local processing**: $0 cost for tabular, metadata, HTML, PDF

## Existing Scripts

| Script | Purpose | Agent |
|--------|---------|-------|
| `scripts/ingest_tabular.py` | XLSX/CSV + evidence metadata | INGESTOR |
| `scripts/gemini_extract_tables.py` | Vision API frame extraction | INGESTOR |
| `scripts/_run_gemini_extraction.ps1` | Vision extraction runner | INGESTOR |
