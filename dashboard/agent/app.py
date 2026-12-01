#!/usr/bin/env python3
"""SysGuard live Linux monitoring API and authenticated operations."""
from __future__ import annotations

import os
import re
import json
import fcntl
import tempfile
import ipaddress
import secrets
import shutil
import subprocess
import time
from datetime import datetime, timezone, timedelta
from functools import wraps
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory, session

APP_DIR = Path(__file__).resolve().parent
PROJECT_DIR = Path(os.environ.get("SYSGUARD_HOME", APP_DIR.parents[1])).resolve()
WEB_DIR = APP_DIR.parent / "web"
CONFIG = PROJECT_DIR / "config" / "sysguard.conf"
API_TOKEN = os.environ.get("SYSGUARD_API_TOKEN", "")
SESSION_SECRET = os.environ.get("SYSGUARD_SESSION_SECRET", "")
PAIRING_FILE = PROJECT_DIR / "logs" / ".agent-pairing.json"
PAIRING_ATTEMPTS_FILE = PROJECT_DIR / "logs" / ".agent-pairing-attempts.json"
PAIRING_MAX_ATTEMPTS = 5


def save_pairing_attempts(path, attempts):
    """Atomically save shared rate-limit state with private file permissions."""
    fd, temporary_name = tempfile.mkstemp(
        prefix=".pairing-attempts-", dir=path.parent
    )
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            fd = -1
            json.dump(attempts, handle)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_name, path)
    finally:
        if fd >= 0:
            os.close(fd)
        if os.path.exists(temporary_name):
            os.unlink(temporary_name)
DASHBOARD_RESTART_ENABLED = False  # Explicitly opt-in only after a separate privilege design.
ALLOWED_ORIGINS = {
    x.strip()
    for x in os.environ.get("SYSGUARD_ALLOWED_ORIGINS", "").split(",")
    if x.strip()
}
BACKUP_DIR = Path(os.environ.get("SYSGUARD_BACKUP_DIR", PROJECT_DIR / "backups"))
REPORT_DIR = Path(os.environ.get("SYSGUARD_REPORT_DIR", PROJECT_DIR / "reports"))
LOG_FILE = Path(os.environ.get("SYSGUARD_LOG_FILE", PROJECT_DIR / "logs" / "sysguard.log"))
ALERT_LOG_FILE = PROJECT_DIR / "logs" / "alerts.jsonl"
ALERT_STATE_FILE = PROJECT_DIR / "logs" / ".alert-state.json"
ALERT_LOCK_FILE = PROJECT_DIR / "logs" / ".alert-state.lock"
ALERT_LOG_MAX_BYTES = 1024 * 1024
ALERT_LOG_ROTATIONS = 3

app = Flask(__name__, static_folder=None)
app.secret_key = SESSION_SECRET or None
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Strict",
    SESSION_COOKIE_SECURE=False,
    PERMANENT_SESSION_LIFETIME=timedelta(days=30),
)


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def read_config():
    values = {
        "cpu": 80,
        "memory": 80,
        "disk": 80,
        "backup_retention_days": 7,
        "services": ["ssh", "nginx"],
        "version": "2.0.0",
    }
    if not CONFIG.is_file():
        return values

    raw = CONFIG.read_text(errors="replace")
    keys = {
        "CPU_THRESHOLD": "cpu",
        "MEMORY_THRESHOLD": "memory",
        "DISK_THRESHOLD": "disk",
        "BACKUP_RETENTION_DAYS": "backup_retention_days",
    }
    for source, target in keys.items():
        match = re.search(rf"^\s*{source}\s*=\s*['\"]?(\d+)", raw, re.M)
        if match:
            values[target] = int(match.group(1))

    version = re.search(r"^\s*VERSION\s*=\s*['\"]([^'\"]+)", raw, re.M)
    if version:
        values["version"] = version.group(1).strip()

    match = re.search(r"^\s*SERVICES\s*=\s*\((.*?)\)", raw, re.M | re.S)
    if match:
        services = re.findall(r"""['"]([A-Za-z0-9_.@-]+)['"]""", match.group(1))
        if services:
            values["services"] = services

    return values


