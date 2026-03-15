---
name: wsl
description: WSL / Git / Claude CLI — Dev Operations Skill
Use when the user invokes `/wsl` or asks about: WSL troubleshooting, Git workflows/debugging,
Claude CLI usage, subagent orchestration, skill authoring, or agentic pipeline patterns.
---

## 1. WSL DIAGNOSTICS & FIXES

### Quick health check
```bash
wsl --status
wsl --list --verbose
wsl -e bash -c "echo OK; uname -a; df -h / | tail -1; free -h | grep Mem"
```

### ❌ `node: not found` — NVM not installed in WSL
NVM is in `.bashrc` but Windows NVM is invisible to WSL.
```bash
# Install NVM inside WSL
wsl -e bash -c "curl -fsSL https://raw.githubusercontent.com/nvm-sh/nvm/v0.39.7/install.sh | bash"
wsl -e bash -c "source ~/.nvm/nvm.sh && nvm install --lts"
wsl -e bash -c "source ~/.nvm/nvm.sh && node --version && claude --version"
```
> Non-interactive calls don't source `.bashrc` — always prefix with `source ~/.nvm/nvm.sh &&`

### ❌ LF/CRLF warnings in Git
```bash
# Global fix (all repos) — edit C:\Users\amand\.gitconfig directly:
[core]
    attributesfile = C:/Users/amand/.gitattributes_global

# C:\Users\amand\.gitattributes_global:
* text=auto eol=lf
```
Per-repo: add `.gitattributes` with `* text=auto eol=lf` + `archives/** binary`, then:
```bash
git rm --cached -r <dir>/ && git add <dir>/ && git commit -m "Normalize line endings"
```

### ❌ WSL won't start / stuck
```bash
wsl --shutdown && wsl --terminate Ubuntu && wsl -d Ubuntu
```

### ❌ Network unreachable
```bash
wsl -e bash -c "ping -c1 8.8.8.8"
wsl --shutdown   # then reopen
```

### WSL ↔ Windows interop
```bash
# Windows files in WSL
ls /mnt/c/Users/amand/

# WSL files in Explorer: \\wsl$\Ubuntu\home\amand\

# Run WSL from Git Bash (non-interactive — source NVM manually)
wsl -e bash -c "source ~/.nvm/nvm.sh && claude ..."
```

---

## 2. GIT WORKFLOWS & DEBUGGING

### Everyday workflow
```bash
git status --short
git diff --stat HEAD
git log --oneline --graph --decorate -20
git stash list
```

### Branch management
```bash
git branch -vv                          # show tracking + ahead/behind
git fetch --prune                       # clean up stale remote refs
git branch -d <branch>                  # safe delete (merged only)
git branch -D <branch>                  # force delete
git checkout -b <new> origin/<base>     # branch from remote
git switch -c <new>                     # modern syntax
```

### Finding things
```bash
git log --all --oneline --grep="keyword"         # search commit messages
git log -S "function_name" --oneline             # pickaxe: who touched this code
git log --follow -p -- path/to/file              # full history of a file
git log --author="name" --since="2 weeks ago"
git bisect start && git bisect bad && git bisect good <sha>   # binary search for regression
```

### Fixing mistakes
```bash
git commit --amend --no-edit            # add to last commit (unpushed only)
git reset HEAD~1                        # undo last commit, keep changes staged
git reset --soft HEAD~1                 # undo commit, keep staged
git reset --hard HEAD~1                 # ⚠ DESTRUCTIVE — discard completely
git restore <file>                      # discard unstaged changes in file
git restore --staged <file>             # unstage a file
git revert <sha>                        # safe undo (creates new commit)
git cherry-pick <sha>                   # apply single commit to current branch
```

### Stash tricks
```bash
git stash push -m "wip: feature X"     # named stash
git stash pop                           # apply + drop latest
git stash apply stash@{2}              # apply specific without dropping
git stash drop stash@{0}
git stash branch <new-branch>           # stash → new branch
```

### Debugging & inspection
```bash
git show <sha>                          # show commit details + diff
git show <sha>:path/to/file            # show file as it was at commit
git diff <sha1>..<sha2> -- path/       # diff between commits for a path
git blame -L 10,20 file.py             # who wrote lines 10-20
git reflog                             # recover "lost" commits
git cat-file -p HEAD                   # inspect raw git objects
```

