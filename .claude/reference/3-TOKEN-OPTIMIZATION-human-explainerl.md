# Claude Context Caching & Token Optimization — Quickstart Guide

## Context

When working with large codebases and file systems via the Claude API, naive implementations re-send the same large context on every request, burning tokens and dollars. This guide covers all available mechanisms to maximize cache hits, minimize redundant token usage, and choose the right features for each scenario.

---

## Priority-Ordered Optimizations

### 1. Prompt Caching (`cache_control`) — Highest Impact

Add `cache_control: {type: "ephemeral"}` to any large, stable content block. Cached tokens cost ~10% of normal input tokens on subsequent hits.

**Where to place cache breakpoints (up to 4 per request):**

```python
response = client.messages.create(
    model="claude-opus-4-6",
    max_tokens=4096,
    system=[
        # Block 1: Large stable context — CACHE THIS
        {
            "type": "text",
            "text": codebase_overview_or_large_doc,  # e.g., file tree, architecture docs
            "cache_control": {"type": "ephemeral", "ttl": "1h"}  # default TTL = 5 min; use "1h" for longevity
        },
        # Block 2: Frequently referenced files — CACHE THIS TOO
        {
            "type": "text",
            "text": frequently_read_files_content,
            "cache_control": {"type": "ephemeral"}
        }
    ],
    messages=[{"role": "user", "content": specific_question}]
)
```

**TypeScript equivalent:**
```typescript
system: [
  {
    type: "text",
    text: codebaseOverview,
    cache_control: { type: "ephemeral", ttl: "1h" },
  },
],
```

**Rules:**
- Cache breakpoints apply to everything **up to and including** that block
- Stable content (system prompt, file contents) goes first; dynamic content (user question) goes last — never cached
- First request always pays full price; subsequent requests within TTL get the discount
- Check `response.usage.cache_read_input_tokens` to verify cache hits

---

### 2. Files API — Upload Once, Reference Forever

For large files (PDFs, source code files, docs) sent across multiple requests:

```python
# Upload ONCE
uploaded = client.beta.files.upload(
    file=("architecture.md", open("architecture.md", "rb"), "text/plain"),
)
file_id = uploaded.id  # persist this

# Reference in ALL subsequent requests — no re-uploading
response = client.beta.messages.create(
    model="claude-opus-4-6",
    max_tokens=2048,
    messages=[{
        "role": "user",
        "content": [
            {"type": "text", "text": "What does the auth module do?"},
            {"type": "document", "source": {"type": "file", "file_id": file_id}}
        ]
    }],
    betas=["files-api-2025-04-14"],
)
```

**Combine with prompt caching** for maximum savings — upload the file, then also cache it in the system prompt context for repeated queries.

---

### 3. Token Counting Before Requests

Never send blindly. Pre-measure to catch expensive requests:

```python
count = client.messages.count_tokens(
    model="claude-opus-4-6",
    system=system_blocks,
    messages=messages,
)
estimated_cost = count.input_tokens * 0.000005  # $5/1M for Opus
print(f"Input tokens: {count.input_tokens} (~${estimated_cost:.4f})")

# Gate on size
if count.input_tokens > 100_000:
    # Trim context, use chunking, or switch to batches
    pass
```

---

### 4. 1M Context Window (Beta) — For Massive Codebases

Opus 4.6 and Sonnet 4.6 support 1M token context via beta header:

```python
response = client.messages.create(
    model="claude-opus-4-6",
    max_tokens=4096,
    extra_headers={"anthropic-beta": "context-1m-2025-08-07"},
    system=...,
    messages=...,
)
```

Or via Agent SDK:
```python
options=ClaudeAgentOptions(betas=["context-1m-2025-08-07"])
```

**Use case:** Fitting an entire repo in context. Combine with prompt caching on the stable portions.

---

### 5. Batch API — 50% Off for Non-Realtime Work

#### Agent Decision Flow — Check This Before Writing a Loop

```
Is the task non-interactive? (review, lint, doc gen, classify)
    └─ YES → Are there ≥ 5 independent requests?
                └─ YES → Estimate cost + time → suggest batching
                └─ NO  → Standard API fine
    └─ NO (need results in < 5 min) → Standard API
```

