# Plan: Data Ingestion Sprint 1 + ZimaBoard Infrastructure Guide

## Context

Pipeline phases 1-5 (AUDIT through CURATE) are complete: 321K+ tabular rows cleaned, 4,144 Gemini vision rows extracted, evidence tiered into T1-T4. But only 3-5 of 28 data sources have been fully processed. The INGESTION-PLAN.md defines 4 sprints across 28 sources — Sprint 1 (Core Evidence: Treasury/FEMA/China) is next.

Separately, the user wants a ZimaBoard 2 setup guide for: hosting this project, self-hosted web archiving (ArchiveBox), OpenClaw AI collaboration, and remote access to a friend's AI workstation.

---

## Part 1: Data Ingestion — Sprint 1 via `/data-ingest`

### What Gets Ingested

Sprint 1 = highest evidentiary value sources (per `docs/INGESTION-PLAN.md`):

| ID | Source | Format | Hypothesis | What We Learn |
|----|--------|--------|------------|---------------|
| T1 | `treasuryLDAP.xlsx` | XLSX | H1, H4 | Admin access patterns, permission escalation |
| T2 | `1-Treasury-cert-South-Korea-China.xlsx` | XLSX | H3, H4 | Foreign CA access to Treasury PKI |
| T10 | `Jan-Feb-SuddenlyAppearedFEMAmachines.csv` | CSV | H1 | 43 FEMA machines temporal smoking gun |
| T11 | `sectoranalysis.csv` | CSV | H3, H4 | Sector-Analysis direct connections |
| T12 | `ukraine-same-certs.csv` | CSV | H3, H4 | Ukraine cert overlap |
| T13 | `ukr-history_158.178.157.169.csv` | CSV | H3, H4 | Ukraine IP history |

**Cost: $0** (all local extraction via openpyxl/pandas, zero API calls)

### Execution Steps

1. **Invoke `/data-ingest`** — assembles the 9-agent team (Orchestrator, Ingestor, Hash Guardian, Cleaner, Transformer, Stat Analyst, Evidence Assessor, Evidence Curator, AI Engineer)

2. **Phase 1 — AUDIT** (`/data-ingest --audit`)
   - Read-only inventory of T1, T2, T10-T13 source files
   - SHA-256 hash all inputs via `scripts/coc.py`
   - Log FSL entries in `forensic/forensic-script-log.md`
   - Output: `scripts/audit_results/sprint1_audit.json`

3. **Phase 2 — EXTRACT** (`/data-ingest --extract`)
   - T1, T2: `openpyxl` extraction → JSON
   - T10-T13: `pandas` CSV read → JSON
   - Output: `scripts/audit_results/treasury_extracted.json`, `fema_extracted.json`, etc.
   - Follow naming convention: `{source}_{phase}_{descriptor}.json`

4. **Phase 3 — CLEAN** (`/data-ingest --clean`)
   - Normalize dates, IPs, domains
   - Dedup against existing `cleaned_tabular.json` (321K rows)
   - Output: merged into existing cleaned pipeline or new `sprint1_cleaned.json`

5. **Phase 4 — TRANSFORM + ANALYZE** (`/data-ingest --analyze`)
   - Cross-reference with evidence_manifest.json (1,077 items)
   - Tag by hypothesis (H1-H5)
   - Stat Analyst: pre-registered tests on FEMA temporal clustering, cert overlap Fisher's exact
   - Output: `sprint1_transformed.json`, `docs/treasury-stat-analysis.md`

6. **Phase 5 — ASSESS + CURATE** (`/data-ingest --assess`)
   - Score on 5 dimensions (authenticity, reliability, relevance, corroboration, timeliness)
   - Update evidence tiers (may promote new T1 smoking guns)
   - Output: updated `evidence_tiers/` files

7. **Post-Sprint**
   - Build Treasury LDAP Explorer dashboard (HTML, D3 tree visualization)
   - Build Sector-Analysis cert overlap dashboard (Venn diagram + IP map)
   - Update `report.html` with findings
   - Run `admin-sync` agent for admin panel coverage
   - Git commit per completed step

### Key Files Modified/Created

- `forensic/forensic-script-log.md` — new FSL entries
- `scripts/audit_results/sprint1_*.json` — extraction outputs
- `scripts/audit_results/evidence_tiers/*.json` — updated tiers
- `treasury-ldap-explorer.html` — new dashboard (Phase 4: DASHBOARD)
- `sector-analysis-certs.html` — new dashboard
- `index.html` — nav links to new dashboards
- `admin.html` + `scripts/api_server.py` — admin coverage

---

## Part 2: ZimaBoard 2 Setup Guide

### Deliverable

