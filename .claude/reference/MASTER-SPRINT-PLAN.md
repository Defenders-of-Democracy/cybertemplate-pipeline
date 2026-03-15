# VPS + Final Sprint Plan
## Hetzner Always-On Server + Cybersecurity Report Publication

---

## 1. OS & Hardware Recommendation

### OS: Debian 12 (Bookworm) ✓
- Minimal bloat, maximum stability, native on Hetzner
- Excellent Docker support, longest LTS tail
- Alternative: Ubuntu 24.04 LTS (slightly more packages, slightly more overhead)

### Hetzner VPS Sizing
| Tier | Spec | Price | Use case |
|---|---|---|---|
| **CPX31** (recommended) | 4 vCPU AMD, 8GB RAM, 160GB SSD | ~€10/mo | Docker + IPFS + web + Claude API calls |
| CX42 | 8 vCPU, 16GB RAM, 160GB SSD | ~€19/mo | If running heavy local analysis |
| CX32 | 4 vCPU Intel, 8GB RAM, 80GB SSD | ~€9.50/mo | Budget option, tighter on disk |

**Recommendation: CPX31** — AMD CPUs outperform Intel on per-core tasks, 160GB SSD handles
large IPFS repos + data corpus. Room to grow without upgrade.

---

## 2. Full Stack Architecture

```
┌─────────────────────────────────────────────────────────┐
│  Hetzner CPX31 — Debian 12                              │
│                                                          │
│  ┌──────────┐  ┌────────────────┐  ┌─────────────────┐  │
│  │  Caddy   │  │   OpenClaw     │  │  Claude Code    │  │
│  │ (HTTPS   │  │ (Agent Gateway │  │  CLI + Agents   │  │
│  │  proxy)  │  │  Telegram/WA)  │  │  ~/.claude/     │  │
│  └────┬─────┘  └───────┬────────┘  └────────┬────────┘  │
│       │                │                    │            │
│  ┌────▼─────────────────▼────────────────────▼────────┐  │
│  │              Docker Compose Network                 │  │
│  │                                                     │  │
│  │  ┌──────────┐  ┌──────────┐  ┌─────────────────┐  │  │
│  │  │  Web     │  │  IPFS    │  │  PostgreSQL      │  │  │
│  │  │  (Hugo/  │  │  (Kubo)  │  │  (chain of       │  │  │
│  │  │  Astro)  │  │          │  │   custody log)   │  │  │
│  │  └──────────┘  └──────────┘  └─────────────────┘  │  │
│  │                                                     │  │
│  │  ┌──────────────────────────────────────────────┐  │  │
│  │  │  Analysis Environment (Python 3.12)          │  │  │
│  │  │  pandas · scipy · statsmodels · networkx     │  │  │
│  │  │  Jupyter Lab · Quarto · seaborn              │  │  │
│  │  └──────────────────────────────────────────────┘  │  │
│  └─────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────┘

Mobile → Telegram/WhatsApp → OpenClaw → Claude Agents → VPS
```

---

## 3. Directory Layout on VPS

```
/srv/
├── caddy/
│   └── Caddyfile
├── web/                    # your existing site repo (git clone)
├── ipfs/                   # Kubo data dir
├── postgres/               # chain of custody DB
├── analysis/
│   ├── corpus/             # uploaded data (rsync from local)
│   ├── notebooks/          # Jupyter analysis notebooks
│   ├── output/             # generated figures, tables
│   └── report/             # Quarto source → final report
└── openclaw/               # agent gateway config

~/.claude/
├── agents/                 # subagents from awesome-claude-code-subagents
│   ├── data-analyst.md
│   ├── data-scientist.md
│   ├── research-analyst.md
│   ├── knowledge-synthesizer.md
│   ├── agent-organizer.md
│   └── workflow-orchestrator.md
├── CLAUDE.md               # project rules (copy from local)
└── settings.json
```

---

## 4. Core Services — Docker Compose