**Proactive suggestion output (always before submitting):**
```
⚡ Batch opportunity detected
  Requests : {N} × avg ~{K}K tokens = ~{total}K input tokens
  Model    : {model}
  Standard : ~${std:.4f}  →  Batch (50% off): ~${batch:.4f}
  Savings  : ~${savings:.4f}
  Est. time: ~{time} until results are usable
```

#### Cost + Time Estimation

```python
PRICING = {                                    # $/1M tokens (standard; batch = 50% off)
    "claude-haiku-4-5":  {"in": 1.00, "out": 5.00},
    "claude-sonnet-4-6": {"in": 3.00, "out": 15.00},
    "claude-opus-4-6":   {"in": 5.00, "out": 25.00},
}

def estimate_batch(model, n, avg_in_tokens, avg_out_tokens):
    p = PRICING[model]
    std  = (n * avg_in_tokens / 1e6) * p["in"] + (n * avg_out_tokens / 1e6) * p["out"]
    cost = std * 0.50
    mins = min(60, max(30, n // 50))           # empirical: scales with N, capped at 60 min typical
    return dict(standard=round(std,4), batch=round(cost,4),
                savings=round(std-cost,4), est=f"~{mins} min (max 24h)")

# Always run this and print BEFORE submitting
est = estimate_batch("claude-haiku-4-5", n=200, avg_in_tokens=3_000, avg_out_tokens=400)
print(f"Standard: ${est['standard']}  →  Batch: ${est['batch']}  (save ${est['savings']})")
print(f"Est. completion: {est['est']}")
```

| Batch size | Typical completion |
|---|---|
| < 100 requests | 10–30 min |
| 100–1K | 30–60 min |
| 1K–10K | 1–4 hours |
| > 10K | Up to 24 hours |

> **Key constraint:** Results are not available until the batch ends — if you need output in < 5 minutes, use the standard API instead.

#### Full Implementation

```python
from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
from anthropic.types.messages.batch_create_params import Request
import anthropic, time

client = anthropic.Anthropic()

# Step 1 — Estimate first (always)
est = estimate_batch("claude-haiku-4-5", n=len(files), avg_in_tokens=3_000, avg_out_tokens=400)
print(f"⚡ Standard: ${est['standard']}  →  Batch: ${est['batch']}  (save ${est['savings']})")
print(f"   Est. completion: {est['est']}")

# Step 2 — Prepare with shared cached context
shared_system = [
    {"type": "text", "text": "You are a code reviewer."},
    {"type": "text", "text": codebase_overview, "cache_control": {"type": "ephemeral"}},
]
requests = [
    Request(
        custom_id=f"review-{filename}",
        params=MessageCreateParamsNonStreaming(
            model="claude-haiku-4-5",
            max_tokens=512,
            system=shared_system,
            messages=[{"role": "user", "content": f"Review:\n{file_content}"}]
        )
    )
    for filename, file_content in files.items()
]

# Step 3 — Submit
batch = client.messages.batches.create(requests=requests)
batch_id = batch.id
print(f"Submitted {len(requests)} requests. Batch ID: {batch_id}")

# Step 4 — Poll
while True:
    batch = client.messages.batches.retrieve(batch_id)
    c = batch.request_counts
    print(f"processing={c.processing} | succeeded={c.succeeded} | errored={c.errored}")
    if batch.processing_status == "ended":
        break
    time.sleep(30)

# Step 5 — Retrieve
results, errors = {}, []
for result in client.messages.batches.results(batch_id):
    match result.result.type:
        case "succeeded": results[result.custom_id] = result.result.message.content[0].text
        case "errored":   errors.append((result.custom_id, result.result.error))
        case "expired":   errors.append((result.custom_id, "expired — resubmit"))
print(f"Done: {len(results)} succeeded, {len(errors)} failed")
```

---

### 6. Compaction — For Long Coding Sessions (Opus 4.6 only)

When a multi-turn conversation approaches 200K tokens, enable server-side summarization:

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

### 7. Model Selection by Task

| Task | Model | Cost |
|------|-------|------|
| Classification, simple Q&A | `claude-haiku-4-5` | $1/$5 per 1M |
| Code review, balanced reasoning | `claude-sonnet-4-6` | $3/$15 per 1M |
| Complex refactoring, architecture | `claude-opus-4-6` | $5/$25 per 1M |