def authorized(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        supplied = request.headers.get("X-SysGuard-Token", "")
        if API_TOKEN and supplied and secrets.compare_digest(supplied, API_TOKEN):
            return fn(*args, **kwargs)

        if SESSION_SECRET and session.get("sysguard_paired"):
            if request.method not in ("GET", "HEAD", "OPTIONS"):
                allowed_hosts = {"127.0.0.1:8765", "localhost:8765"}
                origin = request.headers.get("Origin", "")
                if request.host not in allowed_hosts or origin != f"http://{request.host}":
                    return jsonify(error="Request origin rejected."), 403
            return fn(*args, **kwargs)

        if not API_TOKEN and not SESSION_SECRET:
            return jsonify(error="Authentication is not configured."), 503
        return jsonify(error="Unauthorized. Pair this browser with the local agent."), 401
    return wrapper


@app.after_request
def security_headers(response):
    origin = request.headers.get("Origin")
    if origin and origin in ALLOWED_ORIGINS:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Vary"] = "Origin"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type, X-SysGuard-Token"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.route("/api/<path:_path>", methods=["OPTIONS"])
def options(_path):
    return "", 204


def local_pairing_request():
    try:
        remote = ipaddress.ip_address(request.remote_addr or "")
    except ValueError:
        return False

    allowed_hosts = {"127.0.0.1:8765", "localhost:8765"}
    return remote.is_loopback and request.host in allowed_hosts


@app.get("/api/session/status")
def session_status():
    return jsonify(paired=bool(SESSION_SECRET and session.get("sysguard_paired")))


@app.post("/api/session/pair")
def pair_session():
    if not SESSION_SECRET:
        return jsonify(error="Browser sessions are not configured."), 503

    if not local_pairing_request():
        return jsonify(error="Pairing is only allowed through the local dashboard."), 403

    if request.headers.get("Origin") != f"http://{request.host}":
        return jsonify(error="Invalid request origin."), 403

    payload = request.get_json(silent=True) or {}
    supplied = str(payload.get("code", "")).strip()
    if not supplied:
        return jsonify(error="No active pairing code. Generate one in your WSL terminal."), 401

    client = request.remote_addr or "local"
    now = time.time()

    try:
        PAIRING_FILE.parent.mkdir(parents=True, exist_ok=True)
        os.chmod(PAIRING_FILE.parent, 0o700)

        # The pairing utility and every Gunicorn worker use this same lock.
        lock_path = PAIRING_FILE.with_name(PAIRING_FILE.name + ".lock")
        lock_path.touch(mode=0o600, exist_ok=True)
        os.chmod(lock_path, 0o600)

        with lock_path.open("a+") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)

            if PAIRING_ATTEMPTS_FILE.is_file():
                stored = json.loads(
                    PAIRING_ATTEMPTS_FILE.read_text(encoding="utf-8")
                )
                if not isinstance(stored, dict):
                    raise ValueError("Invalid pairing-attempt state")
            else:
                stored = {}

            # Retain only valid attempts within the rolling five-minute window.
            attempts_by_client = {}
            for address, timestamps in stored.items():
                if not isinstance(address, str) or not isinstance(timestamps, list):
                    continue

                valid = [
                    stamp for stamp in timestamps
                    if isinstance(stamp, (int, float))
                    and not isinstance(stamp, bool)
                    and 0 <= now - stamp < 300
                ]
                if valid:
                    attempts_by_client[address] = valid

            attempts = attempts_by_client.get(client, [])

            if len(attempts) >= PAIRING_MAX_ATTEMPTS:
                save_pairing_attempts(PAIRING_ATTEMPTS_FILE, attempts_by_client)
                return jsonify(
                    error="Too many pairing attempts. Wait five minutes and generate a new code."
                ), 429

            if not PAIRING_FILE.is_file():
                save_pairing_attempts(PAIRING_ATTEMPTS_FILE, attempts_by_client)
                return jsonify(
                    error="No active pairing code. Generate one in your Linux terminal."
                ), 401

            record = json.loads(PAIRING_FILE.read_text(encoding="utf-8"))
            expected = str(record.get("code", ""))
            expires = float(record.get("expires_at", 0))

            if now > expires:
                PAIRING_FILE.unlink(missing_ok=True)
                save_pairing_attempts(PAIRING_ATTEMPTS_FILE, attempts_by_client)
                return jsonify(
                    error="Pairing code expired. Generate a new one."
                ), 401

            if not expected or not secrets.compare_digest(supplied, expected):
                attempts.append(now)
                attempts_by_client[client] = attempts
                save_pairing_attempts(PAIRING_ATTEMPTS_FILE, attempts_by_client)
                return jsonify(error="Incorrect pairing code."), 401

            # Consume the one-time code and clear this client's attempts atomically
            # with respect to all other workers and the pairing utility.
            PAIRING_FILE.unlink(missing_ok=True)
            attempts_by_client.pop(client, None)
            save_pairing_attempts(PAIRING_ATTEMPTS_FILE, attempts_by_client)

    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        app.logger.exception("Could not safely process dashboard pairing")
        return jsonify(
            error="Pairing could not be completed. Generate a new code and try again."
        ), 503

    session.clear()
    session["sysguard_paired"] = True
    session.permanent = True
    return jsonify(ok=True, paired=True)


