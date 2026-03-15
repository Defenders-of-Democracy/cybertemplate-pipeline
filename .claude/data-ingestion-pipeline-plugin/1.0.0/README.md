# CyberTemplate Investigation Plugin

Multi-agent data ingestion and analysis pipeline for the CyberTemplate investigation project.

## 8 Subagents

| Agent | Role | Agent Type |
|-------|------|------------|
| **Orchestrator** | Process tracking, journalist explanations | multi-agent-coordinator |
| **Ingestor** | Multi-format data extraction (XLSX, CSV, JSON, HTML, video) | data-engineer |
| **Hash Guardian** | SHA-256 chain of custody, duplicate detection | security-auditor |
| **Cleaner** | Data normalization, deduplication | data-engineer |
| **Transformer** | Cross-referencing, link analysis | data-engineer |
| **Stat Analyst** | Anti-p-hacking statistical rigor | data-scientist (Opus) |
| **Evidence Assessor** | Quality scoring, argument strength | code-reviewer |
| **Evidence Curator** | Winnowing into tiers/bundles, minimal edits | knowledge-synthesizer |

## Skills

- `/data-ingest` — Full pipeline orchestration
- `/stat` — Statistical analysis with anti-p-hacking protocol
- `/vision-ingest` — Video frame extraction pipeline
- `/workflows` — Pipeline reference documentation

## Installation

### Claude Code CLI
```bash
# Copy skills
cp -r skills/* ~/.claude/skills/

# Copy agents
cp agents/* ~/.claude/agents/
```

### Claude Desktop
Place the skill SKILL.md files in your Claude Desktop project instructions, or reference them via the project settings.

## Pipeline

```
AUDIT → EXTRACT → CLEAN → TRANSFORM → ANALYZE → ASSESS → CURATE
  ↓        ↓        ↓         ↓          ↓         ↓        ↓
inventory  data    normalize  cross-ref  stats    quality  tier bundles
+ hashes   parse   dedup     links      tests    scores   (1-4)
```

All analysis is reproducible from base files. Raw data is never modified.