```yaml
# /srv/docker-compose.yml
services:

  caddy:
    image: caddy:2-alpine
    ports: ["80:80", "443:443"]
    volumes:
      - ./caddy/Caddyfile:/etc/caddy/Caddyfile
      - caddy_data:/data
    restart: unless-stopped

  ipfs:
    image: ipfs/kubo:latest
    ports: ["4001:4001", "127.0.0.1:5001:5001", "127.0.0.1:8080:8080"]
    volumes:
      - ./ipfs:/data/ipfs
    restart: unless-stopped

  postgres:
    image: postgres:16-alpine
    environment:
      POSTGRES_DB: custody
      POSTGRES_USER: analyst
      POSTGRES_PASSWORD_FILE: /run/secrets/pg_pass
    volumes:
      - ./postgres:/var/lib/postgresql/data
    restart: unless-stopped

  analysis:
    build: ./analysis          # custom Dockerfile with Python stack
    volumes:
      - ./analysis:/workspace
    command: jupyter lab --ip=0.0.0.0 --no-browser
    ports: ["127.0.0.1:8888:8888"]
    restart: unless-stopped

  openclaw:
    image: openclaw/gateway:latest   # check docs.openclaw.ai for exact image
    ports: ["127.0.0.1:3000:3000"]
    volumes:
      - ./openclaw:/config
    restart: unless-stopped

volumes:
  caddy_data:
```

---

## 5. Phase-by-Phase Setup

### Phase 0 — VPS Provisioning (Day 1, ~2 hours)

```bash
# Hetzner console: create CPX31, Debian 12, add SSH key, enable Hetzner Firewall

# First login — harden
apt update && apt upgrade -y
apt install -y ufw fail2ban docker.io docker-compose-v2 git gh curl

# Firewall: only SSH, HTTP, HTTPS, IPFS swarm
ufw allow 22/tcp
ufw allow 80/tcp
ufw allow 443/tcp
ufw allow 4001/tcp    # IPFS swarm
ufw enable

# Non-root user
adduser analyst
usermod -aG docker analyst
```

### Phase 1 — Services Online (Day 1, ~3 hours)

```bash
# Clone your website repo
cd /srv && git clone git@github.com:YOUR_USER/YOUR_SITE_REPO.git web

# Configure Caddy (example)
cat > /srv/caddy/Caddyfile << 'EOF'
yoursite.com {
  root * /srv/web/public
  file_server
}

ipfs.yoursite.com {
  reverse_proxy localhost:8080
}

jupyter.yoursite.com {
  reverse_proxy localhost:8888
  basicauth /* {
    analyst $HASHED_PASSWORD
  }
}
EOF

# Start everything
cd /srv && docker compose up -d
```

### Phase 2 — Claude Code + Agents (Day 2, ~2 hours)

```bash
# Install Claude Code CLI on VPS
npm install -g @anthropic-ai/claude-code
export ANTHROPIC_API_KEY="sk-ant-..."

# Install subagents from awesome-claude-code-subagents
mkdir -p ~/.claude/agents

# Install key agents (download from repo or use Claude Code installer)
# Targets for this sprint:
# - data-analyst        (statistical analysis)
# - data-scientist      (ML/correlation analysis)
# - research-analyst    (comprehensive investigation reports)
# - knowledge-synthesizer (combine findings across datasets)
# - agent-organizer     (orchestrate multi-step analysis)
# - workflow-orchestrator (design and run full pipelines)

# Configure OpenClaw to route Telegram → Claude Code
# See docs.openclaw.ai for channel setup
```

### Phase 3 — Chain of Custody Pipeline (Day 2-3)

Your existing `hashtracker.py` is the foundation. Extend to:

```python
# chain_of_custody.py — builds on your hashtracker

import hashlib, psycopg2, datetime, json, subprocess
from pathlib import Path

def ingest_file(path: Path, source: str, notes: str = "") -> dict:
    """Hash, timestamp, and log a file to the custody chain."""
    sha256 = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    sha3 = hashlib.sha3_256(Path(path).read_bytes()).hexdigest()
    stat = Path(path).stat()

    record = {
        "file": str(path),
        "sha256": sha256,
        "sha3_256": sha3,
        "size_bytes": stat.st_size,
        "source": source,
        "ingested_at": datetime.datetime.utcnow().isoformat(),
        "notes": notes,
    }

    # Log to PostgreSQL
    conn = psycopg2.connect("dbname=custody user=analyst host=localhost")
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO custody_log (sha256, sha3_256, filename, size_bytes, source, ingested_at, notes)
        VALUES (%(sha256)s, %(sha3_256)s, %(file)s, %(size_bytes)s, %(source)s, %(ingested_at)s, %(notes)s)
        ON CONFLICT (sha256) DO NOTHING
    """, record)
    conn.commit()

    # Also write .hash sidecar file
    Path(str(path) + ".sha256").write_text(sha256)

    return record

def anchor_to_bitcoin(sha256_hash: str) -> str:
    """Anchor hash to Bitcoin via OpenTimestamps. Returns .ots proof path."""
    result = subprocess.run(["ots", "stamp", "--hash", sha256_hash],
                            capture_output=True, text=True)
    return result.stdout.strip()
```