@app.post("/api/session/logout")
def session_logout():
    if request.host not in {"127.0.0.1:8765", "localhost:8765"}:
        return jsonify(error="Invalid local host."), 403
    if request.headers.get("Origin") != f"http://{request.host}":
        return jsonify(error="Invalid request origin."), 403
    session.clear()
    return jsonify(ok=True)


def cpu_percent():
    def read():
        fields = Path("/proc/stat").read_text().splitlines()[0].split()[1:]
        numbers = [int(value) for value in fields]
        return sum(numbers), numbers[3] + (numbers[4] if len(numbers) > 4 else 0)

    try:
        total_a, idle_a = read()
        time.sleep(0.35)
        total_b, idle_b = read()
        total_delta = total_b - total_a
        idle_delta = idle_b - idle_a
        if total_delta <= 0:
            return None
        return round(max(0, min(100, (total_delta - idle_delta) / total_delta * 100)), 1)
    except Exception:
        return None


def memory_percent():
    try:
        values = {}
        for line in Path("/proc/meminfo").read_text().splitlines():
            key, value = line.split(":", 1)
            values[key] = int(value.strip().split()[0])
        total = values["MemTotal"]
        available = values.get("MemAvailable", values.get("MemFree", 0))
        return round((total - available) / total * 100, 1) if total else None
    except Exception:
        return None


def disk_info():
    try:
        usage = shutil.disk_usage("/")
        return {
            "mount": "/",
            "used_percent": round(usage.used / usage.total * 100, 1),
            "used_bytes": usage.used,
            "total_bytes": usage.total,
            "free_bytes": usage.free,
        }
    except Exception:
        return {"mount": "/", "used_percent": None}


def filesystem_info():
    result = []
    try:
        output = subprocess.check_output(
            ["df", "-PT"], text=True, stderr=subprocess.DEVNULL, timeout=8
        )
        for line in output.splitlines()[1:]:
            fields = line.split()
            if len(fields) < 7:
                continue
            device, fs_type, size, used, available, percent, mount = fields[:7]
            if (
                fs_type in {"tmpfs", "devtmpfs", "squashfs"}
                or device.startswith("/dev/loop")
                or mount.startswith(("/snap/", "/usr/lib/wsl/", "/mnt/wsl"))
                or mount == "/init"
                or mount.startswith("/usr/lib/modules/")
            ):
                continue
            try:
                total = int(size) * 1024
                used_bytes = int(used) * 1024
                free_bytes = int(available) * 1024
                used_percent = float(percent.rstrip("%"))
            except ValueError:
                continue
            result.append({
                "mount": mount,
                "filesystem": device,
                "type": fs_type,
                "used_percent": used_percent,
                "used_bytes": used_bytes,
                "total_bytes": total,
                "free_bytes": free_bytes,
            })
    except Exception:
        pass
    return result


