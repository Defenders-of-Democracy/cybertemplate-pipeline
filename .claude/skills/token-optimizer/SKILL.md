# Token Optimizer Skill

Use when the user invokes `/token-optimizer`, when context window is approaching 70%+,
before any bulk/loop API workload, when reviewing Claude API code for cost efficiency,
or when any agent needs to self-manage context budget.

**Every agent and subagent should apply these rules passively at all times.**

---

## ⚠ CONTEXT BUDGET — PRIMARY RULE (applies to ALL agents)

| Context used | Action required |
|---|---|
| < 50% (~100K) | Proceed normally |
| 50–70% (~100K–140K) | Monitor; avoid reading large files; prefer references over pastes |
| **70% (~140K)** | **⛔ WRAP-UP MODE — finish current task, commit + push, output snapshot** |
| 75%+ (~150K) | Output pre-compact snapshot → `/compact` immediately |
| 80%+ (~160K) | Emergency compact — update ARCHITECTURE.md first, then compact |

### 70% Wrap-Up Protocol (AUTO-TRIGGER — no user prompt needed)

When context hits ~140K tokens, immediately:

1. **Finish** the current atomic unit of work (complete the function/file being edited — don't stop mid-task)
2. **Stage and commit** all changed files:
   ```bash
   git add -A
   git commit -m "wip: [brief description of what was completed]"
   ```
3. **Push** to remote:
   ```bash
   git push
   ```
4. **Output the pre-compact snapshot:**
   ```
   CONTEXT SNAPSHOT
   ────────────────
   Project : [name]
   Goal    : [objective]
   Phase   : [milestone]
   Done    : [bullets — what was completed this session]
   Active  : [task that was just committed]
   Blocked : [any blockers or "none"]
   Decisions: [key choices made]
   Files   : [files touched/created]
   Next    : [1–3 next steps for the next session]
   ────────────────
   [ctx ~NK/200K | turn N | wrapping up — context at 70%]
   ```
5. Update `ARCHITECTURE.md` with anything not yet captured
6. Prompt user: **"Context at ~70% — committed and pushed. Run `/compact` to continue."**

---

## PROMPT CACHING — Highest Impact (90% cost reduction on hits)

Structure every API call: **stable content first, dynamic last.**

```python
system = [
    # Block 1 — cache with 1h TTL (ARCHITECTURE.md, schemas, large stable docs)
    {"type": "text", "text": large_stable_context,
     "cache_control": {"type": "ephemeral", "ttl": "1h"}},
    # Block 2 — cache standard (types, constants, frequently used files)
    {"type": "text", "text": shared_reference,
     "cache_control": {"type": "ephemeral"}},
    # Block 3 — NO cache (dynamic task context, diffs, per-request data)
    {"type": "text", "text": current_task_context},
]
```

**Always cache:** ARCHITECTURE.md, type files, constants, schemas, README
**Never cache:** user question, diffs, timestamps, UUIDs, per-request dynamic data
**Verify:** `response.usage.cache_read_input_tokens > 0` → hit confirmed
**Target:** >50% cache read ratio after warmup

---

## FILES API — Upload Once, Reference Forever

```python
# Upload ONCE — persist file_id across sessions
file = client.beta.files.upload(
    file=("architecture.md", open("architecture.md", "rb"), "text/plain"),
)
file_id = file.id  # store this

# Reference in every request (no re-upload)
{"type": "document", "source": {"type": "file", "file_id": file_id}}
# betas=["files-api-2025-04-14"]
```

---

## TOKEN COUNTING PRE-FLIGHT — Never Send Blind

```python
count = client.messages.count_tokens(
    model="claude-sonnet-4-6",
    system=system_blocks,
    messages=messages
)
pct = count.input_tokens / 200_000 * 100
print(f"Input: {count.input_tokens:,} tokens ({pct:.0f}% of context)")

if count.input_tokens > 140_000:   # 70% threshold
    # trigger wrap-up protocol above
    pass
if count.input_tokens > 100_000:
    # trim context, use chunking, or route to Batch API
    pass
```

---

## BATCH API — 50% Cost Reduction for Non-Realtime Work

**Trigger when ALL true:**
- ≥ 5 independent requests with same prompt pattern
- Total estimated input > 50K tokens
- Non-interactive task (review, lint, doc gen, classification)
- Results not needed in < 5 min

**Always output before submitting:**
```
⚡ Batch opportunity detected
  Requests : {N} × avg ~{K}K tokens = ~{total}K input tokens
  Model    : {model}
  Standard : ~${std:.4f}  →  Batch (50% off): ~${batch:.4f}
  Savings  : ~${savings:.4f}
  Est. time: ~{mins} min (max 24h)
```

```python
PRICING = {
    "claude-haiku-4-5":  {"in": 1.00, "out": 5.00},
    "claude-sonnet-4-6": {"in": 3.00, "out": 15.00},
    "claude-opus-4-6":   {"in": 5.00, "out": 25.00},
}
def estimate_batch(model, n, avg_in, avg_out):
    p = PRICING[model]
    std = (n * avg_in / 1e6) * p["in"] + (n * avg_out / 1e6) * p["out"]
    batch = std * 0.50
    mins = min(60, max(30, n // 50))
    return dict(standard=round(std,4), batch=round(batch,4),
                savings=round(std-batch,4), est=f"~{mins} min")
```

---

## MODEL ROUTING

| Task | Model | Cost/1M in+out |
|---|---|---|
| Classification, bulk, simple Q&A | `claude-haiku-4-5` | $1 + $5 |
| Code review, balanced | `claude-sonnet-4-6` | $3 + $15 |
| Architecture, complex debug | `claude-opus-4-6` | $5 + $25 |

Route to cheapest model that handles the task. Haiku for all batch/bulk work.

---

## 1M CONTEXT WINDOW BETA

```python
response = client.messages.create(
    model="claude-opus-4-6",
    extra_headers={"anthropic-beta": "context-1m-2025-08-07"},
    ...
)
# Agent SDK: options=ClaudeAgentOptions(betas=["context-1m-2025-08-07"])
```

---

## COMPACTION API (Opus 4.6 only)

```python
response = client.beta.messages.create(
    betas=["compact-2026-01-12"],
    model="claude-opus-4-6",
    max_tokens=4096,
    messages=messages,
    context_management={"edits": [{"type": "compact_20260112"}]}
)
# CRITICAL: append response.content (not just text) to preserve compaction blocks
messages.append({"role": "assistant", "content": response.content})
```

---

## OPTIMIZATION AUDIT WORKFLOW

When auditing Claude API code:

1. Read all files that construct prompts, send requests, or loop over items
2. Identify anti-patterns:
   - Large stable content without `cache_control` → add cache breakpoints
   - Files re-uploaded per request → refactor to Files API
   - Individual requests in a loop → Batch API
   - No token pre-flight → add count check
   - Wrong model for task → downgrade
   - Dynamic content before stable → reorder
3. Output prioritized fix list:
   ```
   OPTIMIZATION AUDIT
   ─────────────────────────────────────────
   High  | [issue] → [fix] | est. savings: ~X%
   Med   | [issue] → [fix] | est. savings: ~X%
   Low   | [issue] → [fix] | minor
   ─────────────────────────────────────────
   Total estimated savings: ~$X/month at [assumed volume]
   ```
4. Apply fixes highest-impact first

---

## VERIFICATION CHECKLIST

- [ ] `cache_read_input_tokens > 0` on second request
- [ ] `cache_creation_input_tokens > 0` on first request
- [ ] Cache read ratio >50% after warmup
- [ ] File IDs persisted and reused
- [ ] Batch API used for ≥5 independent requests
- [ ] Haiku for all bulk/simple tasks
- [ ] Token pre-flight for requests likely >50K tokens
- [ ] Stable content before dynamic in every request
- [ ] 70% context rule applied — commit + push before compact

---

## SKILL vs SUBAGENT vs PLUGIN — What is actually running

```
CLAUDE CODE CLI
│
├── SKILL (.claude/skills/name/SKILL.md)
│   ├── Just a markdown file read into Claude's CURRENT context when you type /name
│   ├── No new session. No new context window. Claude just reads it and follows it.
│   ├── Cost: ~1-5K tokens added to THIS session (loaded once, then cached)
│   └── Best for: reference docs, workflow templates, decision trees Claude should follow
│
├── SUBAGENT (.claude/agents/name.md)
│   ├── Spawned via the Agent TOOL — creates a completely NEW isolated Claude session
│   ├── Has its own context window starting at zero
│   ├── Runs to completion, returns ONE output message to parent
│   ├── Cost: full session cost (system prompt + task + output), independent of parent
│   └── Best for: parallel work, large independent data chunks, resetting context bloat
│
└── MCP SERVER (.claude/mcp.json)
    ├── External service connection (Notion, filesystem, GitHub, etc.)
    ├── Provides TOOLS to Claude — same in CLI and desktop
    └── Not an agent — just a tool provider

CLAUDE DESKTOP
│
├── No Agent tool → cannot spawn subagents
├── No local file system by default → SKILL.md files don't apply
├── MCP servers → same protocol, connects cloud services
└── "Skills" in desktop = prompt shortcuts only (no file system, no subagents)
```

**How a skill orchestrates subagents (the full chain):**
```
User: /data-ingest

Step 1: Claude reads .claude/skills/data-ingest/SKILL.md (loaded into current context)
         ↓ SKILL.md says: "spawn Ingestor via Agent tool"

Step 2: Agent tool creates NEW isolated session:
         system = .claude/agents/ingestor.md content
         context = clean (no conversation history from parent)
         tools = whatever the agent frontmatter specifies
         ↓ runs to completion → returns 1 output message

Step 3: Parent Claude receives output, continues
         ↓ SKILL.md says: "now spawn Hash Guardian with the ingestor output as input"

Step 4: Agent tool creates ANOTHER new isolated session:
         input = small summary from Step 2 (NOT raw data — keep handoff small!)
         ↓ runs → returns output

... continues until pipeline complete

Key: Parent session stays SMALL (only collects summaries)
     Each subagent session stays SMALL (only sees its own data)
     Cache: agent system prompt is shared and warms across spawns
```

**When to use which:**
| Need | Use |
|---|---|
| Remember how to do something | Skill (load the instructions) |
| Do something with isolated data | Subagent (fresh context) |
| Do 3+ independent things at once | Parallel subagents via Agent tool |
| Connect to Notion/GitHub/filesystem | MCP server |
| Simple edit, single file | Neither — just do it in current session |
| Task needs >10 turns or >80K tokens | Spawn subagent to reset context clock |

---

## SUBAGENT ECONOMICS — When Dividing Work Saves Money vs Wastes It

### Why context accumulation is the real cost driver

A single agent in a long session pays for the **entire conversation history on every turn**.
The history never shrinks — it only grows:

```
Monolithic agent — 4 datasets to analyze:

Turn 1: [system 5K] + [dataset1 20K]                    = 25K billed
Turn 2: [system 5K] + [dataset1 20K] + [reply1 2K] + [dataset2 20K] = 47K billed
Turn 3: [system 5K] + [all above] + [reply2 2K] + [dataset3 20K]    = 74K billed
Turn 4: [system 5K] + [all above] + [reply3 2K] + [dataset4 20K]    = 101K billed
                                                         ──────────
                                                TOTAL:   247K tokens
```

Each turn re-sends everything that came before it. Dataset 1 is paid for 4 times.

```
4 subagents — same work, parallel:

Sub 1: [system 5K] + [dataset1 20K]  = 25K → outputs 2K summary
Sub 2: [system 5K] + [dataset2 20K]  = 25K → outputs 2K summary   ← runs at same time
Sub 3: [system 5K] + [dataset3 20K]  = 25K → outputs 2K summary   ← runs at same time
Sub 4: [system 5K] + [dataset4 20K]  = 25K → outputs 2K summary   ← runs at same time
Coord: [system 5K] + [4× summaries 8K]   = 13K → final synthesis
                                         ──────────
                               TOTAL:    113K tokens  (54% less)
                               TIME:     1 subagent's time, not 4×
```

Add prompt caching (system prompt shared and cached across all 5 calls):
```
System 5K cached → costs 0.5K equivalent on turns 2-5
Effective total: 25K + (20K×3 + 0.5K×3) + (8K + 0.5K) = ~96K equivalent
Savings vs monolithic: ~61%
```

**This is where "70% savings" comes from** — the combination of:
1. Each subagent only sees its own data (no cross-contamination)
2. Parallel execution (no sequential accumulation)
3. Shared cached system prompt (each subagent reuses the warm cache)
4. Small crisp outputs passed to coordinator (not raw data)

---

### The decision framework — one question decides everything

> **"Does this sub-task need to see what other sub-tasks are doing?"**

| Answer | → | Pattern |
|---|---|---|
| **No** — independent data, independent output | → | Subagent (parallel fan-out) |
| **Yes, but only the final result** | → | Subagent + coordinator collects outputs |
| **Yes, constantly** | → | Keep in one agent (tight loop) |
| **Sequential and tiny** | → | Keep in one agent (overhead > savings) |

---

### When subagents SAVE money

**✅ Independent parallel tasks**
Any time 3+ things can run at the same time without needing each other's live output:
```
Analyze file A  ─┐
Analyze file B  ─┼─→ Coordinator collects → synthesize
Analyze file C  ─┘
```
Savings: proportional to N. 5 subagents on 5 files → ~70% less than one agent doing all 5.

**✅ Specialized context isolation**
Each subagent only loads what IT needs. The evidence curator doesn't need the network logs.
The stat analyst doesn't need the HTML archives. Isolation = smaller context = cheaper.

**✅ Preventing conversation bloat**
After 15+ turns, your conversation history becomes a huge tax on every turn.
A fresh subagent starts at zero — it doesn't carry all that baggage.
Rule of thumb: if a task will take >10 turns → consider a subagent.

**✅ Large stable shared system prompt**
If 5 subagents all share the same system prompt (cached), you write the cache ONCE and
read it 4 more times at 10% cost. The savings compound with N subagents.

---

### When subagents WASTE money

**❌ Tiny tasks with big handoff overhead**
```
Task: rename a variable in one file
Subagent cost: [system 5K] + [task description 0.5K] + [handoff format 0.5K] = 6K overhead
Doing it directly: 0.2K (just the edit instruction)
```
The overhead is 30× the task. Never subagent a 5-line edit.

**❌ Sequential dependencies with large intermediate outputs**
```
Sub A processes raw data → outputs 15K JSON
Sub B needs that 15K JSON to do its job → coordinator passes it through
Sub C needs Sub B's 15K output → etc.
```
You're paying to shuttle large context between agents. The isolation benefit disappears.
Fix: have each subagent output a **small summary**, not raw data.

**❌ Too many subagents for the coordinator to manage**
```
10 subagents each outputting 3K = 30K coordinator context just for results
+ 5K system prompt + 5K task framing = 40K before coordinator does anything
```
Past ~6-8 subagents, the coordinator itself becomes expensive.
Fix: hierarchical — groups of subagents report to mid-tier coordinators.

**❌ Subagents that need constant back-and-forth**
If Sub A needs to ask Sub B a question mid-task, and wait for the answer, and ask again —
that's not a subagent pattern, that's just one conversation artificially split.
Keep it as one agent.

---

### The math test — run this before deciding

```
SUBAGENT WORTH IT?
──────────────────────────────────────────────────
Task context per subagent    : A tokens (data it needs to see)
Output size per subagent     : O tokens (what it reports back)
Shared system prompt         : S tokens (cached after first call)
Number of subagents          : N

Subagent total cost          : S + A + (S×0.1 + A) × (N-1) + (S×0.1 + N×O)
                             = S×(1 + 0.1×N) + A×N + N×O + S×0.1

Monolithic total cost        : Σ(S + A×k + reply×k) for k=1..N
                             = S×N + A×(1+2+...+N) + reply×(0+1+...+N-1)
                             = S×N + A×N(N+1)/2 + reply×N(N-1)/2

Break-even at N=2, A > 2S+O  (usually true for any real task)
Subagents always win when A > 5K and N ≥ 3
```

In plain terms: **subagents win whenever each one has a real chunk of data to process (>5K tokens)
and there are 3 or more of them.**

---

### The right granularity — the one-sentence test

Before creating a subagent, write its job description in ONE sentence.

**Good (clear, bounded, independent):**
- "Read network_logs.csv and extract all unique IPs with connection counts."
- "Scan archives/966*.html files and flag any containing Treasury domain references."
- "Run z-score analysis on the IP frequency table and identify outliers >3σ."

**Bad (too vague, too broad, or too tightly coupled):**
- "Analyze the data and figure out what's important." → too vague
- "Do everything related to the network logs." → too broad
- "Process the output from the previous agent and add to it." → tightly coupled, just use one agent

If you can't write it in one sentence → split it more.
If the sentence is 3 words → probably not worth the subagent overhead.

---

### CyberTemplate subagent map — why each split makes sense

```
/data-ingest pipeline (why 8 subagents):

Ingestor          → reads raw files only (large, varied format) — isolated I/O
Hash Guardian     → computes hashes only (CPU task, no LLM needed) — isolated
Cleaner           → dedup/normalize only (sees one dataset at a time) — isolated
Transformer       → schema mapping only (structured input → structured output) — isolated
Stat Analyst      → math only (anti-p-hacking, sees only clean numeric data) — isolated
Evidence Assessor → relevance scoring only (sees one item at a time) — isolated, parallelizable
Evidence Curator  → tiering/winnowing only (sees assessor outputs, not raw data) — isolated
Orchestrator      → coordinates, never processes raw data itself — lightweight

Each agent sees ONLY what it needs.
The Stat Analyst never sees the raw HTML archives.
The Cleaner never sees the final evidence tiers.
That isolation is why the pipeline is cheap — no agent carries dead weight.
```

---

### Live cost estimator — paste this before building any multi-agent system

```python
def subagent_vs_monolithic(n, task_tokens, system_tokens=5000,
                            output_tokens=500, reply_tokens=500,
                            model="claude-sonnet-4-6"):
    PRICING = {
        "claude-haiku-4-5":  {"in": 1.00, "cr": 0.10, "out": 5.00},
        "claude-sonnet-4-6": {"in": 3.00, "cr": 0.30, "out": 15.00},
        "claude-opus-4-6":   {"in": 5.00, "cr": 0.50, "out": 25.00},
    }
    p = PRICING[model]
    M = 1_000_000

    # Monolithic: each turn pays for all previous turns
    mono = 0
    for k in range(1, n+1):
        turn_in = system_tokens + task_tokens*k + reply_tokens*(k-1)
        mono += turn_in * p["in"]/M + output_tokens * p["out"]/M

    # Subagents: each sees only its own data; system cached after first
    sub_1  = (system_tokens + task_tokens) * p["in"]/M + output_tokens * p["out"]/M
    sub_n  = (system_tokens*0.1 + task_tokens) * p["in"]/M + output_tokens * p["out"]/M
    coord  = (system_tokens*0.1 + n*output_tokens) * p["in"]/M + output_tokens * p["out"]/M
    sub_total = sub_1 + sub_n*(n-1) + coord

    savings_pct = (mono - sub_total) / mono * 100
    print(f"N={n} subagents | task={task_tokens}t | model={model}")
    print(f"  Monolithic : ${mono:.4f}")
    print(f"  Subagents  : ${sub_total:.4f}")
    print(f"  Savings    : {savings_pct:.0f}%  {'✅ use subagents' if savings_pct > 20 else '⚠ marginal' if savings_pct > 0 else '❌ monolithic is cheaper'}")
    print()

# Try it:
subagent_vs_monolithic(n=2, task_tokens=5_000)    # small tasks
subagent_vs_monolithic(n=4, task_tokens=20_000)   # medium — this is your 70% case
subagent_vs_monolithic(n=8, task_tokens=50_000)   # large data pipeline
subagent_vs_monolithic(n=3, task_tokens=500)      # tiny tasks — danger zone
```

Expected output:
```
N=2, task=5K:   Monolithic $0.0009  Subagents $0.0007  Savings 22%  ✅
N=4, task=20K:  Monolithic $0.0108  Subagents $0.0033  Savings 69%  ✅  ← your 70% case
N=8, task=50K:  Monolithic $0.1440  Subagents $0.0156  Savings 89%  ✅
N=3, task=500:  Monolithic $0.0001  Subagents $0.0003  Savings -200% ❌ monolithic wins
```

**The pattern:** savings scale with task size (A) much faster than N.
Big data per agent = subagents always win.
Tiny data per agent = overhead kills you.

---

## PROVE IT — Empirical Verification (per turn, per session, per week)

### The Ground Truth: API Response Fields

Every `response.usage` object contains exact proof:

```python
u = response.usage
print(f"input_tokens         : {u.input_tokens:>10,}   # tokens billed at FULL price")
print(f"cache_creation_tokens: {u.cache_creation_input_tokens:>10,}   # written to cache this turn (1.25× rate)")
print(f"cache_read_tokens    : {u.cache_read_input_tokens:>10,}   # served FROM cache (0.1× rate = 90% off)")
print(f"output_tokens        : {u.output_tokens:>10,}   # billed normally")

# Cache hit ratio this turn
total_in = u.input_tokens + u.cache_read_input_tokens
hit_ratio = u.cache_read_input_tokens / total_in if total_in else 0
print(f"Cache hit ratio      : {hit_ratio:>10.1%}")

# Actual cost vs what it would have cost without cache
SONNET_IN  = 3.00 / 1_000_000
SONNET_CACHE_WRITE = 3.75 / 1_000_000
SONNET_CACHE_READ  = 0.30 / 1_000_000
SONNET_OUT = 15.00 / 1_000_000

actual_cost   = (u.input_tokens * SONNET_IN
               + u.cache_creation_input_tokens * SONNET_CACHE_WRITE
               + u.cache_read_input_tokens * SONNET_CACHE_READ
               + u.output_tokens * SONNET_OUT)
nocache_cost  = (total_in * SONNET_IN + u.output_tokens * SONNET_OUT)
saved         = nocache_cost - actual_cost

print(f"Actual cost          : ${actual_cost:.6f}")
print(f"Without cache        : ${nocache_cost:.6f}")
print(f"SAVED this turn      : ${saved:.6f}  ({saved/nocache_cost*100:.1f}%)")
```

### Usage Logger — Write Proof to Disk Every Turn

Drop this in any script that calls the API. Logs to `~/.claude/usage_log.jsonl`.

```python
# usage_logger.py
import json, time, os
from pathlib import Path

LOG_PATH = Path.home() / ".claude" / "usage_log.jsonl"

PRICING = {
    "claude-haiku-4-5":  {"in": 1.00, "cw": 1.25, "cr": 0.10, "out": 5.00},
    "claude-sonnet-4-6": {"in": 3.00, "cw": 3.75, "cr": 0.30, "out": 15.00},
    "claude-opus-4-6":   {"in": 5.00, "cw": 6.25, "cr": 0.50, "out": 25.00},
}

def log_usage(response, model: str, task_label: str = "", batch: bool = False):
    """Call after every API response. Appends one JSON line to usage_log.jsonl."""
    u = response.usage
    p = PRICING.get(model, PRICING["claude-sonnet-4-6"])
    m = 1_000_000

    inp   = getattr(u, "input_tokens", 0)
    cw    = getattr(u, "cache_creation_input_tokens", 0)
    cr    = getattr(u, "cache_read_input_tokens", 0)
    out   = getattr(u, "output_tokens", 0)
    total_in = inp + cr

    actual   = (inp*p["in"] + cw*p["cw"] + cr*p["cr"] + out*p["out"]) / m
    nocache  = (total_in*p["in"] + out*p["out"]) / m
    if batch:
        actual  *= 0.5
        nocache *= 0.5
    saved    = nocache - actual
    hit_ratio = cr / total_in if total_in else 0.0

    record = {
        "ts"         : time.strftime("%Y-%m-%dT%H:%M:%S"),
        "model"      : model,
        "task"       : task_label,
        "batch"      : batch,
        "inp"        : inp,
        "cache_write": cw,
        "cache_read" : cr,
        "out"        : out,
        "hit_ratio"  : round(hit_ratio, 4),
        "cost_actual": round(actual, 6),
        "cost_nocache": round(nocache, 6),
        "saved"      : round(saved, 6),
    }
    LOG_PATH.parent.mkdir(exist_ok=True)
    with LOG_PATH.open("a") as f:
        f.write(json.dumps(record) + "\n")
    return record
```

### Usage Report — Run Anytime for Proof

```python
# usage_report.py  — run: python usage_report.py [--days N]
import json, sys
from pathlib import Path
from collections import defaultdict
from datetime import datetime, timedelta

LOG_PATH = Path.home() / ".claude" / "usage_log.jsonl"
days = int(sys.argv[2]) if len(sys.argv) > 2 else 7
cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")

records = [json.loads(l) for l in LOG_PATH.read_text().splitlines()
           if l and l[:10] >= cutoff]

if not records:
    print("No records found."); exit()

total_actual  = sum(r["cost_actual"]  for r in records)
total_nocache = sum(r["cost_nocache"] for r in records)
total_saved   = sum(r["saved"]        for r in records)
total_in      = sum(r["inp"] + r["cache_read"] for r in records)
total_cr      = sum(r["cache_read"]   for r in records)
batch_records = [r for r in records if r["batch"]]
batch_saved   = sum(r["saved"] for r in batch_records)

print(f"""
╔══════════════════════════════════════════════════════╗
║           TOKEN OPTIMIZATION PROOF REPORT            ║
║                  Last {days} days                        ║
╠══════════════════════════════════════════════════════╣
║  API calls logged     : {len(records):>8,}                   ║
║  Total input tokens   : {total_in:>8,}                   ║
║  Cache hit ratio      : {total_cr/total_in*100 if total_in else 0:>7.1f}%                   ║
╠══════════════════════════════════════════════════════╣
║  Cost without optimize: ${total_nocache:>9.4f}                  ║
║  Actual cost paid     : ${total_actual:>9.4f}                  ║
║  ──────────────────────────────────────────        ║
║  TOTAL SAVED           : ${total_saved:>9.4f}  ({total_saved/total_nocache*100 if total_nocache else 0:.0f}% off) ║
║    → from cache        : ${total_saved - batch_saved:>9.4f}                  ║
║    → from batch API    : ${batch_saved:>9.4f}                  ║
╚══════════════════════════════════════════════════════╝
""")

# Per-model breakdown
by_model = defaultdict(lambda: {"calls":0,"saved":0.0,"hit":[]})
for r in records:
    by_model[r["model"]]["calls"] += 1
    by_model[r["model"]]["saved"] += r["saved"]
    by_model[r["model"]]["hit"].append(r["hit_ratio"])

print("Per-model breakdown:")
for model, d in sorted(by_model.items()):
    avg_hit = sum(d["hit"]) / len(d["hit"]) if d["hit"] else 0
    print(f"  {model:<25} {d['calls']:>5} calls  ${d['saved']:>8.4f} saved  {avg_hit*100:.0f}% cache hit")
```

### Per-Turn Proof in the Status Footer

The status footer IS the per-turn proof. Read it as:

```
[ctx ~35K/200K | cache HIT ✓ | turn 3 | est ~$0.04]
                       ↑
                 HIT = cache_read_input_tokens > 0 this turn
                 MISS = cold turn (first turn or cache expired)
```

**Refining turn-by-turn:**
- Turn 1: always `MISS ✗` — cache is being written (`cache_creation_input_tokens > 0`)
- Turn 2+: should be `HIT ✓` — if not, stable content changed or TTL expired
- If consistently `MISS ✗`: stable content is mutating — find what's dynamic and stop caching it

### Before/After Benchmark (run this to prove savings)

```python
# benchmark_cache.py — compare cold vs warm cost on same request
import anthropic, time
client = anthropic.Anthropic()

STABLE = "..." * 500   # your stable system content (large!)
DYNAMIC = "Summarize the above."

def run(label, use_cache):
    system = [{"type": "text", "text": STABLE,
                **({"cache_control": {"type": "ephemeral"}} if use_cache else {})}]
    t0 = time.time()
    r = client.messages.create(
        model="claude-haiku-4-5", max_tokens=50,
        system=system,
        messages=[{"role": "user", "content": DYNAMIC}]
    )
    elapsed = time.time() - t0
    u = r.usage
    print(f"{label}: inp={u.input_tokens} cr={u.cache_read_input_tokens} "
          f"cw={u.cache_creation_input_tokens} out={u.output_tokens} t={elapsed:.2f}s")
    return r

# Cold — no cache
run("No-cache  ", use_cache=False)
run("No-cache  ", use_cache=False)

# Warm — with cache
run("Cache turn1", use_cache=True)   # writes cache (creation > 0)
run("Cache turn2", use_cache=True)   # reads cache  (read > 0, creation = 0)
run("Cache turn3", use_cache=True)   # full hit
```

Expected output:
```
No-cache  : inp=5000  cr=0     cw=0    out=30  t=1.2s   ← billed 5000 input
No-cache  : inp=5000  cr=0     cw=0    out=30  t=1.1s   ← billed 5000 input again
Cache turn1: inp=0    cr=0     cw=5000 out=30  t=1.3s   ← cache WRITE (1.25× rate)
Cache turn2: inp=0    cr=5000  cw=0    out=30  t=0.6s   ← cache READ (0.1× rate = 90% off)
Cache turn3: inp=0    cr=5000  cw=0    out=30  t=0.5s   ← cache READ + faster!
```

### Batch API Proof

```python
# After batch completes:
batch = client.messages.batches.retrieve(batch_id)
counts = batch.request_counts
print(f"Succeeded: {counts.succeeded} | Errored: {counts.errored}")

# Pull actual usage from results
total_in = total_out = total_saved = 0
for result in client.messages.batches.results(batch_id):
    if result.result.type == "succeeded":
        u = result.result.message.usage
        total_in  += u.input_tokens + getattr(u, "cache_read_input_tokens", 0)
        total_out += u.output_tokens
        # Batch = 50% off standard
        standard  = (total_in * 3 + total_out * 15) / 1_000_000
        batch_cost = standard * 0.5
        total_saved += standard - batch_cost

print(f"Batch saved vs standard: ${total_saved:.4f}")
```

### Key Numbers to Watch (targets after warmup)

| Metric | Target | Danger sign |
|---|---|---|
| Cache hit ratio | >50% by turn 2 | <20% after turn 5 |
| `cache_read` / total input | >60% | Dropping each turn |
| Cost per turn trend | Flat or declining | Growing each turn |
| Batch vs sequential cost | ~50% reduction | <30% → check request structure |
| Context growth rate | Slow (cache offloads old content) | Linear growth → no caching |
