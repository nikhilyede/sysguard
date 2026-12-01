#!/usr/bin/env python3
"""Publish a strictly allowlisted, read-only public status snapshot."""
import json
import math
import os
import re
import tempfile
from datetime import datetime, timezone
from app import collect_status, WEB_DIR


def _percent(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return round(max(0.0, min(100.0, float(value))), 1)


def sanitize_public_snapshot(source):
    """Return only aggregate percentages and non-identifying release metadata."""
    source = source if isinstance(source, dict) else {}
    metrics = source.get("metrics") if isinstance(source.get("metrics"), dict) else {}
    disk = metrics.get("disk") if isinstance(metrics.get("disk"), dict) else {}
    timestamp = source.get("timestamp")
    try:
        timestamp = datetime.fromisoformat(timestamp).astimezone(timezone.utc).isoformat()
    except (TypeError, ValueError):
        timestamp = datetime.now(timezone.utc).isoformat()
    version = str(source.get("project_version", "2.0.0"))[:32]
    if not re.fullmatch(r"[A-Za-z0-9.+_-]+", version):
        version = "2.0.0"
    safe = {
        "timestamp": timestamp,
        "project_version": version,
        "hostname": "SysGuard demo host",
        "operating_system": "Linux",
        "metrics": {
            "cpu": _percent(metrics.get("cpu")),
            "memory": _percent(metrics.get("memory")),
            "disk": {"mount": "root filesystem", "used_percent": _percent(disk.get("used_percent"))},
            "filesystems": [],
            "uptime_seconds": None,
        },
        "thresholds": {
            key: int(source.get("thresholds", {}).get(key, 80))
            if isinstance(source.get("thresholds", {}).get(key, 80), (int, float))
            and 1 <= source.get("thresholds", {}).get(key, 80) <= 100
            else 80
            for key in ("cpu", "memory", "disk")
        },
        "services": [], "backups": [], "reports": [], "logs": [], "warnings": [],
        "alerts": {"active": [], "history": [], "active_count": 0},
        "public_snapshot": True,
        "snapshot_generated_at": datetime.now(timezone.utc).isoformat(),
        "snapshot_note": "Read-only aggregate demo. Live Linux operations require pairing with the authenticated local agent.",
    }
    return safe


def main():
    data = sanitize_public_snapshot(collect_status())
    WEB_DIR.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".status-", suffix=".json", dir=WEB_DIR)
    try:
        os.fchmod(fd, 0o644)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, WEB_DIR / "status.json")
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    print(f"Public snapshot updated: {WEB_DIR / 'status.json'}")


if __name__ == "__main__":
    main()