### Remote & CI
```bash
git remote -v
git fetch origin && git rebase origin/main      # rebase instead of merge
git push --force-with-lease             # safer force push (checks remote state)
git push origin HEAD                    # push current branch by name
git tag -a v1.0.0 -m "Release"         # annotated tag
git tag -l "v*" && git push --tags
```

### .gitconfig essentials (C:\Users\amand\.gitconfig)
```ini
[core]
    autocrlf = false
    safecrlf = false
    attributesfile = C:/Users/amand/.gitattributes_global
[push]
    autoSetupRemote = true
[init]
    defaultBranch = main
[alias]
    lg = log --oneline --graph --decorate --all
    st = status --short
    unstage = restore --staged
    undo = reset HEAD~1
    aliases = config --get-regexp ^alias
```

### .gitattributes_global (C:\Users\amand\.gitattributes_global)
```
* text=auto eol=lf
```

### Pre-commit hooks (local, no CI required)
```bash
# .git/hooks/pre-commit  (chmod +x)
#!/bin/sh
# Lint Python files before commit
python -m flake8 --max-line-length=120 $(git diff --cached --name-only --diff-filter=ACM | grep '\.py$')
```

---

## 3. CLAUDE CLI — TIPS & TRICKS

### Launch modes
```bash
claude                          # interactive REPL
claude "do X to file Y"         # one-shot, exits after
claude --continue               # resume last session
claude --resume <session-id>    # resume specific session
claude --model claude-opus-4-6  # force model
claude --output-format json     # machine-readable output
claude --no-stream              # wait for full response
```

### Slash commands (in REPL)
```
/help                   list all slash commands
/clear                  clear conversation history
/compact                summarize + compress context (triggers ARCHITECTURE.md update)
/model                  switch model mid-session
/cost                   show token usage + estimated cost
/status                 show session info
/memory                 view/edit CLAUDE.md files in scope
/permissions            show allowed tools + working directory
/terminal               toggle between formats
/vim                    enter vim mode for edits
/review                 trigger code review on recent changes
/pr_comments            show open PR comments (if in git repo)
```

### MCP server management
```bash
claude mcp list                               # show connected MCP servers
claude mcp add <name> <command> [args...]     # register new server
claude mcp remove <name>
claude mcp get <name>                         # inspect server config
```

### Context management
```bash
# CLAUDE.md is the project instruction file — always in context
# .claudeignore excludes files (same syntax as .gitignore)
# ARCHITECTURE.md is the strategic anchor — read every session

# Force files into context:
claude "read ARCHITECTURE.md then ..."
```

### Running claude from WSL (non-interactive scripts)
```bash
wsl -e bash -c "source ~/.nvm/nvm.sh && claude --output-format json 'summarize file.py' < /dev/null"

# Pipe content in:
cat myfile.py | wsl -e bash -c "source ~/.nvm/nvm.sh && claude 'review this code'"
```

---

## 4. SUBAGENTS & SKILLS — AGENTIC WORKFLOW PATTERNS

### How skills work
- Skills live in `.claude/skills/<name>/SKILL.md`
- Claude loads the matching skill when invoked via `/name` or matching description
- Skills are plain Markdown — instructions, templates, code snippets, references
- The skill file IS the agent's context; keep it dense and actionable

### How subagents work
- Subagents live in `.claude/agents/<name>.md`
- Launched via the `Agent` tool in Claude Code
- Each runs in its own context window — isolation + parallelism
- Output comes back as a single message; parent uses it to continue

### Skill file structure (template)
```markdown
# Skill Name

Trigger description — when Claude should use this skill.

---

## Context / References
[stable facts, file paths, schemas]

## Workflow Steps
1. Step one
2. Step two

## Code Templates
[reusable snippets]

## Decision Rules
[when to do X vs Y]
```

### Agentic pipeline pattern: Sequential
```
User → /skill → Step 1 agent → handoff → Step 2 agent → handoff → done
```
Each agent reads `ARCHITECTURE.md`, does its step, updates it, calls `/handoff`.

### Agentic pipeline pattern: Parallel fan-out
```
Coordinator → [Agent A, Agent B, Agent C] (concurrent)
           → collect results → synthesize → commit
```
Use when tasks are independent (e.g., analyze 3 datasets simultaneously).

