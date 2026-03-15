---
name: stat
description: Run rigorous statistical analysis on network forensics, OSINT, or Example-Target investigation data using the anti-p-hacking data-scientist subagent. Use when the user invokes /stat or asks to run significance tests, z-scores, Bayesian analysis, temporal correlation, or anomaly detection on investigation datasets.
---

# Statistical Analysis — CyberTemplate / Example-Target Investigation

Invoke the `data-scientist` subagent with full anti-p-hacking protocol for rigorous forensic statistical analysis.

## What This Does

Launches the statistical analysis agent defined in `.claude/agents/statistical-analysis-subagent.md`. It will:

1. **Pre-register** the hypothesis before running any numbers
2. Run a **full test battery** (parametric + non-parametric, at minimum two independent methods)
3. Report **ALL tests** including non-significant ones
4. Compute **effect sizes** (Cohen's d, ratios) alongside p-values
5. Provide a **Bayesian complement** for any major finding
6. Explicitly **distinguish correlation from causation**
7. Output in report-ready markdown with plain-language summary

## How to Use

When the user invokes `/stat`, ask them:
- **What dataset or data?** (node TX values, Prometheus metrics, temporal events, etc.)
- **What question?** (Is X anomalous? Does A correlate with B within 24h? etc.)

Then launch the Agent tool with subagent_type `data-scientist` (or general-purpose if data-scientist is unavailable), passing the full contents of `c:/Users/amand/.claude/agents/statistical-analysis-subagent.md` as the operating protocol, plus the user's specific question and data.

## Template Invocation

```
Agent prompt:
"You are operating under the statistical analysis protocol defined below.

[PASTE statistical-analysis-subagent.md contents]

USER QUESTION: [what the user asked]
DATA: [the dataset or file path]

Run the full analysis workflow. Pre-register before computing. Report all tests."
```

## Output Routing

- Plain-language summary → paste directly into `report.html` or `example-target-dashboard.html`
- Full test battery table → add to `methods.html` or a new `statistics.html` page
- Bayesian posterior → cite in relevant finding card (F-001 through F-009)

## Key Datasets Available

| Dataset | Path |
|---------|------|
| Node TX values | `viz/prometheus-tx.csv` |
| RX values | `viz/prometheus-rx.csv` |
| Timeline events | `viz/timeline.csv` |
| Sector summary | `viz/sector-summary.csv` |
| Example-Target traffic | `viz/example-target-traffic.csv` |
| Normalized outputs | `viz/normalized/` |
| Data registry | `viz/data_registry.json` |

## Anti-P-Hacking Reminder

The agent will refuse to:
- Cherry-pick significant results
- Run tests post-hoc on already-seen data without flagging it
- Use the word "proves"
- Report p=0.049 as meaningfully different from p=0.052

This is by design. The report's credibility depends on it.