def service_status(name):
    if not re.fullmatch(r"[A-Za-z0-9_.@-]{1,80}", name):
        return {"name": name, "state": "invalid"}
    try:
        result = subprocess.run(
            ["systemctl", "is-active", name],
            capture_output=True, text=True, timeout=5
        )
        state = result.stdout.strip() or "unknown"
        return {"name": name, "state": state, "return_code": result.returncode}
    except Exception as exc:
        return {"name": name, "state": "unknown", "detail": str(exc)}


def list_files(folder, prefixes, limit=50):
    try:
        if not folder.exists():
            return []
        files = [
            path for path in folder.iterdir()
            if path.is_file() and any(path.name.startswith(prefix) for prefix in prefixes)
        ]
        files.sort(key=lambda path: path.stat().st_mtime, reverse=True)
        return [
            {
                "name": path.name,
                "size_bytes": path.stat().st_size,
                "modified": datetime.fromtimestamp(
                    path.stat().st_mtime, timezone.utc
                ).isoformat(),
            }
            for path in files[:limit]
        ]
    except Exception:
        return []


def tail_logs(limit=150):
    try:
        candidates = [LOG_FILE]
        if LOG_FILE.parent.exists():
            candidates.extend(
                sorted(
                    LOG_FILE.parent.glob(LOG_FILE.name + "-*"),
                    key=lambda path: path.stat().st_mtime,
                    reverse=True,
                )
            )
        existing = next((path for path in candidates if path.is_file() and path.stat().st_size), None)
        if not existing:
            return []
        lines = existing.read_text(errors="replace").splitlines()[-limit:]
        return [
            {
                "text": line,
                "level": (
                    "error" if "ERROR" in line.upper()
                    else "warning" if "WARNING" in line.upper()
                    else "info"
                ),
                "source": existing.name,
            }
            for line in lines
        ]
    except Exception:
        return []


def safe_uptime():
    try:
        return float(Path("/proc/uptime").read_text().split()[0])
    except (OSError, ValueError, IndexError):
        return None


def collect_resources():
    return {
        "timestamp": utc_now(),
        "cpu": cpu_percent(),
        "memory": memory_percent(),
        "disk": disk_info(),
        "filesystems": filesystem_info(),
        "uptime_seconds": safe_uptime(),
    }



def _rotate_alert_log():
    """Keep exactly ALERT_LOG_ROTATIONS archived JSONL alert logs."""
    if not ALERT_LOG_FILE.exists():
        return
    if ALERT_LOG_FILE.stat().st_size < ALERT_LOG_MAX_BYTES:
        return

    for index in range(ALERT_LOG_ROTATIONS, 1, -1):
        source = ALERT_LOG_FILE.with_name(
            f"{ALERT_LOG_FILE.name}.{index - 1}"
        )
        target = ALERT_LOG_FILE.with_name(
            f"{ALERT_LOG_FILE.name}.{index}"
        )
        if source.exists():
            source.replace(target)

    ALERT_LOG_FILE.replace(
        ALERT_LOG_FILE.with_name(f"{ALERT_LOG_FILE.name}.1")
    )


def _read_alert_history(limit=25):
    entries = []
    for index in range(ALERT_LOG_ROTATIONS, 0, -1):
        path = ALERT_LOG_FILE.with_name(f"{ALERT_LOG_FILE.name}.{index}")
        if path.is_file():
            try:
                entries.extend(
                    json.loads(line)
                    for line in path.read_text(errors="replace").splitlines()
                    if line.strip()
                )
            except (OSError, ValueError):
                pass
    if ALERT_LOG_FILE.is_file():
        try:
            entries.extend(
                json.loads(line)
                for line in ALERT_LOG_FILE.read_text(errors="replace").splitlines()
                if line.strip()
            )
        except (OSError, ValueError):
            pass
    return entries[-limit:][::-1]