---

## Caching Strategy for Large Codebases

**Optimal message structure:**

```
[SYSTEM — cached block 1]  ← Large stable context: file tree, README, architecture
[SYSTEM — cached block 2]  ← Frequently accessed files (utils, types, constants)
[SYSTEM — non-cached]      ← Dynamic context (current task description)
[USER MESSAGE]             ← The actual question (never cached)
```

**What to cache:**
- File tree / directory structure
- Core interfaces, types, constants files
- Architecture documentation
- Test fixtures and schemas
- Any content that stays the same across ≥2 requests

**What NOT to cache:**
- The user's question
- Dynamic file diffs or git output
- Timestamps, UUIDs, or anything that changes per request

---

## Verification Checklist

1. Confirm cache hits: `response.usage.cache_read_input_tokens > 0`
2. Confirm cache writes: `response.usage.cache_creation_input_tokens > 0`
3. Monitor `cache_read_input_tokens` vs `input_tokens` ratio — aim for >50% cache reads after warmup
4. Use token counting to verify context size before sending
5. For Files API: verify `file_id` persists and is reused (not re-uploaded each session)
6. Test TTL boundaries: default 5 min vs explicit `"1h"` for long sessions

---

## Key Files to Modify (if building a Claude-powered tool)

- Wherever you construct `system` prompt blocks → add `cache_control`
- Wherever you upload files per-request → refactor to upload-once + store `file_id`
- Wherever you loop over many files → consider Batches API
- Conversation management class → add compaction support for long sessions

---

## Adapting Your Cursor `token-optimization.mdc` → Claude Code + VS Code

Your existing Cursor rule (`C:\Users\amand\.cursor\rules\token-optimization.mdc`) maps to these Claude Code equivalents:

| Cursor concept | Claude Code equivalent |
|---|---|
| `.mdc` rule with `alwaysApply: true` | `CLAUDE.md` at project root (auto-loaded every session) |
| `.cursorignore` | `.claudeignore` at project root |
| Rules directory `/.cursor/rules/` | `CLAUDE.md` sections or `~/.claude/projects/.../memory/` files |
| Chat history compression skill | Compaction (`compact-2026-01-12` beta) |
| Token estimate display | `client.messages.count_tokens()` API |

### Files to create at project root

**`CLAUDE.md`** — auto-loaded into every Claude Code session (equivalent to your always-apply rule):

```markdown
# Token Optimization & Context Caching

## Context Strategy
- Reference file paths and line numbers instead of pasting large files
- Architecture docs: docs/architecture.md
- Core types: src/types/index.ts
- Entry point: src/index.ts

## Files to Keep Out of Context
See .claudeignore — build artifacts, logs, env files, coverage are excluded.

## Prompting Guidelines
- Be specific about the file and function when reporting bugs
- State constraints (performance, scope) upfront
- Use "see src/foo.ts:42" references instead of re-pasting code

## Caching Note
Large stable files (README, architecture docs, type definitions) are cached
by the API automatically when prefixed with cache_control. Avoid editing
these frequently to preserve cache hits across sessions.
```

**`.claudeignore`** — mirrors your `.cursorignore`:

```
node_modules/
dist/
build/
*.log
.env
.env.local
.env.*
coverage/
.DS_Store
temp/
tmp/
*.swp
*.lock
package-lock.json
yarn.lock
```

### VS Code integration notes

- Claude Code runs inside VS Code via the extension — `CLAUDE.md` is picked up automatically
- The `/memory` command in Claude Code chat saves notes to the persistent memory store (`~/.claude/projects/.../memory/MEMORY.md`)
- Use `@workspace` or file references (e.g. `@src/index.ts`) in Claude Code chat to add specific files to context without pasting them — equivalent to Cursor's `@` mentions
- For long sessions: type `/compact` in Claude Code chat to trigger compaction (summarizes prior context to free space)

### Checking context usage (VS Code)

Claude Code shows a token indicator in the status bar. When it turns orange/red:
1. Use `/compact` to summarize history
2. Start a new session (`/clear`) for unrelated tasks
3. Be more surgical with `@file` references — don't `@` entire directories
