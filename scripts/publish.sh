#!/usr/bin/env bash
set -euo pipefail

require_cmd() {
  command -v "$1" >/dev/null 2>&1 || {
    echo "Missing required command: $1" >&2
    exit 1
  }
}

SOURCE_DIR="${SOURCE_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
DEPLOY_ROOT="${DEPLOY_ROOT:-/srv/cybertemplate}"
RELEASES_DIR="${RELEASES_DIR:-${DEPLOY_ROOT}/releases}"
CURRENT_LINK="${CURRENT_LINK:-${DEPLOY_ROOT}/current}"
PUBLISH_LOG_DIR="${PUBLISH_LOG_DIR:-${DEPLOY_ROOT}/published}"
KEEP_RELEASES="${KEEP_RELEASES:-10}"
IPFS_GATEWAY="${IPFS_GATEWAY:-https://ipfs.io/ipfs}"
PIN_REMOTE_ENDPOINT="${PIN_REMOTE_ENDPOINT:-}"
PIN_REMOTE_TOKEN="${PIN_REMOTE_TOKEN:-}"

require_cmd rsync
require_cmd ipfs
require_cmd date
require_cmd mv
require_cmd ln

timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
short_sha="$(git -C "$SOURCE_DIR" rev-parse --short HEAD 2>/dev/null || echo "local")"
release_name="${timestamp}-${short_sha}"
release_dir="${RELEASES_DIR}/${release_name}"

mkdir -p "$RELEASES_DIR" "$PUBLISH_LOG_DIR"

rsync -a --delete \
  --exclude '.git/' \
  --exclude '.github/' \
  --exclude '__pycache__/' \
  --exclude '.pytest_cache/' \
  --exclude '.venv/' \
  --exclude 'node_modules/' \
  --exclude '*.log' \
  "$SOURCE_DIR/" "$release_dir/"

# Atomic switch to the new clearweb release.
ln -sfn "$release_dir" "${CURRENT_LINK}.next"
mv -Tf "${CURRENT_LINK}.next" "$CURRENT_LINK"

cid="$(ipfs add -Qr --cid-version=1 --raw-leaves "$release_dir")"
ipfs pin add "$cid" >/dev/null

if [[ -n "$PIN_REMOTE_ENDPOINT" && -n "$PIN_REMOTE_TOKEN" ]]; then
  require_cmd curl
  curl -fsSL -X POST "$PIN_REMOTE_ENDPOINT" \
    -H "Authorization: Bearer ${PIN_REMOTE_TOKEN}" \
    -H 'Content-Type: application/json' \
    -d "{\"cid\":\"${cid}\",\"name\":\"cybertemplate-${release_name}\"}" >/dev/null
fi

published_at="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
record_path="${PUBLISH_LOG_DIR}/${release_name}.json"

cat >"$record_path" <<EOF
{
  "release": "${release_name}",
  "published_at": "${published_at}",
  "source_dir": "${SOURCE_DIR}",
  "release_dir": "${release_dir}",
  "clearweb_current": "${CURRENT_LINK}",
  "ipfs_cid": "${cid}",
  "ipfs_gateway_url": "${IPFS_GATEWAY}/${cid}"
}
EOF

cp "$record_path" "${PUBLISH_LOG_DIR}/latest.json"

if [[ "$KEEP_RELEASES" =~ ^[0-9]+$ ]] && (( KEEP_RELEASES > 0 )); then
  mapfile -t existing_releases < <(find "$RELEASES_DIR" -mindepth 1 -maxdepth 1 -type d | sort)
  release_count="${#existing_releases[@]}"
  if (( release_count > KEEP_RELEASES )); then
    delete_count=$((release_count - KEEP_RELEASES))
    for old_release in "${existing_releases[@]:0:delete_count}"; do
      rm -rf "$old_release"
    done
  fi
fi

echo "Published clearweb release: ${release_name}"
echo "Pinned CID: ${cid}"
echo "Gateway URL: ${IPFS_GATEWAY}/${cid}"
