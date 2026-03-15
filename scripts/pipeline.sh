#!/bin/bash
# pipeline.sh — One-click investigation pipeline
#
# Usage:
#   ./scripts/pipeline.sh              # default: --quick
#   ./scripts/pipeline.sh --full       # Pull B2 -> hash -> normalize -> analyze -> build viz index -> commit
#   ./scripts/pipeline.sh --quick      # Hash -> normalize new files only -> build viz index -> commit
#   ./scripts/pipeline.sh --verify-only # Hash check everything, report mismatches, don't change anything
set -e

REPO_ROOT="$(git rev-parse --show-toplevel)"
cd "$REPO_ROOT"

MODE="${1:---quick}"
DATE=$(date -u +"%Y-%m-%dT%H:%M:%SZ")
RESULTS_DIR="$REPO_ROOT/scripts/audit_results"

# Detect Python
PYTHON=""
if command -v python3 &>/dev/null; then
  PYTHON="python3"
elif command -v python &>/dev/null; then
  PYTHON="python"
else
  echo "ERROR: Python not found. Install Python 3.12+"
  exit 1
fi

echo "============================================"
echo "  CyberTemplate Pipeline — $MODE"
echo "  $DATE"
echo "============================================"
echo ""

STEP=0
ERRORS=0

step() {
  STEP=$((STEP + 1))
  echo "--- Step $STEP: $1 ---"
}

# --- FULL MODE: Pull from B2 ---
if [ "$MODE" = "--full" ]; then
  step "Pull data from B2"
  if [ -f "$REPO_ROOT/scripts/b2_pull_and_verify.py" ]; then
    $PYTHON "$REPO_ROOT/scripts/b2_pull_and_verify.py" --sync || {
      echo "WARNING: B2 pull failed. Continuing with local data."
      ERRORS=$((ERRORS + 1))
    }
  else
    echo "SKIP: b2_pull_and_verify.py not found"
  fi
  echo ""
fi

# --- HASH: Verify rawdata integrity ---
step "Verify rawdata integrity"
if [ -f "$REPO_ROOT/scripts/hash_guardian.py" ]; then
  $PYTHON "$REPO_ROOT/scripts/hash_guardian.py" --verify 2>&1 | tail -5 || {
    echo "WARNING: Hash verification had issues."
    ERRORS=$((ERRORS + 1))
  }
elif [ -d "$REPO_ROOT/rawdata" ]; then
  echo "SKIP: hash_guardian.py not found (rawdata/ exists but can't verify)"
else
  echo "SKIP: No rawdata/ directory (running without raw data)"
fi
echo ""

# --- VERIFY-ONLY: Stop here ---
if [ "$MODE" = "--verify-only" ]; then
  echo "============================================"
  echo "  Verification complete."
  echo "  Errors: $ERRORS"
  echo "============================================"
  exit $ERRORS
fi

# --- NORMALIZE ---
step "Normalize CSV files"
if [ -f "$REPO_ROOT/scripts/normalize_csv.py" ]; then
  if [ "$MODE" = "--quick" ]; then
    echo "Normalizing new files only..."
    $PYTHON "$REPO_ROOT/scripts/normalize_csv.py" --new-only 2>&1 | tail -10 || {
      echo "WARNING: Normalize had issues."
      ERRORS=$((ERRORS + 1))
    }
  else
    echo "Normalizing all files..."
    $PYTHON "$REPO_ROOT/scripts/normalize_csv.py" 2>&1 | tail -10 || {
      echo "WARNING: Normalize had issues."
      ERRORS=$((ERRORS + 1))
    }
  fi
else
  echo "SKIP: normalize_csv.py not found"
fi
echo ""

# --- BUILD VIZ INDEX ---
step "Build viz dataset index"
if [ -f "$REPO_ROOT/scripts/build_viz_index.py" ]; then
  $PYTHON "$REPO_ROOT/scripts/build_viz_index.py" || {
    echo "WARNING: Viz index build had issues."
    ERRORS=$((ERRORS + 1))
  }
else
  echo "SKIP: build_viz_index.py not found"
fi
echo ""

# --- ANALYZE (full mode only) ---
if [ "$MODE" = "--full" ]; then
  step "Run pipeline orchestrator"
  if [ -f "$REPO_ROOT/scripts/pipeline_orchestrator.py" ]; then
    $PYTHON "$REPO_ROOT/scripts/pipeline_orchestrator.py" --phase 3,4,5 2>&1 | tail -20 || {
      echo "WARNING: Pipeline orchestrator had issues."
      ERRORS=$((ERRORS + 1))
    }
  else
    echo "SKIP: pipeline_orchestrator.py not found"
  fi
  echo ""
fi

# --- LOG FSL ENTRY ---
step "Log forensic entry"
FSL_LOG="$REPO_ROOT/forensic/forensic-script-log.md"
LAST_FSL=$(grep -oP 'FSL-\K\d+' "$FSL_LOG" 2>/dev/null | sort -n | tail -1)
NEXT_FSL=$((${LAST_FSL:-0} + 1))
FSL_ID=$(printf "FSL-%03d" "$NEXT_FSL")

cat >> "$FSL_LOG" << ENTRY

### $FSL_ID: Pipeline run ($MODE)
- **Date:** $DATE
- **Script:** pipeline.sh $MODE
- **Operator:** $(git config user.name 2>/dev/null || echo "pipeline")
- **Steps completed:** $STEP
- **Errors:** $ERRORS
ENTRY
echo "Logged as $FSL_ID"
echo ""

# --- COMMIT ---
step "Commit changes"
CHANGES=$(git status --porcelain | wc -l)
if [ "$CHANGES" -gt 0 ]; then
  "$REPO_ROOT/scripts/collab_commit.sh" "pipeline: $MODE run $DATE" || {
    # Fall back to direct commit if collab_commit.sh fails
    git add -A
    git commit -m "pipeline: $MODE run $DATE"
  }
else
  echo "No changes to commit."
fi
echo ""

# --- Summary ---
echo "============================================"
echo "  Pipeline complete: $MODE"
echo "  Steps: $STEP"
echo "  Errors: $ERRORS"
echo "============================================"
exit $ERRORS
