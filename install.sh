#!/usr/bin/env bash
set -Eeuo pipefail
PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
TARGET="/usr/local/bin/sysguard"
[[ -f "$PROJECT_DIR/sysguard" && -f "$PROJECT_DIR/config/sysguard.conf" ]] || { echo "ERROR: Incomplete SysGuard project directory." >&2; exit 1; }
for script in "$PROJECT_DIR"/scripts/*.sh "$PROJECT_DIR"/scripts/agent-pair; do
    [[ -f "$script" ]] || { echo "ERROR: Missing script: $script" >&2; exit 1; }
done
if [[ -L "$TARGET" ]]; then
    current="$(readlink -f -- "$TARGET" || true)"
    if [[ "$current" == "$PROJECT_DIR/sysguard" ]]; then
        echo "SysGuard is already installed from this directory."
    else
        echo "ERROR: $TARGET already points to another location: ${current:-broken symlink}" >&2
        echo "Back it up or remove it manually before installing this copy. No changes were made." >&2
        exit 1
    fi
elif [[ -e "$TARGET" ]]; then
    echo "ERROR: $TARGET already exists and is not a symlink. Refusing to overwrite it." >&2
    exit 1
else
    chmod 755 "$PROJECT_DIR/sysguard" "$PROJECT_DIR"/scripts/*.sh "$PROJECT_DIR/scripts/agent-pair"
    echo "Installing the SysGuard command..."
    sudo install -d -m 0755 /usr/local/bin
    # ln is atomic and fails safely if another process creates TARGET first.
    sudo ln -s -- "$PROJECT_DIR/sysguard" "$TARGET"
fi
printf '\nInstallation complete.\n\nNext steps:\n  sysguard agent setup\n  sysguard agent pair\n  sysguard dashboard open\n'
