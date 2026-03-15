# Agents

This folder holds custom Claude Code agents (one `.md` file per agent). It is pre-populated with the **full data-ingest agent set** so this example is self-contained when copied to `.claude`.

## Full data-ingest agent set (included)

The 8 pipeline agents are in this folder:

- **data-engineer** — ETL, pipeline orchestration, data quality
- **data-scientist** — Cross-dataset significance testing, anti-p-hacking
- **evidence-curator** — 4-tier winnowing, bundle curation
- **ai-engineer** — ML/data pipeline design
- **statistical-analysis-subagent** — Rigorous stat battery
- **security-auditor** — Security and compliance review
- **multi-agent-coordinator** — Cross-agent coordination
- **knowledge-synthesizer** — Synthesis and reporting
- **code-reviewer** — Code quality and evidence assessment

When you copy this folder to your project as `.claude`, these agents are available. No separate plugin install required for the skill-only workflow; the **plugin** (`../data-ingest-claude-plugin`) installs the same agents into `~/.claude/agents/` for Claude Desktop or a global CLI setup.

## Optional: global install

To install skills + agents into your **user** `.claude` (e.g. for Claude Desktop), from repo root run:

- **Windows:** `.\data-ingest-claude-plugin\install.ps1`
- **macOS/Linux:** `./data-ingest-claude-plugin/install.sh`

Then this project’s `.claude/skills/` still provides `/data-ingest`, `/workflows`, etc.; the plugin only adds the agent roster globally.
