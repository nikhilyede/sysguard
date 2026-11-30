#!/usr/bin/env bash
# Create verified, atomic SysGuard source/config backups.
set -Eeuo pipefail
PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
CONFIG_FILE="$PROJECT_DIR/config/sysguard.conf"
[[ -f "$CONFIG_FILE" ]] || { echo "ERROR: Configuration file not found: $CONFIG_FILE" >&2; exit 1; }
# shellcheck source=/dev/null
source "$CONFIG_FILE"
resolve_project_path() { local p="$1"; if [[ "$p" = /* ]]; then printf '%s\n' "$p"; else printf '%s/%s\n' "$PROJECT_DIR" "$p"; fi; }
BACKUP_DIR="$(resolve_project_path "${BACKUP_DIR:-backups}")"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-7}"
[[ "$RETENTION_DAYS" =~ ^[0-9]+$ ]] && (( RETENTION_DAYS >= 1 && RETENTION_DAYS <= 3650 )) || { echo "ERROR: BACKUP_RETENTION_DAYS must be 1..3650" >&2; exit 1; }
LOG_DIR="$PROJECT_DIR/logs"; LOG_FILE="$LOG_DIR/backup.log"
mkdir -p "$BACKUP_DIR" "$LOG_DIR"

PROJECT_REAL="$(cd "$PROJECT_DIR" && pwd -P)"
BACKUP_REAL="$(cd "$BACKUP_DIR" && pwd -P)"
if [[ "$BACKUP_REAL" == "$PROJECT_REAL" ]]; then
    echo "ERROR: BACKUP_DIR cannot be the SysGuard project directory." >&2
    exit 1
fi

log_message() { printf '[%s] %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$1" | tee -a "$LOG_FILE"; }
TIMESTAMP="$(date '+%Y-%m-%d_%H-%M-%S')_$$"
FINAL="$BACKUP_DIR/sysguard_backup_$TIMESTAMP.tar.gz"
TEMP="$(mktemp "$BACKUP_DIR/.sysguard-backup.XXXXXX.tar.gz")"
cleanup() {
    if [[ -n "${TEMP:-}" && -e "$TEMP" ]]; then
        rm -f -- "$TEMP"
    fi
}
trap cleanup EXIT
log_message "Backup process started"
# Exclude all runtime/private artifacts, including pairing credentials and generated reports.
EXCLUDES=(--exclude='./.git' --exclude='./backups' --exclude='./logs' --exclude='./reports'
  --exclude='*/__pycache__' --exclude='*/__pycache__/*' --exclude='./.venv' --exclude='./venv'
  --exclude='*.pyc' --exclude='*.env' --exclude='*.key' --exclude='*.pem'
  --exclude='*/.agent-pairing.json')
case "$BACKUP_DIR/" in
  "$PROJECT_DIR"/*)
    BACKUP_REL="${BACKUP_DIR#"$PROJECT_DIR"/}"
    EXCLUDES+=(--exclude="./$BACKUP_REL")
    ;;
esac
tar -czf "$TEMP" -C "$PROJECT_DIR" "${EXCLUDES[@]}" .
tar -tzf "$TEMP" >/dev/null
mv -- "$TEMP" "$FINAL"
TEMP=""
log_message "Verified backup created: $(basename "$FINAL")"
echo "Backup completed successfully."
echo "Archive: $FINAL"
echo "Size: $(du -h "$FINAL" | awk '{print $1}')"
find "$BACKUP_DIR" -maxdepth 1 -type f -name 'sysguard_backup_*.tar.gz' -mtime "+$RETENTION_DAYS" -print -delete |
while IFS= read -r removed; do log_message "Expired backup removed: $(basename "$removed")"; done
log_message "Backup process completed"