### Agentic pipeline pattern: This project (CyberTemplate)
```
/data-ingest  → Ingestor → Hash Guardian → Cleaner → Transformer
              → Stat Analyst → Evidence Assessor → Evidence Curator
              → Process Orchestrator (tracks + explains)

/stat         → data-scientist subagent (anti-p-hacking)
/vision-ingest→ ffmpeg → dHash dedup → JPEG compress → Vision API → merge
/workflows    → AUDIT → EXTRACT → TRANSFORM → DASHBOARD → REPORT → STAT → PUBLISH
```

### Triggering skills from Claude CLI
```bash
# Invoke a skill by its slash command
claude "/data-ingest ingest the new CSV files in InvestigationData/"
claude "/stat run z-score analysis on network_logs.csv"
claude "/wsl node is missing"

# Chain skills in one prompt
claude "/data-ingest then /stat on the results"
```

### Writing effective agent prompts
```
Good: "Read archives/evidence.json, extract all IPs, run z-score on connection frequency,
       output findings to scripts/audit_results/ip_analysis.json"

Bad:  "Analyze the data"
```

**Rules:**
- Give the agent a **concrete input path**
- Specify the **exact output location**
- Name the **success condition** ("until all rows processed", "until no errors")
- Include **fallback** ("if file missing, check InvestigationData/ first")

### Passing context between agents (handoff pattern)
```bash
# Agent writes state to a handoff file
echo '{"phase":"extract","done":["file1.csv"],"next":"transform"}' > .claude/handoff.json

# Next agent reads it
claude "read .claude/handoff.json and continue from where the last agent left off"
```

### Cost-aware model routing in pipelines
| Task | Model | Why |
|---|---|---|
| Architecture, security analysis | `claude-opus-4-6` | Best reasoning |
| Code gen, balanced tasks | `claude-sonnet-4-6` | Default |
| Classification, bulk labeling | `claude-haiku-4-5` | 5× cheaper |
| Batch (non-realtime, ≥5 files) | Any + Batches API | 50% discount |

### Batching in agentic workflows
```python
# Trigger: ≥5 files, same prompt, results not needed in <5 min
# Always estimate first:
# Requests: N × avg ~Xk tokens = ~Yk total input tokens
# Standard: ~$A  →  Batch (50% off): ~$B  |  Est: ~30-60 min

from anthropic import Anthropic
client = Anthropic()
batch = client.messages.batches.create(requests=[...])
# Poll: client.messages.batches.retrieve(batch.id)
# Fetch: client.messages.batches.results(batch.id)
```

### ARCHITECTURE.md — the memory that survives compaction
```markdown
# ARCHITECTURE.md (per-project)
## Goal
## Current Phase
## Key Decisions
## File Map
## Open Questions / Next Steps
```
- Read at every session start
- Update when phase shifts or decisions land
- Claude updates it before every `/compact`

### Pre-compact snapshot format
```
CONTEXT SNAPSHOT
────────────────
Project : [name]
Goal    : [objective]
Phase   : [milestone]
Done    : [bullets]
Active  : [current task]
Blocked : [blockers or "none"]
Decisions: [key choices]
Files   : [touched this session]
Next    : [1–3 next steps]
────────────────
[ctx ~NK | turn N | compacting now]
```

---

## 5. ENVIRONMENT REFERENCE (this machine)

| Item | Value |
|---|---|
| OS | Windows 11 |
| Shell | Git Bash (MSYS2) — cygheap fork errors; prefer `wsl -e bash -c` for complex cmds |
| WSL | Ubuntu WSL2, kernel 6.6.x |
| Python | `C:/Users/amand/AppData/Local/Programs/Python/Python313/python.exe` (3.13) |
| Node (WSL) | NVM at `~/.nvm/versions/node/` — source nvm.sh for non-interactive |
| Node (Win) | `C:/Program Files/nodejs/` |
| Claude CLI | WSL: `~/.nvm/.../bin/claude` v2.1.72+ |
| Git config | `C:\Users\amand\.gitconfig` |
| Global attrs | `C:\Users\amand\.gitattributes_global` |
| .claude dir | `D:\0LOCAL\.claude` (junctioned ← `C:\Users\amand\.claude`) |
| Skills dir | `D:\0LOCAL\.claude\skills\` |
| Agents dir | `D:\0LOCAL\.claude\agents\` |
