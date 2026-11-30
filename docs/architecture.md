# SysGuard 2.0.0 — Architecture

## Design goals

SysGuard is a Linux-first operations project. Its monitoring and automation execute on the Linux host where it is installed. The optional dashboard is a local user interface to that host; it is not a remote public control plane.

## Product scope

SysGuard deliberately concentrates on Linux system health monitoring and a small set of host operations: resource visibility, systemd service inspection, CLI-side recovery, project backups, and text health reports. The dashboard is a local interface for these capabilities, not a general-purpose infrastructure control plane.

## Component architecture

```mermaid
flowchart TD
    A[Linux Host] --> B[SysGuard CLI]
    B --> C[Monitoring Script]
    B --> D[Backup Script]
    B --> E[Health Report Script]
    B --> F[Dashboard Agent Setup]
    C --> G[CPU / RAM / Filesystems]
    C --> H[systemd Service Checks]
    H --> I[Allowlisted Service Recovery]
    D --> J[Project Archive]
    K[Cron] --> D
    F --> L[systemd Unit]
    L --> M[Gunicorn + Flask]
    M --> N[Loopback API]
    N --> O[Browser Dashboard]
    P[GitHub] --> Q[GitHub Actions CI]
    Q --> R[Syntax + Regression Validation]
```

## Components

| Component | Responsibility |
|---|---|
| `sysguard` | User-facing CLI and agent/dashboard commands |
| `install.sh` | Installs the CLI link |
| `scripts/sysguard.sh` | CPU, memory, filesystem, and service monitoring/recovery |
| `scripts/backup.sh` | Timestamped compressed project backup and retention cleanup |
| `scripts/health-report.sh` | Text health report generation |
| `scripts/agent-pair` | Creates a one-time browser pairing code |
| `config/sysguard.conf` | Release version, thresholds, retention, service allowlist |
| `dashboard/agent/app.py` | Flask API, data collection, authentication, approved operations |
| `dashboard/web/` | Browser-based local operations UI with configuration, usage guidance, monitoring output, storage visibility, and API diagnostics |
| `systemd` | Keeps the local dashboard agent running |
| `cron` | Schedules backups |
| `logrotate` | Rotates operational logs when configured on the host |
| GitHub Actions | Validates source changes in CI |

## Data flow

1. The CLI invokes Bash scripts directly for monitoring, backup, and reporting.
2. The dashboard agent reads Linux metrics and the SysGuard configuration.
3. The browser pairs locally using a single-use code with a five-minute expiry.
4. The Flask API issues a session cookie and requires authentication for operational endpoints.
5. Mutating browser requests are checked against the local host and same-origin request context for paired sessions.
6. Dashboard-triggered service restarts are disabled by default; the agent receives no sudo privileges. Host-side CLI recovery remains separate.

## Network boundary

The systemd unit binds Gunicorn to `127.0.0.1:8765`. The agent is intended for local access only. Do not expose it to the internet or use a public static host as an operator console. For remote administration, use a separately designed access layer such as a VPN and a hardened reverse proxy, with appropriate authentication, TLS, firewall rules, and threat review.

## Backup scope

The backup script archives the SysGuard project directory and excludes `backups/` and `.git/`. This avoids recursive backups and unnecessary repository history. It does not include the configured host-wide paths such as `/var/log` or `/var/www/html`; those paths are intentionally not part of the current backup scope.

## CI workflow

`.github/workflows/ci.yml` runs on pushes, pull requests, and manual dispatch. It validates shell syntax, Python syntax, dashboard JavaScript syntax, selected regression tests, and required files. CI is source validation; it does not install SysGuard on a production host or prove every systemd/cron integration works on every distribution.

## WSL2 operating notes

The primary development environment is Ubuntu under WSL2. systemd and cron require the distribution to be running. Windows shutdown or `wsl --shutdown` stops Linux processes and scheduled tasks until the distribution starts again.
