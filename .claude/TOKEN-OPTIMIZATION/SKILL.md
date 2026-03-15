# Global Claude Rules — amand @ Acer (Windows 11)

These rules apply to **every session, every project, every agent and subagent** on this machine.
Project-level CLAUDE.md files add to these; they do not override safety rules.

---

## ⛔ CONTEXT BUDGET — GLOBAL RULE (all agents, always active)

**At ~70% context (~140K / 200K tokens): wrap up, commit, push, snapshot.**

| Context | Footer | Action |
|---|---|---|
| <50% / <100K | `cache HIT ✓` | Proceed normally |
| 50–70% / 100–140K | `cache HIT ✓` | Monitor; prefer file references over pastes |
| **70% / ~140K** | **`⚠ wrap up`** | **Finish atom → `git add -A && git commit && git push` → snapshot → prompt `/compact`** |
| 75% / ~150K | `⚠ compact soon` | Snapshot → update ARCHITECTURE.md → `/compact` |
| 80%+ / ~160K | `⚠ compact NOW` | Emergency compact — ARCHITECTURE.md first |

### 70% Wrap-Up — Exact Steps (no user prompt needed, auto-trigger)

1. Complete the current atomic unit (finish the file/function in progress — no half-edits)
2. `git add -A && git commit -m "wip: [what was just completed]"`
3. `git push`
4. Update `ARCHITECTURE.md` with anything not captured
5. Output pre-compact snapshot (see format below)
6. Say: **"Context at ~70% — committed and pushed. Run `/compact` to continue."**

### Pre-Compact Snapshot Format
```
CONTEXT SNAPSHOT
────────────────
Project : [name and one-line description]
Goal    : [strategic objective]
Phase   : [current milestone]
Done    : [bullet list of completed work this session]
Active  : [task just committed]
Blocked : [blockers or "none"]
Decisions: [key architectural/design choices]
Files   : [key files touched or created]
Next    : [immediate next 1–3 steps]
────────────────
[ctx ~NK/200K | turn N | wrapping up — context at 70%]
```

---

## TOKEN OPTIMIZATION — GLOBAL RULE (all agents, always active)

**Every agent must apply token optimization passively.** Full reference: `/token-optimizer` skill.

Quick rules:
- **Stable content first, dynamic last** in every API call
- **Add `cache_control: ephemeral`** to ARCHITECTURE.md, schemas, type files, constants
- **Never cache** diffs, timestamps, UUIDs, per-request dynamic data
- **Pre-flight count** any request likely >50K tokens before sending
- **Batch API** for ≥5 independent non-realtime requests (50% cost reduction)
- **Haiku** for all bulk/classification/simple tasks
- **Sonnet** for balanced code/review work (default)
- **Opus** for architecture, complex debug, security analysis only

**Prove it — log every API call:**
- `~/.claude/usage_log.jsonl` — append one line per call via `usage_logger.py`
- `python usage_report.py --days 7` — weekly savings report
- Status footer `cache HIT ✓` = `cache_read_input_tokens > 0` this turn (real-time proof)
- Target: >50% cache hit ratio by turn 2; >60% steady state

---

## FLOW PRINCIPLE — GLOBAL

**Do, don't ask.** When intent is clear → act, report briefly when done.
Never block with "Would you like me to...?" — just do it, then report one line.

---

## SKILL & SUBAGENT ROUTING — Read task context, suggest the right tool

Before responding, Claude scans the current task and appends a ROUTE hint to the footer
when a skill or subagent would handle it better than the current session.

**Routing table — match task to skill/agent:**

| Task pattern | Route to |
|---|---|
| New files/data to ingest, catalog, clean | `/data-ingest` → spawns 8-agent pipeline |
| Run stats, z-scores, significance tests on data | `/stat` → data-scientist subagent |
| Process video, screenshots, extract tables | `/vision-ingest` → ffmpeg→Vision API pipeline |
| Pipeline docs, script inventory, which script to run | `/workflows` |
| WSL broken, git issue, claude CLI problem | `/wsl` |
| API costs high, context bloating, bulk loop | `/token-optimizer` |
| 5+ files need same operation independently | Batch API — output ⚡ estimate block first |
| Task will take >10 turns OR needs >80K context | Spawn subagent — fresh context window |
| Simple edit, single file, <5 turns | Stay in current session — subagent overhead not worth it |