def evaluate_alerts(resources, config, services):
    """Record only alert/recovery transitions; thresholds always come from config."""
    ALERT_LOG_FILE.parent.mkdir(parents=True, exist_ok=True)

    conditions = {}
    for key, label in (("cpu", "CPU"), ("memory", "Memory")):
        value = resources.get(key)
        threshold = config.get(key)
        if isinstance(value, (int, float)) and isinstance(threshold, (int, float)):
            conditions[key] = {
                "component": label,
                "value": round(float(value), 1),
                "threshold": threshold,
                "triggered": value >= threshold,
            }

    disk = resources.get("disk") or {}
    disk_value = disk.get("used_percent") if isinstance(disk, dict) else None
    disk_threshold = config.get("disk")
    if isinstance(disk_value, (int, float)) and isinstance(disk_threshold, (int, float)):
        conditions["disk"] = {
            "component": "Root disk",
            "value": round(float(disk_value), 1),
            "threshold": disk_threshold,
            "triggered": disk_value >= disk_threshold,
        }

    for service in services:
        name = str(service.get("name") or service.get("service") or "unknown")
        state = str(service.get("state") or service.get("status") or "unknown").lower()
        key = f"service:{name}"
        conditions[key] = {
            "component": f"Service: {name}",
            "value": state,
            "threshold": None,
            "triggered": state != "active",
        }

    with ALERT_LOCK_FILE.open("a+") as lock:
        os.chmod(ALERT_LOCK_FILE, 0o600)
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)

        try:
            state = json.loads(ALERT_STATE_FILE.read_text()) if ALERT_STATE_FILE.is_file() else {}
        except (OSError, ValueError):
            state = {}

        active = state.get("active", {})
        if not isinstance(active, dict):
            active = {}

        events = []
        now = utc_now()

        for key, condition in conditions.items():
            previous = active.get(key)
            if condition["triggered"]:
                current = {
                    **condition,
                    "key": key,
                    "started_at": previous.get("started_at", now) if previous else now,
                    "last_seen": now,
                }
                active[key] = current
                if previous is None:
                    events.append({
                        "timestamp": now,
                        "event": "ALERT",
                        "status": "ACTIVE",
                        **condition,
                    })
            elif previous is not None:
                events.append({
                    "timestamp": now,
                    "event": "RECOVERED",
                    "status": "RECOVERED",
                    "component": previous.get("component", key),
                    "value": condition["value"],
                    "threshold": condition["threshold"],
                })
                active.pop(key, None)

        # A service removed from SERVICES is no longer monitored.
        for key in list(active):
            if key.startswith("service:") and key not in conditions:
                previous = active.pop(key)
                events.append({
                    "timestamp": now,
                    "event": "MONITORING_REMOVED",
                    "status": "CLOSED",
                    "component": previous.get("component", key),
                    "value": previous.get("value"),
                    "threshold": previous.get("threshold"),
                })

        if events:
            _rotate_alert_log()
            fd = os.open(ALERT_LOG_FILE, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            try:
                os.fchmod(fd, 0o600)
                with os.fdopen(fd, "a", encoding="utf-8") as handle:
                    for event in events:
                        handle.write(json.dumps(event, separators=(",", ":")) + "\n")
            except Exception:
                raise

        fd, temporary_name = tempfile.mkstemp(
            prefix=".alert-state-", dir=ALERT_STATE_FILE.parent
        )
        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({"active": active}, handle)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary_name, ALERT_STATE_FILE)
        finally:
            if os.path.exists(temporary_name):
                os.unlink(temporary_name)

        history = _read_alert_history(25)
        active_items = sorted(active.values(), key=lambda item: item.get("started_at", ""))

        return {
            "active": active_items,
            "history": history,
            "active_count": len(active_items),
            "log_file": "logs/alerts.jsonl",
        }


