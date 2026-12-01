# SysGuard 2.0.0 — Installation and Onboarding

This guide installs SysGuard on a Linux machine and runs its operational dashboard locally. GitHub hosts the source and CI results, while GitHub Pages publishes a separate static, read-only dashboard demonstration using sanitized sample status data. The public website is not connected to your Linux agent.

## Requirements

- Ubuntu or Debian-based Linux (primary target)
- Bash 4+
- Python 3.10+ and `python3-venv`
- `pip` (installed through the Python virtual environment)
- `systemd` for dashboard service management
- `sudo` access for CLI installation and systemd setup
- `git`, `curl`, and a modern browser

On Ubuntu, install missing prerequisites:

```bash
sudo apt update
sudo apt install -y git bash python3 python3-venv python3-pip curl
```

## 1. Clone and install the CLI

```bash
git clone https://github.com/nikhilyede/sysguard.git
cd sysguard
chmod +x install.sh
./install.sh
```

The installer creates `/usr/local/bin/sysguard` as a symbolic link to the project CLI. Keep the project directory in a stable location because the link and systemd service refer to it.

## 2. Configure the local dashboard agent

```bash
sysguard agent setup
```

Setup creates a Python virtual environment at `~/.venvs/sysguard-dashboard`, installs the dashboard requirements, generates local API/session secrets, and installs the `sysguard-dashboard` systemd service. The environment file is stored under `~/.config/sysguard-dashboard/` with restrictive permissions.

The service binds to `127.0.0.1:8765`. Do not change this to a public interface unless you have designed and implemented a separate secure remote-access architecture.

## 3. Pair your browser

```bash
sysguard agent pair
```

Open `http://127.0.0.1:8765` and enter the one-time code printed in the terminal. The code expires after five minutes and is removed after successful use. Never share it.

## 4. Open and manage the dashboard

The dashboard navigation keeps **Configuration & Usage** near the Overview so first-time users can find pairing, thresholds, and common Linux commands quickly. **Monitor & Run Scripts** places the monitoring action beside its command output on desktop screens and stacks the two panels on narrow screens. The Overview storage table is named **Disk Usage & Storage**: mount points identify where filesystems are attached (for example, `/` is the Linux root filesystem and `/mnt/c` commonly represents the Windows C: drive in WSL). Capacity columns are shown when the local agent can collect them.


```bash
sysguard dashboard open
sysguard dashboard url
sysguard agent status
```

Service management:

```bash
sudo systemctl status sysguard-dashboard
sudo systemctl restart sysguard-dashboard
sudo journalctl -u sysguard-dashboard -f
```

## 5. Use the CLI

```bash
sysguard monitor
sysguard backup
sysguard report
```

The monitoring script checks CPU, memory, disk filesystems, and the configured systemd services. When a configured service is inactive, it attempts recovery through `sudo systemctl restart`. The script may therefore request administrator authentication.

## 6. Configure monitoring

Edit `config/sysguard.conf` and adjust the percentage thresholds, backup retention, and service allowlist. Example:

```bash
CPU_THRESHOLD=80
MEMORY_THRESHOLD=80
DISK_THRESHOLD=80
BACKUP_RETENTION_DAYS=7
SERVICES=("ssh" "nginx")
```

Only add service names that exist on the target Linux system and that you intend SysGuard to monitor.

## Local alert management

The dashboard's Overview includes an Alert Management panel. It displays
currently active threshold violations and monitored service failures, along
with recent alert and recovery events.

CPU, memory, and disk alerts use the thresholds configured in
`config/sysguard.conf`. Changing a threshold through the dashboard configuration
updates subsequent health checks. Services are evaluated using the configured
`SERVICES` list.

SysGuard records state transitions rather than writing a new event on every
health check. When a condition clears, a `RECOVERED` event is recorded. If a
service is removed from the monitoring configuration, its previous alert is
closed with a `MONITORING_REMOVED` event.

Local alert history is stored in `logs/alerts.jsonl`. When the active file
reaches 1 MiB, it is rotated. Three archived log files are retained. The
agent also maintains a private state file so active alerts survive agent
restarts. Alert files use restrictive permissions.

Alerts are local to the Linux host. SysGuard does not send email, messaging,
or other external notifications. The GitHub Pages dashboard is a sanitized
static demonstration and never receives local alert history or active alerts.

## 7. Schedule backups with cron

Create or edit the user's crontab:

```bash
crontab -e
```

Example daily 02:00 backup job (replace the project path if needed):

```cron
0 2 * * * /bin/bash /home/USER/sysguard/scripts/backup.sh >> /home/USER/sysguard/logs/cron-backup.log 2>&1
```

Check the job and log:

```bash
crontab -l
tail -n 50 ~/sysguard/logs/cron-backup.log
```

Cron runs only while the Linux environment is running. In WSL, the distribution must be started and systemd/cron must be active.

## 8. Backup scope and restore caution

`sysguard backup` archives source, configuration, documentation, and tests. It excludes Git metadata, backup archives, logs, generated reports, caches, virtual environments, environment files, key files, and pairing credentials. It does not back up `/var/log`, `/var/www/html`, databases, or other host-wide data. Copy important archives to separate storage; an archive stored only on the same disk is not disaster recovery.

To inspect an archive:

```bash
tar -tzf backups/sysguard_backup_YYYY-MM-DD_HH-MM-SS.tar.gz | less
```

Restore into a separate temporary directory first and inspect the contents before replacing a live project:

```bash
mkdir -p /tmp/sysguard-restore-review
tar -xzf backups/sysguard_backup_YYYY-MM-DD_HH-MM-SS.tar.gz -C /tmp/sysguard-restore-review
```

## 9. GitHub Actions and GitHub Pages

The repository includes two workflows:

- **CI** (`.github/workflows/ci.yml`) validates Bash, Python, and JavaScript syntax, runs automated regression tests, and checks required project files.
- **Pages deployment** (`.github/workflows/deploy-pages.yml`) publishes only the allowlisted public demo files from `dashboard/web` to GitHub Pages after successful CI.

The public website is a read-only demonstration backed by a sanitized status snapshot. It does not connect to your Linux machine or expose private metrics, logs, or operational controls. For live monitoring and authenticated operations, use your own locally installed agent.

## 10. Security checklist

- Keep the API bound to loopback (`127.0.0.1`).
- Do not commit `.env` files, API tokens, session secrets, pairing codes, or private logs.
- Keep the local environment file private (mode `600`).
- Do not grant unrestricted sudo to the dashboard process.
- Dashboard-triggered service restarts are disabled by default. Do not grant the dashboard service sudo privileges; restart services through the Linux CLI or an administrator-controlled systemd session.
- Do not expose the Flask/Gunicorn agent directly to the public internet.
- Keep backups outside the host as well if they are important.

## WSL notes

WSL2 must have systemd enabled. The distribution must be running for the agent and cron jobs to run. Closing the terminal does not necessarily stop WSL, but shutting down the distribution or Windows host does stop its Linux services.

## Troubleshooting

**Agent is inactive:**

```bash
sudo systemctl status sysguard-dashboard --no-pager
sudo journalctl -u sysguard-dashboard -n 100 --no-pager
```

**Port is already in use:**

```bash
sudo ss -ltnp | grep ':8765'
```

**Pairing fails:** Generate a fresh code with `sysguard agent pair`, confirm the browser is using `http://127.0.0.1:8765`, and check the agent logs.

**systemd is unavailable:** Verify `systemctl is-system-running` and enable systemd in the Linux distribution before running agent setup.