### Phase 4 — Analysis Sprint (Week 1-2)

**Workflow** (all orchestrated via OpenClaw → Telegram on mobile or terminal on VPS):

```
1. INGEST  → rsync corpus to VPS + hash every file → custody log
2. PROFILE → agent-organizer spawns data-analyst per dataset
3. ANALYZE → data-scientist finds cross-dataset correlations (scipy, statsmodels)
4. PATTERN → research-analyst writes findings per dataset
5. SYNTHESIZE → knowledge-synthesizer produces unified findings narrative
6. WRITE  → Claude drafts plain-language report sections
7. REVIEW → You review and direct revisions via Telegram
8. FINALIZE → Report exported: PDF + HTML + Markdown
```

**Key analyses to run** (Claude subagent prompts):

```markdown
# For data-analyst agent:
"Analyze [DATASET]. Profile: shape, types, nulls, distributions.
Find: top 10 correlations (Pearson + Spearman), outlier clusters,
time-series trends if applicable. Output: structured JSON findings."

# For data-scientist agent:
"Cross-correlate findings from [DATASET_A] and [DATASET_B].
Identify statistically significant relationships (p < 0.05).
Flag any findings that suggest nation-state actor patterns.
Output: correlation matrix, significant pairs, confidence intervals."

# For knowledge-synthesizer:
"Synthesize findings across all datasets. Identify the 5 most
significant patterns. Rank by statistical significance and
potential public impact. Draft 3-sentence executive summary
per finding written for general American audience."
```

### Phase 5 — Report Generation

**Toolchain: Quarto** (best for data reports with embedded figures/tables)

```bash
# Install Quarto on VPS
curl -LO https://quarto.org/download/latest/quarto-linux-amd64.deb
dpkg -i quarto-linux-amd64.deb

# Report structure
/srv/analysis/report/
├── index.qmd              # main report
├── 01-executive-summary.qmd
├── 02-methodology.qmd
├── 03-findings.qmd        # auto-generated from agent output
├── 04-statistical-appendix.qmd
├── 05-chain-of-custody.qmd  # hashes, sources, audit log
├── _quarto.yml            # config: HTML + PDF output
└── figures/               # matplotlib/seaborn outputs
```

```yaml
# _quarto.yml
project:
  type: website

format:
  html:
    theme: cosmo
    toc: true
    embed-resources: true
  pdf:
    documentclass: report
    toc: true

website:
  title: "Annual Cybersecurity Threat Report [YEAR]"
  navbar:
    left:
      - text: "Report"
        href: index.qmd
      - text: "Data & Methods"
        href: 02-methodology.qmd
      - text: "Chain of Custody"
        href: 05-chain-of-custody.qmd
```

### Phase 6 — Publication + Immutable Archive

```bash
#!/bin/bash
# publish.sh — full publication pipeline

REPORT_DIR="/srv/analysis/report/_site"
SITE_DIR="/srv/web/public/report"
YEAR=$(date +%Y)

# 1. Build report
cd /srv/analysis/report && quarto render

# 2. Copy to web (auto-deployed by Caddy)
cp -r $REPORT_DIR $SITE_DIR/$YEAR

# 3. Add to IPFS
REPORT_CID=$(docker exec ipfs ipfs add -r --quieter $REPORT_DIR)
echo "IPFS CID: $REPORT_CID"

# 4. Pin locally + remote (Pinata/Web3.Storage for persistence)
docker exec ipfs ipfs pin add $REPORT_CID

# 5. Create manifest of all source hashes
psql custody analyst -c "
  SELECT sha256, filename, source, ingested_at
  FROM custody_log ORDER BY ingested_at
" --csv > manifest-$YEAR.csv

MANIFEST_HASH=$(sha256sum manifest-$YEAR.csv | cut -d' ' -f1)
REPORT_HASH=$(sha256sum $REPORT_DIR/index.html | cut -d' ' -f1)

# 6. Anchor to Bitcoin via OpenTimestamps
ots stamp manifest-$YEAR.csv        # creates manifest-$YEAR.csv.ots
ots stamp $REPORT_DIR/index.html    # creates index.html.ots

# OpenTimestamps upgrades .ots proof to include Bitcoin tx after ~1 hour:
# ots upgrade manifest-$YEAR.csv.ots

echo "Published:"
echo "  Clearweb: https://yoursite.com/report/$YEAR"
echo "  IPFS:     https://ipfs.io/ipfs/$REPORT_CID"
echo "  Bitcoin:  pending OTS confirmation (~1 hour)"
echo "  Manifest hash: $MANIFEST_HASH"
```