def collect_status():
    resources = collect_resources()
    config = read_config()
    services = [service_status(name) for name in config["services"]]
    warnings = []
    alerts = evaluate_alerts(resources, config, services)

    for key, label in [
        ("cpu", "CPU"),
        ("memory", "Memory"),
    ]:
        value = resources.get(key)
        if value is not None and value >= config[key]:
            warnings.append(f"{label} threshold exceeded")

    disk_value = resources["disk"].get("used_percent")
    if disk_value is not None and disk_value >= config["disk"]:
        warnings.append("Disk threshold exceeded")

    if any(service["state"] != "active" for service in services):
        warnings.append("One or more monitored services are not active")

    try:
        hostname = subprocess.check_output(
            ["hostname"], text=True, timeout=2
        ).strip()
    except Exception:
        hostname = "Linux host"

    try:
        os_info = {}
        for line in Path("/etc/os-release").read_text().splitlines():
            if "=" in line:
                key, value = line.split("=", 1)
                os_info[key] = value.strip('"')
        operating_system = os_info.get("PRETTY_NAME", "Linux")
    except Exception:
        operating_system = "Linux"

    metrics = {
        "cpu": resources["cpu"],
        "memory": resources["memory"],
        "disk": resources["disk"],
        "filesystems": resources["filesystems"],
        "uptime_seconds": resources["uptime_seconds"],
    }

    return {
        "timestamp": resources["timestamp"],
        "hostname": hostname,
        "operating_system": operating_system,
        "metrics": metrics,
        "thresholds": config,
        "services": [{**item, "restart_allowed": False} for item in services],
        "backups": list_files(BACKUP_DIR, ["sysguard_backup_"]),
        "reports": list_files(REPORT_DIR, ["health_report_"]),
        "logs": tail_logs(),
        "alerts": alerts,
        "warnings": warnings,
        "project_version": config["version"],
    }


def run_script(script_name, timeout=120):
    script = PROJECT_DIR / "scripts" / script_name
    if not script.is_file():
        return None, (jsonify(error=f"Script not found: {script_name}"), 404)
    try:
        result = subprocess.run(
            ["/bin/bash", str(script)],
            cwd=PROJECT_DIR,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        output = (result.stdout + result.stderr).strip()[-16000:]
        return {
            "ok": result.returncode == 0,
            "return_code": result.returncode,
            "output": output or "(The script returned no terminal output.)",
            "timestamp": utc_now(),
        }, None
    except subprocess.TimeoutExpired:
        return None, (jsonify(error=f"{script_name} timed out."), 504)
    except Exception as exc:
        return None, (jsonify(error=str(exc)), 500)


@app.get("/")
def root():
    return send_from_directory(WEB_DIR, "index.html")


@app.get("/status.json")
def public_snapshot():
    return send_from_directory(WEB_DIR, "status.json")


@app.get("/assets/<path:path>")
def assets(path):
    return send_from_directory(WEB_DIR / "assets", path)


@app.get("/api/health")
def health():
    return jsonify(
        api="SysGuard API",
        status="ok",
        authentication_configured=bool(API_TOKEN or SESSION_SECRET),
        timestamp=utc_now(),
    )


@app.get("/api/status")
@authorized
def status():
    return jsonify(collect_status())


@app.get("/api/resources")
@authorized
def resources():
    return jsonify(collect_resources())


@app.get("/api/services")
@authorized
def services():
    config = read_config()
    return jsonify(timestamp=utc_now(), services=[
        service_status(name) for name in config["services"]
    ])


@app.get("/api/backups")
@authorized
def backups():
    return jsonify(
        timestamp=utc_now(),
        retention_days=read_config()["backup_retention_days"],
        directory=str(BACKUP_DIR),
        files=list_files(BACKUP_DIR, ["sysguard_backup_"]),
    )


@app.get("/api/logs")
@authorized
def logs():
    return jsonify(timestamp=utc_now(), entries=tail_logs(250), source=str(LOG_FILE))


@app.get("/api/reports")
@authorized
def reports():
    return jsonify(timestamp=utc_now(), files=list_files(REPORT_DIR, ["health_report_"]))


@app.get("/api/reports/<path:name>")
@authorized
def report_detail(name):
    if Path(name).name != name or not name.startswith("health_report_"):
        return jsonify(error="Invalid report name"), 400
    path = REPORT_DIR / name
    if not path.is_file():
        return jsonify(error="Report not found"), 404
    return jsonify(name=name, content=path.read_text(errors="replace"))


@app.get("/api/config")
@authorized
def get_config():
    return jsonify(timestamp=utc_now(), config=read_config())


@app.post("/api/config")
@authorized
def update_config():
    payload = request.get_json(silent=True) or {}
    allowed = {
        "cpu": "CPU_THRESHOLD",
        "memory": "MEMORY_THRESHOLD",
        "disk": "DISK_THRESHOLD",
        "backup_retention_days": "BACKUP_RETENTION_DAYS",
    }
    changes = {}
    for key in allowed:
        if key not in payload:
            continue
        value = payload[key]
        if isinstance(value, bool) or not isinstance(value, int):
            return jsonify(error=f"{key} must be an integer (not a decimal or string)"), 400
        minimum, maximum = (1, 365) if key == "backup_retention_days" else (10, 100)
        if not minimum <= value <= maximum:
            return jsonify(error=f"{key} must be between {minimum} and {maximum}"), 400
        changes[key] = value

    if not changes:
        return jsonify(error="No valid configuration changes supplied"), 400
    if not CONFIG.is_file():
        return jsonify(error="Configuration file not found"), 404

    raw = CONFIG.read_text()
    for key, value in changes.items():
        source_key = allowed[key]
        pattern = rf"(?m)^(\s*{source_key}\s*=\s*)['\"]?\d+['\"]?\s*$"
        raw, count = re.subn(pattern, rf"\g<1>{value}", raw, count=1)
        if count != 1:
            return jsonify(error=f"Could not safely update {source_key}"), 500

    fd, temporary_name = tempfile.mkstemp(prefix=".sysguard-config-", dir=CONFIG.parent)
    temporary = Path(temporary_name)
    try:
        os.fchmod(fd, CONFIG.stat().st_mode & 0o777)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, CONFIG)
    finally:
        if temporary.exists():
            temporary.unlink()

    return jsonify(ok=True, updated=changes, config=read_config(), timestamp=utc_now())