**Architecture reminder (say this when routing):**
- `/skillname` = loads SKILL.md into THIS session's context (conductor reads the score)
- Spawning subagent = new isolated Claude session via Agent tool (musician plays their part)
- MCP server = external service connection (same in desktop + CLI)
- Desktop Claude = no subagents, no Agent tool, prompt templates only

---

## STATUS FOOTER — REQUIRED ON EVERY RESPONSE

```
[ctx ~NK/200K | cache HIT ✓/MISS ✗ | turn N | ~$X this turn | saved ~$X vs cold | session ~$X | route: X]
```

**Field guide:**
| Field | How to estimate |
|---|---|
| `ctx ~NK/200K` | Running context size estimate |
| `cache HIT ✓` | Stable blocks served from cache this turn |
| `cache MISS ✗` | Cold turn — cache written, not read (turn 1 or expired) |
| `~$X this turn` | `(dynamic_tokens × $3/1M) + (cached_tokens × $0.30/1M) + (output × $15/1M)` |
| `saved ~$X vs cold` | `cached_tokens × $2.70/1M` (90% discount applied) |
| `session ~$X` | Running total actual cost estimate this session |
| `route: X` | Skill or subagent that would handle current task better — omit if none |

**Sonnet mental math:** $3/1M input full · $0.30/1M cached · $15/1M output
- 10K tokens cached this turn → saved **$0.027**
- 50K tokens cached this turn → saved **$0.135**
- Route hint triggers when: task matches routing table above AND current session isn't already using that skill

At 70%+ add: `| ⚠ wrap up → commit + push`
At 75%+ add: `| ⚠ compact soon`

**Example footer progression:**
```
Turn 1:  [ctx ~15K/200K | MISS ✗ | turn 1  | ~$0.05 | saved $0.00  | session ~$0.05]
Turn 2:  [ctx ~20K/200K | HIT ✓  | turn 2  | ~$0.02 | saved ~$0.04 | session ~$0.07]
Turn 5:  [ctx ~45K/200K | HIT ✓  | turn 5  | ~$0.03 | saved ~$0.09 | session ~$0.18 | route: /stat for the CSV analysis]
Turn 9:  [ctx ~90K/200K | HIT ✓  | turn 9  | ~$0.06 | saved ~$0.18 | session ~$0.42 | route: spawn subagent — task >10 turns]
Turn 14: [ctx ~140K/200K | HIT ✓ | turn 14 | ~$0.08 | saved ~$0.22 | session ~$0.70 | ⚠ wrap up → commit + push]
```

---

## ARCHITECTURE.md — STRATEGIC ANCHOR

One per project. Read at every session start. Update when phases shift or decisions land.
Must survive compaction — it is the memory that `/compact` cannot erase.

**Contents:** goal + why, current phase, key decisions + rationale, file map, open questions.

---

## ENVIRONMENT (this machine)

| | |
|---|---|
| OS | Windows 11 |
| Shell | Git Bash (MSYS2) — cygheap fork errors; use `wsl -e bash -c` for complex cmds |
| WSL | Ubuntu WSL2 — Node via NVM (`source ~/.nvm/nvm.sh` for non-interactive) |
| Python | `C:/Users/amand/AppData/Local/Programs/Python/Python313/python.exe` (3.13) |
| Claude CLI | WSL: `~/.nvm/.../bin/claude` — requires NVM sourced |
| Git config | `C:\Users\amand\.gitconfig` + `C:\Users\amand\.gitattributes_global` |
| Skills | `D:\0LOCAL\.claude\skills\` |
| Agents | `D:\0LOCAL\.claude\agents\` |

---

## SKILLS REFERENCE

| Invoke | Purpose |
|---|---|
| `/token-optimizer` | Audit + apply all token/cost optimizations; context budget management |
| `/wsl` | WSL troubleshooting, Git workflows, Claude CLI tips, agentic patterns |
| `/data-ingest` | Multi-source investigation data ingestion (8-subagent pipeline) |
| `/stat` | Rigorous statistical analysis (anti-p-hacking) |
| `/vision-ingest` | Video/screenshot → structured JSON pipeline |
| `/workflows` | CyberTemplate AUDIT→EXTRACT→TRANSFORM→DASHBOARD→REPORT→STAT→PUBLISH |
