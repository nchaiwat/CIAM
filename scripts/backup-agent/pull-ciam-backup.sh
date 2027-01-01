#!/usr/bin/env bash
# Window Asia Central IAM - Off-Site Backup Pull Agent for Linux / Synology NAS
# Security: Never hardcode API keys in this file. Export CIAM_BACKUP_API_KEY in env or pass --api-key.
#
# Cron example (Daily at 03:00 AM):
#   0 3 * * * CIAM_BACKUP_API_KEY="<YOUR_BACKUP_API_KEY>" /opt/ciam/pull-ciam-backup.sh --dest /volume1/backups/ciam --retention-days 30 >> /var/log/ciam-backup-pull.log 2>&1

set -euo pipefail

CIAM_URL="https://ciam.windowasia.com"
API_KEY="${CIAM_BACKUP_API_KEY:-}"
DEST_DIR="/var/backups/ciam"
RETENTION_DAYS=30

while [[ $# -gt 0 ]]; do
  case "$1" in
    --url) CIAM_URL="$2"; shift 2 ;;
    --api-key) API_KEY="$2"; shift 2 ;;
    --dest) DEST_DIR="$2"; shift 2 ;;
    --retention-days) RETENTION_DAYS="$2"; shift 2 ;;
    *) echo "Unknown arg: $1" >&2; exit 1 ;;
  esac
done

if [[ -z "$API_KEY" ]]; then
  echo "ERROR: Set CIAM_BACKUP_API_KEY env var or pass --api-key <KEY>" >&2
  exit 1
fi

mkdir -p "$DEST_DIR"
BASE="${CIAM_URL%/}"

META_JSON="$(curl -fsSL -H "X-Backup-API-Key: $API_KEY" "$BASE/api/v1/backups/pull/latest")"
FILENAME="$(printf '%s' "$META_JSON" | python3 -c "import sys,json; print(json.load(sys.stdin)['filename'])")"
EXPECTED_SHA="$(printf '%s' "$META_JSON" | python3 -c "import sys,json; print((json.load(sys.stdin).get('sha256') or '').lower())")"

TARGET_FILE="$DEST_DIR/$FILENAME"
if [[ -f "$TARGET_FILE" && -n "$EXPECTED_SHA" ]]; then
  EXISTING_SHA="$(sha256sum "$TARGET_FILE" | awk '{print tolower($1)}')"
  if [[ "$EXISTING_SHA" == "$EXPECTED_SHA" ]]; then
    echo "[OK] Already verified: $FILENAME"
    exit 0
  fi
fi

TMP_FILE="$TARGET_FILE.tmp"
echo "[DOWNLOAD] Fetching $FILENAME ..."
curl -fsSL -H "X-Backup-API-Key: $API_KEY" "$BASE/api/v1/backups/pull/latest/download" -o "$TMP_FILE"

ACTUAL_SHA="$(sha256sum "$TMP_FILE" | awk '{print tolower($1)}')"
if [[ -n "$EXPECTED_SHA" && "$ACTUAL_SHA" != "$EXPECTED_SHA" ]]; then
  rm -f "$TMP_FILE"
  echo "ERROR: SHA-256 mismatch! expected=$EXPECTED_SHA actual=$ACTUAL_SHA" >&2
  exit 1
fi

mv -f "$TMP_FILE" "$TARGET_FILE"
printf '%s  %s\n' "$ACTUAL_SHA" "$FILENAME" > "$TARGET_FILE.sha256"
echo "[OK] Saved & verified: $TARGET_FILE"

if [[ "$RETENTION_DAYS" -gt 0 ]]; then
  find "$DEST_DIR" -maxdepth 1 -type f -name "ciam_backup_*.tar.gz*" -mtime "+$RETENTION_DAYS" -delete
fi
echo "[DONE] Off-site pull completed."
