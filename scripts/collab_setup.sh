#!/bin/bash
# collab_setup.sh — One-time collaborator onboarding
#
# Usage: ./scripts/collab_setup.sh
#
# Sets up:
#   1. Git hooks (forensic signing on every commit)
#   2. Verifies Python 3.12+ available
#   3. Optional: B2 credential configuration
#   4. Prints quick-start guide
set -e

REPO_ROOT="$(git rev-parse --show-toplevel)"
cd "$REPO_ROOT"

echo "=== CyberTemplate Collaborator Setup ==="
echo ""

# --- Step 1: Git hooks ---
echo "[1/4] Configuring git hooks..."
git config core.hooksPath githooks
echo "  Git hooks set to githooks/"
echo "  Pre-commit: forensic snapshot (automatic)"
echo "  Post-commit: forensic snapshot (automatic)"
echo ""

# --- Step 2: Python check ---
echo "[2/4] Checking Python..."
PYTHON=""
if command -v python3 &>/dev/null; then
  PYTHON="python3"
elif command -v python &>/dev/null; then
  PYTHON="python"
fi

if [ -n "$PYTHON" ]; then
  PY_VERSION=$($PYTHON --version 2>&1 | grep -oP '\d+\.\d+')
  PY_MAJOR=$(echo "$PY_VERSION" | cut -d. -f1)
  PY_MINOR=$(echo "$PY_VERSION" | cut -d. -f2)
  if [ "$PY_MAJOR" -ge 3 ] && [ "$PY_MINOR" -ge 12 ]; then
    echo "  Python $PY_VERSION found at $(which $PYTHON)"
  else
    echo "  WARNING: Python $PY_VERSION found but 3.12+ recommended"
    echo "  Some scripts may not work correctly"
  fi
else
  echo "  WARNING: No Python found. Install Python 3.12+ for full pipeline support."
  echo "  You can still commit and push — hooks will skip gracefully."
fi
echo ""

# --- Step 3: B2 credentials (optional) ---
echo "[3/4] B2 cloud storage credentials (optional)..."
echo "  Raw data lives in Backblaze B2 (not in git)."
echo "  If you need rawdata/ access, configure credentials now."
echo ""

if [ -f "$REPO_ROOT/.env.restic" ]; then
  echo "  .env.restic already exists. Skipping."
else
  read -p "  Configure B2 credentials now? (y/N): " SETUP_B2
  if [ "$SETUP_B2" = "y" ] || [ "$SETUP_B2" = "Y" ]; then
    read -p "  B2 Key ID (ask the researcher or check GitHub org secrets): " B2_KEY_ID
    read -sp "  B2 Application Key: " B2_APP_KEY
    echo ""
    read -sp "  Restic password: " RESTIC_PW
    echo ""
    cat > "$REPO_ROOT/.env.restic" << EOF
B2_ACCOUNT_ID=$B2_KEY_ID
B2_APPLICATION_KEY=$B2_APP_KEY
RESTIC_PASSWORD=$RESTIC_PW
EOF
    echo "  Saved to .env.restic (gitignored)"
  else
    echo "  Skipped. You can configure later by creating .env.restic"
  fi
fi
echo ""

# --- Step 4: Verify .gitignore ---
echo "[4/4] Verifying .gitignore..."
if grep -q '.env.restic' "$REPO_ROOT/.gitignore" 2>/dev/null || grep -q '.env\.\*' "$REPO_ROOT/.gitignore" 2>/dev/null; then
  echo "  .env.restic is gitignored"
else
  echo "  WARNING: .env.restic may not be in .gitignore. Check before committing!"
fi
echo ""

# --- Done ---
echo "========================================="
echo "  Setup complete!"
echo "========================================="
echo ""
echo "Quick start:"
echo "  1. Make your changes (HTML, CSS, JS, viz data)"
echo "  2. Commit with: ./scripts/collab_commit.sh \"description\""
echo "     (This auto-logs COC entries and fires forensic hooks)"
echo "  3. Push normally: git push"
echo ""
echo "Rules:"
echo "  - Don't modify rawdata/ (read-only)"
echo "  - Don't edit forensic/ directly (hooks handle it)"
echo "  - One commit per unit of work"
echo "  - New dashboard pages need admin coverage (tell the researcher)"
echo ""
echo "Need help? Read CONTRIBUTING.md or ask the researcher."
