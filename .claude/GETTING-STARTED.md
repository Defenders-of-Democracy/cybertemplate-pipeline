# Getting Started — Few Clicks

1. **Copy** `example-dot-claude` → your project’s `.claude` (or merge into existing `.claude`).
2. **Open** the CyberTemplate repo (or your fork) in Claude Code so it sees `ARCHITECTURE.md`, `rawdata/`, `scripts/`, `docs/WORKFLOWS.md`.
3. **Run** `/data-ingest` or `/workflows` in chat.

Optional:

- **Full agent set:** From repo root run `.\data-ingest-claude-plugin\install.ps1` (Windows) or `./data-ingest-claude-plugin/install.sh` (macOS/Linux).
- **First pipeline run:** Put sample data in `rawdata/`, then invoke `/data-ingest` and follow the prompts.
- **Different topic:** See `docs/APPLY-TO-OTHER-TOPICS.md` for what to replace (config, glossary, data) and what to keep (pipeline, scripts, structure).
