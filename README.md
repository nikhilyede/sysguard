# SysGuard — Linux Monitoring, Recovery & Automation

![Linux](https://img.shields.io/badge/OS-Linux-orange?logo=linux)
![Bash](https://img.shields.io/badge/Automation-Bash-green?logo=gnubash)
![Python](https://img.shields.io/badge/Agent-Python%20%2F%20Flask-blue?logo=python)
![CI](https://github.com/nikhilyede/sysguard/actions/workflows/ci.yml/badge.svg)
![Version](https://img.shields.io/badge/version-2.0.0-informational)

**SysGuard** is a Linux-first monitoring and operations project. It combines Bash automation with an optional locally hosted Flask dashboard to inspect system health, monitor critical services, recover allowlisted services, create project backups, and generate health reports.

> Monitor. Detect. Recover. Automate.

**[📸 View dashboard screenshots](#dashboard-screenshots)**

**Brand:** DEVOPS · LINUX · BASH AUTOMATION
**Release:** 2.0.0
**Primary platform:** Ubuntu / Debian Linux (including WSL2 with systemd enabled)

## What it does

- Measures CPU, memory, and filesystem utilization.
- Checks configured systemd services and attempts recovery when they are inactive.
- Creates timestamped compressed backups of the SysGuard project.
- Applies configurable backup retention.
- Generates timestamped Linux health reports.
- Supports cron scheduling and logrotate-based log management.
- Provides an optional local browser dashboard backed by an authenticated Flask agent.
- Supports one-time, expiring browser pairing and authenticated dashboard sessions.
- Provides authenticated local monitoring, backup, report, and configuration actions. Dashboard-triggered service restarts are disabled by default.
- Validates source changes automatically with GitHub Actions CI.

## Architecture: local-first

The operational dashboard runs on the Linux machine where SysGuard is installed. The default address is `http://127.0.0.1:8765` and the agent binds to loopback. GitHub hosts the source, documentation, and CI results. GitHub Pages also publishes a **static, read-only demonstration** of the dashboard using a sanitized public status snapshot. It does not host the live Linux agent or provide access to a user's private system metrics or operations.

```mermaid
flowchart TD
    A[Linux Host] --> B[SysGuard CLI]
    B --> C[Bash Monitoring]
    B --> D[Backup and Reports]
    B --> E[Local Flask Agent]
    C --> F[CPU / RAM / Disk]
    C --> G[systemd Services]
    G --> H[Allowlisted Recovery]
    D --> I[Tar / Gzip Archives]
    J[Cron] --> D
    E --> K[Authenticated Local API]
    K --> L[Browser Dashboard]
    M[GitHub Push / Pull Request] --> N[GitHub Actions CI]
    N --> O[Bash / Python / JS / Regression Checks]
    M --> P[GitHub Pages Deployment]
    P --> Q[Sanitized Static Demo]
```

## Project scope

SysGuard is intentionally focused on Linux host monitoring and routine operations: CPU, memory and disk visibility, configured systemd service checks/recovery through the CLI, project backups, health reports, and a locally authenticated dashboard. It is not intended to become an all-purpose infrastructure platform. The dashboard provides a clear configuration and usage area, side-by-side monitoring action/output, storage usage details, and local API diagnostics.

## Public dashboard demonstration

**[Open the SysGuard public demo](https://nikhilyede.github.io/sysguard/)**

The public website demonstrates the dashboard interface with sanitized sample status data. It is not connected to your Linux machine and cannot run monitoring, restart services, create backups, or access private reports.

For live monitoring and authenticated operations, install SysGuard and pair a browser with your own local Linux agent.

## Quick installation

```bash
git clone https://github.com/nikhilyede/sysguard.git
cd sysguard
chmod +x install.sh
./install.sh

sysguard agent setup
sysguard agent pair
sysguard dashboard open
```

Open `http://127.0.0.1:8765` in the same Linux/WSL environment's browser. The one-time pairing code is printed in the terminal and expires after five minutes.

See the complete [installation guide](docs/installation.md) before enabling the dashboard service.

## CLI reference

| Command | Purpose |
|---|---|
| `sysguard help` | Show available commands |
| `sysguard version` | Show installed version |
| `sysguard monitor` | Run resource and service monitoring/recovery |
| `sysguard backup` | Create a compressed project backup |
| `sysguard report` | Generate a health report |
| `sysguard agent setup` | Install the local Python agent and systemd unit |
| `sysguard agent status` | Inspect agent service status |
| `sysguard agent start\|stop\|restart` | Manage the local agent |
| `sysguard agent pair` | Generate a one-time browser pairing code |
| `sysguard dashboard open` | Open the local dashboard |
| `sysguard dashboard url` | Print the local dashboard URL |

## Configuration

Edit `config/sysguard.conf`:

```bash
VERSION="2.0.0"
CPU_THRESHOLD=80
MEMORY_THRESHOLD=80
DISK_THRESHOLD=80
BACKUP_RETENTION_DAYS=7
SERVICES=("ssh" "nginx")
```

Thresholds are percentages. `SERVICES` contains systemd unit names that SysGuard checks and may attempt to recover.

### Local alert management

The authenticated local dashboard displays active alerts and recent alert history.
The existing Health Check evaluates CPU, memory, and root-disk usage against the
configured thresholds and monitors the services listed in `SERVICES`.

SysGuard records an event when a condition first becomes unhealthy and records
a recovery event when it returns to a healthy state. Repeated checks do not
create duplicate events while the same condition remains active.

Alert history is stored locally in `logs/alerts.jsonl`. The agent retains up
to three rotated archives, each created when the active log reaches 1 MiB.
Alert state and log files use restrictive permissions. No email, messaging,
or external notification service is used.

The GitHub Pages demonstration deliberately publishes empty alert data. Private
active alerts, alert history, and Linux host details remain on the local machine.


## Backup scope

The current backup operation archives the **SysGuard project directory**. It excludes Git metadata, backup archives, logs, generated reports, caches, virtual environments, environment files, key/PEM files, and pairing credentials. It does not back up `/var/log`, `/var/www/html`, databases, or other host-wide application data. This is deliberate: host-wide backup policy needs explicit scope, permissions, storage, and restore planning.

## GitHub Actions CI and GitHub Pages

The workflow at `.github/workflows/ci.yml` runs on pushes, pull requests, and manual dispatch. It checks:

- Bash syntax for the CLI, installer, and operational scripts.
- Python syntax for the agent and tests.
- JavaScript syntax for the dashboard.
- Automated regression tests for configuration parsing, public snapshot sanitization, and API authentication behavior.
- Presence of core installation, documentation, and application files.

A green CI run means these automated checks passed; it is not a substitute for testing installation and service behavior on a real Linux host.

The separate `.github/workflows/deploy-pages.yml` workflow runs after successful CI on pushes to main and publishes only the allowlisted public demo files to GitHub Pages. This publishes the sanitized, static, read-only public demonstration; it does not connect to the local Linux agent.

## Technology stack

| Technology | Role |
|---|---|
| Ubuntu / Debian | Linux operating environment |
| Bash | Monitoring, backup, reporting and CLI automation |
| Python / Flask | Local monitoring API |
| Gunicorn | Production WSGI server for the local agent |
| systemd | Agent service management |
| Cron | Scheduled backups |
| Logrotate | Log rotation |
| Tar / Gzip | Backup archive creation |
| HTML / CSS / JavaScript | Local dashboard |
| Git / GitHub Actions | Version control, CI validation, and GitHub Pages deployment |

## Dashboard screenshots

The screenshots below show the SysGuard dashboard, monitoring workflow, backup management, health reporting, and API diagnostics.

<table>
  <tr>
    <td width="50%">
      <img src="SysGuard-Screenshots/01-sysguard-dashboard-home.png" alt="SysGuard dashboard home" width="100%">
      <p align="center"><strong>1. Dashboard overview</strong></p>
    </td>
    <td width="50%">
      <img src="SysGuard-Screenshots/02-system-overview-metrics.png" alt="System overview metrics" width="100%">
      <p align="center"><strong>2. System metrics</strong></p>
    </td>
  </tr>
  <tr>
    <td width="50%">
      <img src="SysGuard-Screenshots/03-configuration-and-usage.png" alt="Configuration and usage" width="100%">
      <p align="center"><strong>3. Configuration and usage</strong></p>
    </td>
    <td width="50%">
      <img src="SysGuard-Screenshots/04-live-resources-and-services.png" alt="Live resources and services" width="100%">
      <p align="center"><strong>4. Live resources and services</strong></p>
    </td>
  </tr>
  <tr>
    <td width="50%">
      <img src="SysGuard-Screenshots/05-monitoring-script-execution.png" alt="Monitoring script execution" width="100%">
      <p align="center"><strong>5. Monitoring script execution</strong></p>
    </td>
    <td width="50%">
      <img src="SysGuard-Screenshots/06-backup-management-and-archives.png" alt="Backup management and archives" width="100%">
      <p align="center"><strong>6. Backup management</strong></p>
    </td>
  </tr>
  <tr>
    <td width="50%">
      <img src="SysGuard-Screenshots/07-linux-health-report.png" alt="Linux health report" width="100%">
      <p align="center"><strong>7. Linux health report</strong></p>
    </td>
    <td width="50%">
      <img src="SysGuard-Screenshots/08-dashboard-api-diagnostics.png" alt="Dashboard API diagnostics" width="100%">
      <p align="center"><strong>8. API diagnostics</strong></p>
    </td>
  </tr>
  <tr>
    <td colspan="2">
      <img src="SysGuard-Screenshots/09-alert-management.png" alt="SysGuard local alert management and recovery history" width="100%">
      <p align="center"><strong>9. Local alert management and recovery history</strong></p>
    </td>
  </tr>
</table>

## Repository layout

```text
sysguard/
├── .github/workflows/
│   ├── ci.yml
│   └── deploy-pages.yml
├── config/sysguard.conf
├── dashboard/
│   ├── agent/
│   ├── deploy/
│   └── web/
├── docs/
│   ├── architecture.md
│   └── installation.md
├── scripts/
│   ├── agent-pair
│   ├── backup.sh
│   ├── health-report.sh
│   └── sysguard.sh
├── tests/test_sysguard.py
├── CHANGELOG.md
├── LICENSE
├── sysguard
├── install.sh
└── README.md
```

## Platform notes

SysGuard is developed for Linux. Under WSL2, enable systemd and keep the distribution running for systemd services and cron jobs to operate. The dashboard is local to the Linux host; do not expose port `8765` directly to the public internet.

## Documentation

- [Installation and onboarding](docs/installation.md)
- [Architecture and security model](docs/architecture.md)
- [Dashboard and API details](dashboard/README.md)

## License

SysGuard is distributed under the [MIT License](LICENSE).

## Author

**Nikhil Yede** — Aspiring AWS and DevOps Engineer
GitHub: [nikhilyede](https://github.com/nikhilyede)
Portfolio: [nikhilyede.github.io](https://nikhilyede.github.io/)
