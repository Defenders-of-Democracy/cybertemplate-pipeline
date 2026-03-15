#!/usr/bin/env bash
#
# OpenTimestamps Evidence Timestamping
# Creates cryptographic proof that evidence existed at a specific time
#
# Usage: ./timestamp_evidence.sh [CID]
#
# Requires: ots (OpenTimestamps client)
# Install: pip install opentimestamps-client

set -euo pipefail

GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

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

# Check if ots is installed
if ! command -v ots >/dev/null 2>&1; then
  log_error "OpenTimestamps client (ots) is not installed!"
  echo ""
  echo "Install with:"
  echo "  pip install opentimestamps-client"
  echo ""
  echo "Or:"
  echo "  pip3 install opentimestamps-client"
  echo ""
  echo "Learn more: https://opentimestamps.org"
  exit 1
fi

# Get repository root
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TIMESTAMP_DIR="${REPO_ROOT}/timestamps"
mkdir -p "$TIMESTAMP_DIR"

# Get CID from argument or file
CID="${1:-}"
if [[ -z "$CID" ]]; then
  CID_FILE="${REPO_ROOT}/.ipfs-cid"
  if [[ -f "$CID_FILE" ]]; then
    CID=$(cat "$CID_FILE")
  else
    log_error "No CID provided and .ipfs-cid file not found"
    echo "Usage: $0 <CID>" >&2
    exit 1
  fi
fi

log_info "Timestamping CID: ${CID}"

# Create a file with the CID for timestamping
CID_FILE="${TIMESTAMP_DIR}/cid-$(date +%Y%m%d-%H%M%S).txt"
echo "$CID" > "$CID_FILE"

# Also timestamp the evidence manifest if it exists
MANIFEST_FILE="${REPO_ROOT}/evidence_manifest.json"

# Timestamp the CID file
log_step "Creating OpenTimestamps proof for CID..."
ots stamp "$CID_FILE"

if [[ -f "${CID_FILE}.ots" ]]; then
  log_info "Timestamp proof created: ${CID_FILE}.ots"
else
  log_error "Failed to create timestamp proof"
  exit 1
fi

# Timestamp the manifest if it exists
if [[ -f "$MANIFEST_FILE" ]]; then
  log_step "Creating OpenTimestamps proof for evidence manifest..."
  ots stamp "$MANIFEST_FILE"
  
  if [[ -f "${MANIFEST_FILE}.ots" ]]; then
    log_info "Manifest timestamp created: ${MANIFEST_FILE}.ots"
  fi
fi

# Create comprehensive timestamp record
RECORD_FILE="${TIMESTAMP_DIR}/timestamp-record-$(date +%Y%m%d-%H%M%S).json"
cat > "$RECORD_FILE" <<EOF
{
  "ipfs_cid": "${CID}",
  "timestamp_created": "$(date -u +%Y-%m-%dT%H:%M:%SZ)",
  "ots_proofs": [
    "${CID_FILE}.ots"$(if [[ -f "${MANIFEST_FILE}.ots" ]]; then echo ",
    \"${MANIFEST_FILE}.ots\""; fi)
  ],
  "verification_instructions": "ots verify <file>.ots",
  "blockchain_anchoring": "Bitcoin blockchain (confirmations may take hours)",
  "gateway_urls": [
    "https://ipfs.io/ipfs/${CID}",
    "https://cloudflare-ipfs.com/ipfs/${CID}",
    "https://dweb.link/ipfs/${CID}"
  ]
}
EOF

log_info "Timestamp record created: ${RECORD_FILE}"

echo ""
echo "═══════════════════════════════════════════════════════"
echo "OpenTimestamps Proof Created!"
echo "═══════════════════════════════════════════════════════"
echo ""
echo "CID: ${CID}"
echo "Proof file: ${CID_FILE}.ots"
echo ""
echo "This creates a cryptographic proof that this CID existed at"
echo "this time, anchored to the Bitcoin blockchain."
echo ""
echo "Verification (after Bitcoin confirmation, ~hours):"
echo "  ots verify ${CID_FILE}.ots"
echo ""
echo "Upgrade proof (fetch Bitcoin attestation):"
echo "  ots upgrade ${CID_FILE}.ots"
echo ""
echo "Share proof file (.ots) alongside evidence for verification"
echo ""

# Try to upgrade immediately (will work if prior timestamps exist)
log_step "Attempting to fetch Bitcoin attestations..."
if ots upgrade "${CID_FILE}.ots" 2>/dev/null; then
  log_info "Proof upgraded with blockchain attestations!"
  echo ""
  echo "Verify now with:"
  echo "  ots verify ${CID_FILE}.ots"
else
  log_warn "Bitcoin attestation not yet available (this is normal)"
  log_warn "Run 'ots upgrade ${CID_FILE}.ots' in a few hours to fetch"
fi

echo ""
log_info "Timestamping complete!"
echo ""
echo "All timestamp files saved to: ${TIMESTAMP_DIR}/"
