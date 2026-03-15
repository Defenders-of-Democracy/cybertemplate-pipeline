#!/usr/bin/env bash
#
# Quick IPFS Pin Script
# One command to pin the cybertemplate site to IPFS
#
# Usage: ./quick_pin.sh [--remote]
#   --remote: Also pin to remote services (requires env vars)

set -euo pipefail

# Colors
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

log_info() {
  echo -e "${GREEN}✓${NC} $1"
}

log_step() {
  echo -e "${BLUE}→${NC} $1"
}

log_warn() {
  echo -e "${YELLOW}⚠${NC} $1"
}

log_error() {
  echo -e "${RED}✗${NC} $1"
}

# Check if IPFS is installed
if ! command -v ipfs >/dev/null 2>&1; then
  log_error "IPFS (Kubo) is not installed!"
  echo ""
  echo "Install instructions:"
  echo "  macOS:   brew install ipfs"
  echo "  Linux:   See https://docs.ipfs.tech/install/command-line/"
  echo "  Windows: choco install go-ipfs"
  echo ""
  echo "Or use IPFS Desktop: https://github.com/ipfs/ipfs-desktop/releases"
  exit 1
fi

# Check if IPFS daemon is running
if ! ipfs id >/dev/null 2>&1; then
  log_error "IPFS daemon is not running!"
  echo ""
  echo "Start the daemon with:"
  echo "  ipfs daemon &"
  echo ""
  echo "Or use IPFS Desktop (GUI)"
  exit 1
fi

log_info "IPFS daemon is running"

# Get repository root
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

log_step "Adding site to IPFS..."

# Exclude unnecessary files
EXCLUDES=(
  ".git"
  ".github"
  "node_modules"
  "__pycache__"
  ".pytest_cache"
  ".venv"
  "*.log"
  ".DS_Store"
  "Thumbs.db"
)

# Build exclude flags
EXCLUDE_FLAGS=""
for pattern in "${EXCLUDES[@]}"; do
  EXCLUDE_FLAGS="$EXCLUDE_FLAGS --ignore=$pattern"
done

# Add to IPFS with CIDv1 and raw leaves for better performance
CID=$(eval "ipfs add -Qr --cid-version=1 --raw-leaves $EXCLUDE_FLAGS .")

if [[ -z "$CID" ]]; then
  log_error "Failed to add content to IPFS"
  exit 1
fi

log_info "Content added to IPFS"
echo ""
echo "═══════════════════════════════════════════════════════"
echo "  CID: ${CID}"
echo "═══════════════════════════════════════════════════════"
echo ""

# Pin locally
log_step "Pinning content locally..."
ipfs pin add "$CID" >/dev/null 2>&1 || log_warn "Content already pinned locally"
log_info "Pinned locally"

# Save CID to file
CID_FILE="${REPO_ROOT}/.ipfs-cid"
echo "$CID" > "$CID_FILE"
log_info "CID saved to .ipfs-cid"

# Output gateway URLs
echo ""
echo "Gateway URLs:"
echo "  • https://ipfs.io/ipfs/${CID}"
echo "  • https://cloudflare-ipfs.com/ipfs/${CID}"
echo "  • https://dweb.link/ipfs/${CID}"
echo "  • http://localhost:8080/ipfs/${CID}"
echo ""

# Remote pinning (optional)
REMOTE_PIN=false
if [[ "${1:-}" == "--remote" ]]; then
  REMOTE_PIN=true
fi

if [[ "$REMOTE_PIN" == "true" ]]; then
  log_step "Pinning to remote services..."
  
  # Pinata
  if [[ -n "${PINATA_JWT:-}" ]]; then
    log_step "Pinning to Pinata..."
    bash "${REPO_ROOT}/scripts/pin_to_pinata.sh" "$CID" || log_warn "Pinata pinning failed"
  else
    log_warn "PINATA_JWT not set, skipping Pinata"
  fi
  
  # web3.storage
  if [[ -n "${WEB3_STORAGE_TOKEN:-}" ]]; then
    log_step "Pinning to web3.storage..."
    bash "${REPO_ROOT}/scripts/pin_to_web3storage.sh" "$CID" || log_warn "web3.storage pinning failed"
  else
    log_warn "WEB3_STORAGE_TOKEN not set, skipping web3.storage"
  fi
fi

# Verify pin
log_step "Verifying pin is accessible..."
if ipfs cat "/ipfs/${CID}/index.html" >/dev/null 2>&1; then
  log_info "Pin verified successfully!"
else
  log_warn "Could not verify pin locally"
fi

echo ""
log_info "IPFS pinning complete!"
echo ""
echo "Share this site with: ipfs://${CID}"
echo "Or via gateway: https://ipfs.io/ipfs/${CID}"
echo ""
echo "To pin to remote services, run:"
echo "  ./quick_pin.sh --remote"
echo ""