---

## 6. Relevant Subagents for This Sprint

From `awesome-claude-code-subagents`:

| Agent | Role in Sprint |
|---|---|
| `agent-organizer` | Orchestrates the full pipeline; spawns sub-tasks |
| `data-analyst` | Per-dataset profiling and descriptive stats |
| `data-scientist` | Cross-dataset correlation, significance testing |
| `research-analyst` | Narrative findings, structured investigation reports |
| `knowledge-synthesizer` | Unifies findings into coherent narrative |
| `workflow-orchestrator` | Manages multi-step analysis pipeline state |
| `documentation-engineer` | Plain-language sections for public report |
| `git-workflow-manager` | Manages report repo commits and versioning |

**Install all at once:**
```bash
# After Claude Code is installed on VPS:
# Go to ~/.claude/agents/ and add each agent's CLAUDE.md definition
# from: https://github.com/VoltAgent/awesome-claude-code-subagents/tree/main/categories
```

---

## 7. GitHub + Claude Code (Your Second Question)

To use Claude Code on your existing GitHub repo from the VPS:

```bash
# On VPS — authenticate GitHub
gh auth login          # follow prompts, choose SSH

# Clone your repo
gh repo clone YOUR_USER/YOUR_REPO /srv/web

# Set up Claude Code in the project
cd /srv/web
claude                 # launches Claude Code in this directory

# Claude Code will read your codebase and you can ask it to:
# - "Fix the bug in X"
# - "Add a new section to the report page"
# - "Create a new page for [topic]"
# - "Update styles in Y"
# Claude Code will write code, run tests, and commit for you
```

**Add these to your repo** for best results:
```bash
# CLAUDE.md — project-specific rules Claude reads automatically
# .claudeignore — exclude node_modules, build artifacts, secrets
```

---

## 8. OpenClaw — Mobile Command Center

Once OpenClaw is running on the VPS, you can send commands from your phone:

```
You (Telegram): analyze the CISA KEV dataset for trends
OpenClaw → Claude Code (data-analyst agent) → runs analysis on VPS
Claude → Telegram: "Found 3 significant trends: ..."

You: write the executive summary section
Claude → drafts summary in /srv/analysis/report/01-executive-summary.qmd

You: publish the report
Claude → runs publish.sh → returns IPFS CID + clearweb URL
```

---

## 9. Quick-Start Checklist

- [ ] Provision CPX31 on Hetzner, Debian 12, add SSH key
- [ ] Security harden: UFW, fail2ban, non-root user
- [ ] Install Docker, docker-compose, git, gh, claude CLI
- [ ] `gh auth login` — connect to GitHub
- [ ] Clone website repo to `/srv/web`
- [ ] Stand up Docker Compose stack (Caddy + IPFS + Postgres + Analysis)
- [ ] Configure Caddy: your domain → `/srv/web`
- [ ] Install and configure OpenClaw (Telegram channel)
- [ ] Install subagents to `~/.claude/agents/`
- [ ] Rsync data corpus to `/srv/analysis/corpus/`
- [ ] Run `ingest_all.py` — hash all files, populate custody log
- [ ] Launch analysis sprint via OpenClaw
- [ ] Build report with Quarto
- [ ] Run `publish.sh` → clearweb + IPFS + Bitcoin timestamp

---

## 10. Data Cog Skill

The `data-cog` skill is installable via Claude Code's skill system. Once on the VPS:

```bash
# In Claude Code, install via:
/install-skill data-cog
# or check: https://github.com/anthropics/claude-code-skills
```

It provides structured data analysis workflows integrated directly into Claude Code sessions,
complementing the standalone subagents above.

---

*Generated: 2026-03-02 | Stack: Debian 12 + Docker + Caddy + IPFS + OpenTimestamps + Claude Code*
