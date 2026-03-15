#!/bin/bash
# collab_commit.sh — Collaborator commit wrapper
# Handles forensic logging automatically so collaborators don't have to think about COC.
#
# Usage: ./scripts/collab_commit.sh "what I changed"
#
# What it does:
#   1. Auto-detects changed files
#   2. Hashes new/modified files in scripts/audit_results/ and viz/
#   3. Appends a one-line FSL entry to forensic/forensic-script-log.md
#   4. git add + commit with your message
#   5. Pre-commit hook fires forensic_sign.py automatically
set -e

REPO_ROOT="$(git rev-parse --show-toplevel)"
cd "$REPO_ROOT"

# --- Validate ---
if [ -z "$1" ]; then
  echo "Usage: ./scripts/collab_commit.sh \"description of what changed\""
  echo "Example: ./scripts/collab_commit.sh \"added treasury cert timeline chart\""
  exit 1
fi

MSG="$1"
DATE=$(date -u +"%Y-%m-%d %H:%M UTC")
AUTHOR=$(git config user.name 2>/dev/null || echo "collaborator")
FSL_LOG="$REPO_ROOT/forensic/forensic-script-log.md"

# --- Find changed files ---
CHANGED=$(git diff --name-only HEAD 2>/dev/null || git diff --name-only --cached)
UNTRACKED=$(git ls-files --others --exclude-standard)
ALL_CHANGES=$(echo -e "$CHANGED\n$UNTRACKED" | grep -v '^$' | sort -u)

if [ -z "$ALL_CHANGES" ]; then
  echo "No changes detected. Nothing to commit."
  exit 0
fi

echo "=== CyberTemplate Collaborator Commit ==="
echo "Changes detected:"
echo "$ALL_CHANGES" | head -20
COUNT=$(echo "$ALL_CHANGES" | wc -l)
if [ "$COUNT" -gt 20 ]; then
  echo "  ... and $((COUNT - 20)) more files"
fi

# --- Hash files in tracked directories ---
HASHED_FILES=""
for f in $ALL_CHANGES; do
  if [ -f "$REPO_ROOT/$f" ]; then
    case "$f" in
      scripts/audit_results/*|viz/*|assets/*|*.html)
        HASH=$(sha256sum "$REPO_ROOT/$f" | cut -d' ' -f1)
        HASHED_FILES="${HASHED_FILES}\n  - $f: ${HASH:0:16}..."
        ;;
    esac
  fi
done

# --- Get next FSL number ---
LAST_FSL=$(grep -oP 'FSL-\K\d+' "$FSL_LOG" 2>/dev/null | sort -n | tail -1)
NEXT_FSL=$((${LAST_FSL:-0} + 1))
FSL_ID=$(printf "FSL-%03d" "$NEXT_FSL")

# --- Append FSL entry ---
cat >> "$FSL_LOG" << ENTRY

### $FSL_ID: $MSG
- **Date:** $DATE
- **Script:** collab_commit.sh (automated)
- **Operator:** $AUTHOR
- **Files changed:** $COUNT files
- **Key hashes:**$(echo -e "$HASHED_FILES")
ENTRY

echo ""
echo "Logged as $FSL_ID in forensic-script-log.md"

# --- Stage and commit ---
git add -A
git commit -m "$MSG"

echo ""
echo "Committed: $MSG"
echo "FSL entry: $FSL_ID"
echo "Pre-commit hook ran forensic_sign.py automatically."