@app.post("/api/actions/health-check")
@authorized
def run_health_check():
    result, error = run_script("sysguard.sh", 120)
    if error:
        return error
    return jsonify(result), (200 if result["ok"] else 500)


@app.post("/api/actions/backup")
@authorized
def run_backup():
    result, error = run_script("backup.sh", 240)
    if error:
        return error
    result["files"] = list_files(BACKUP_DIR, ["sysguard_backup_"])
    return jsonify(result), (200 if result["ok"] else 500)


@app.post("/api/actions/report")
@authorized
def generate_report():
    result, error = run_script("health-report.sh", 120)
    if error:
        return error
    files = list_files(REPORT_DIR, ["health_report_"])
    content = ""
    if files:
        content = (REPORT_DIR / files[0]["name"]).read_text(errors="replace")
    result["reports"] = files
    result["report"] = content
    return jsonify(result), (200 if result["ok"] else 500)


@app.post("/api/actions/restart-service")
@authorized
def restart_service():
    if not DASHBOARD_RESTART_ENABLED:
        return jsonify(error="Dashboard service restart is disabled by default. Use the Linux CLI or systemctl on the host."), 403
    payload = request.get_json(silent=True) or {}
    name = payload.get("service", "")
    if name not in read_config()["services"]:
        return jsonify(error="Service is not in the configured allowlist"), 400
    if not re.fullmatch(r"[A-Za-z0-9_.@-]{1,80}", name):
        return jsonify(error="Invalid service name"), 400
    try:
        result = subprocess.run(
            ["sudo", "-n", "systemctl", "restart", name],
            capture_output=True, text=True, timeout=25,
        )
        current = service_status(name)
        ok = result.returncode == 0 and current["state"] == "active"
        return jsonify(
            ok=ok,
            service=current,
            output=(result.stdout + result.stderr).strip(),
            timestamp=utc_now(),
        ), (200 if ok else 500)
    except subprocess.TimeoutExpired:
        return jsonify(error="Service restart timed out"), 504


if __name__ == "__main__":
    app.run(
        host=os.environ.get("SYSGUARD_BIND_HOST", "127.0.0.1"),
        port=int(os.environ.get("SYSGUARD_PORT", "8765")),
        debug=False,
    )
