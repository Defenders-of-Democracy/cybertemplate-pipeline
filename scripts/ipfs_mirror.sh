#!/usr/bin/env bash
set -euo pipefail

require_cmd() {
  command -v "$1" >/dev/null 2>&1 || {
    echo "Missing required command: $1" >&2
    exit 1
  }
}

SOURCE_DIR="${SOURCE_DIR:-/srv/cybertemplate/current}"
STATE_DIR="${STATE_DIR:-/srv/cybertemplate/ipfs-state}"
IPFS_GATEWAY="${IPFS_GATEWAY:-https://ipfs.io/ipfs}"
PIN_REMOTE_ENDPOINT="${PIN_REMOTE_ENDPOINT:-}"
PIN_REMOTE_TOKEN="${PIN_REMOTE_TOKEN:-}"
UNPIN_PREVIOUS="${UNPIN_PREVIOUS:-false}"

require_cmd find
require_cmd sort
require_cmd sha256sum
require_cmd ipfs

mkdir -p "$STATE_DIR"

fingerprint="$({
  find "$SOURCE_DIR" -type f -not -path '*/.git/*' -print0 \
    | sort -z \
    | while IFS= read -r -d '' file_path; do
        sha256sum "$file_path"
      done
} | sha256sum | awk '{print $1}')"

latest_hash_file="${STATE_DIR}/latest.hash"
latest_cid_file="${STATE_DIR}/latest.cid"

if [[ -f "$latest_hash_file" ]] && [[ "$(cat "$latest_hash_file")" == "$fingerprint" ]]; then
  echo "No content changes detected. Current CID: $(cat "$latest_cid_file" 2>/dev/null || echo "unknown")"
  exit 0
fi

cid="$(ipfs add -Qr --cid-version=1 --raw-leaves "$SOURCE_DIR")"
ipfs pin add "$cid" >/dev/null

previous_cid="$(cat "$latest_cid_file" 2>/dev/null || true)"

if [[ -n "$PIN_REMOTE_ENDPOINT" && -n "$PIN_REMOTE_TOKEN" ]]; then
  require_cmd curl
  curl -fsSL -X POST "$PIN_REMOTE_ENDPOINT" \
    -H "Authorization: Bearer ${PIN_REMOTE_TOKEN}" \
    -H 'Content-Type: application/json' \
    -d "{\"cid\":\"${cid}\",\"name\":\"cybertemplate-mirror\"}" >/dev/null
fi

if [[ "$UNPIN_PREVIOUS" == "true" ]] && [[ -n "$previous_cid" ]] && [[ "$previous_cid" != "$cid" ]]; then
  ipfs pin rm "$previous_cid" >/dev/null || true
fi

echo "$fingerprint" >"$latest_hash_file"
echo "$cid" >"$latest_cid_file"

cat >"${STATE_DIR}/latest.json" <<EOF
{
  "mirrored_at": "$(date -u +%Y-%m-%dT%H:%M:%SZ)",
  "fingerprint": "${fingerprint}",
  "ipfs_cid": "${cid}",
  "gateway_url": "${IPFS_GATEWAY}/${cid}"
}
EOF

echo "Mirrored clearweb state to CID: ${cid}"
echo "Gateway URL: ${IPFS_GATEWAY}/${cid}"