Create `docs/zimaboard-setup-guide.md` — a practical setup guide covering 5 use cases:

### Guide Structure

#### Section 1: Initial Setup (Hardware Already In Hand)
- Connect power + Ethernet → ZimaOS auto-boots from eMMC
- Find device at https://find.zimaspace.com/ or router DHCP list
- Install Windows ZimaClient from https://find.zimaspace.com/
- Pair via Settings > Network > Network ID
- Add SATA SSD for project storage (project is ~500MB code + 2.5GB rawdata)

#### Section 2: Host CyberTemplate Project
- Docker: Install Caddy + Python containers via ZimaOS App Store
- Git clone repo → configure `server.py` (port 5000) + `api_server.py` (port 8765)
- Caddy reverse proxy config (HTTPS, auto-certs)
- Optional: PostgreSQL container for audit logs

#### Section 3: ArchiveBox for Web Archiving
- Install ArchiveBox via Docker (one-click in ZimaOS app store or `docker-compose`)
- Configure: auto-archive URLs from WebArchive exports, bookmark imports
- Integration: pipe ArchiveBox exports into CyberTemplate evidence pipeline
- Colleague sharing: ArchiveBox web UI accessible on local network
- Sources: [ArchiveBox GitHub](https://github.com/ArchiveBox/ArchiveBox), [archivebox.io](http://archivebox.io/)

#### Section 4: OpenClaw AI Collaboration (Both Use Cases Documented)
- Install: `npm install -g openclaw@latest` → `openclaw onboard`
- Or Docker Compose deployment via ZimaOS
- Configure gateway for team access (ACP remote gateway)
- **Use Case A — Shared Investigation Agents:**
  - Run multi-agent workflows (researcher, analyst, writer) on ZimaBoard
  - Colleagues connect to shared OpenClaw gateway via Tailscale
  - Each colleague gets their own agent persona with shared context
- **Use Case B — Remote AI via Friend's GPU:**
  - OpenClaw on ZimaBoard as gateway/coordinator
  - Tailscale tunnel to friend's AI workstation for model inference
  - ZimaBoard handles orchestration, friend's GPU handles heavy compute
  - Configure OpenClaw to use remote Ollama/vLLM endpoint
- Limitation: A2A is experimental as of early 2026; single-user is stable, multi-user via ACP gateway is the practical path
- Sources: [OpenClaw GitHub](https://github.com/openclaw/openclaw), [DigitalOcean guide](https://www.digitalocean.com/resources/articles/what-is-openclaw)

#### Section 5: Remote Access to Friend's AI Workstation
- **Tailscale** (recommended): Zero-config WireGuard VPN
  - Install Tailscale on ZimaBoard + friend's Windows AI workstation
  - Both join same tailnet → direct P2P encrypted connection
  - RDP: Enable Remote Desktop on friend's machine → connect via Tailscale IP
  - No port forwarding, no router config needed
- Alternative: ZimaClient built-in remote access (P2P, auto-configured)
- For AI workloads: SSH tunnel to friend's GPU machine for model inference
- Sources: [Tailscale homelab](https://tailscale.com/use-cases/homelab), [Tailscale RDP docs](https://tailscale.com/docs/solutions/access-remote-desktops-using-windows-rdp), [ZimaBoard + Tailscale guide](https://dev.to/hugovalters/my-bulletproof-home-lab-with-zimaboard-redundant-networks-kasm-tailscale-vpn-4o31)

#### Section 6: Network Architecture Diagram
- ASCII or Excalidraw diagram showing:
  - ZimaBoard 2 (home) → Tailscale → Friend's AI workstation
  - ZimaBoard services: CyberTemplate, ArchiveBox, OpenClaw gateway
  - Windows ZimaClient → ZimaBoard (local + remote access)
  - Colleagues → ArchiveBox web UI (local network or Tailscale)

---

## Verification

### Data Ingestion
- After each extraction: validate row counts, check for nulls, compare against INGESTION-PLAN.md estimates
- After transform: verify hypothesis tagging coverage (should flag >80% of rows)
- After curate: check if any new T1 smoking guns were promoted
- Dashboard: start dev server, verify all tabs render, zero console errors, screenshot proof

### ZimaBoard Guide
- Review guide for completeness against all 5 use cases
- Verify all URLs/links are valid
- Ensure Docker commands are accurate for ZimaOS/CasaOS environment

---

## Execution Order

1. Invoke `/data-ingest` skill to assemble the agent team
2. Run Sprint 1 ingestion (T1, T2, T10-T13) through full pipeline
3. Build Treasury dashboards (LDAP explorer + China certs)
4. Write `docs/zimaboard-setup-guide.md`
5. Admin-sync for new features
6. Commit all work
