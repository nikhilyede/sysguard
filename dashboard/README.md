# SysGuard Local Operations Dashboard

The operational dashboard is an optional local interface for the SysGuard Linux host. It is served by the Flask/Gunicorn agent on `127.0.0.1:8765`. A separate [public GitHub Pages demonstration](https://nikhilyede.github.io/sysguard/) shows the dashboard interface with sanitized sample status data; it is not connected to a live Linux agent or a public control panel.

## Start here

From the repository root:

```bash
./install.sh
sysguard agent setup
sysguard agent pair
sysguard dashboard open
```

The setup command creates a private Python virtual environment and secret environment file, installs a systemd unit, and binds the agent to loopback. Pair the browser using the one-time code printed by the CLI.

## Dashboard features

- Overview of CPU, memory, disk, host and service health, including a plain-language Disk Usage & Storage table.
- Resource monitoring and a Disk Usage & Storage view that explains mount points and shows used, available, and total capacity where supplied by the host.
- Configured systemd service status. Dashboard-triggered service restarts are disabled by default.
- Backup and health-report inventories.
- Operational log inspection.
- Prominent configuration and usage guidance, with supported threshold/retention updates.
- Authenticated health-check, backup and report actions, with command output shown beside the operation controls.

The dashboard also includes local API diagnostics. A project roadmap is intentionally not shown: SysGuard is a focused Linux monitoring and operations tool rather than an all-purpose platform.

## API security model

- `/api/health` is a non-sensitive liveness endpoint.
- Operational API endpoints require a configured API token or a paired browser session.
- Browser pairing codes are one-time and expire after five minutes.
- Paired-session state is held in an HTTP-only, SameSite=Strict session cookie.
- Pairing and paired-session mutation requests validate the local host and same-origin request context.
- Dashboard-triggered service restarts are disabled by default; the API returns HTTP 403 for restart requests.
- The service binds to `127.0.0.1`; do not expose it directly to the public internet.

The dashboard agent is not an unrestricted shell and receives no sudo privileges. Use the Linux CLI or an administrator-controlled systemd session for manual service restarts.

## Local demo snapshot

`web/status.json` contains only aggregate demo percentages and generic release metadata. It deliberately excludes service names, host identifiers, filesystem paths, backup/report inventories, logs, and uptime. Live values and operations are available only after pairing with the local agent.

## Development

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r dashboard/requirements.txt
export SYSGUARD_HOME="$PWD"
export SYSGUARD_API_TOKEN="$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')"
export SYSGUARD_SESSION_SECRET="$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')"
cd dashboard/agent
gunicorn --workers 2 --bind 127.0.0.1:8765 app:app
```

For automated checks, run from the repository root:

```bash
bash -n sysguard install.sh scripts/*.sh scripts/agent-pair
node --check dashboard/web/assets/app.js
PYTHONPATH=dashboard/agent python -m unittest discover -s tests -v
```

The GitHub Actions CI workflow runs these validations on pushes and pull requests. A separate Pages deployment workflow runs after successful CI and publishes only the allowlisted public demo files from `dashboard/web`; it does not publish or connect to the local Flask/Gunicorn agent.
