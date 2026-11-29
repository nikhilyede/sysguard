# Changelog

## 2.0.0 — Published 2026-11-29

### Dashboard usability update

- Moved Configuration & Usage next to Overview in the primary navigation.
- Placed the monitoring action and its live command output side by side on wider screens, stacking them on smaller screens.
- Renamed Filesystem Inventory to Disk Usage & Storage and clarified mount-point examples, including WSL drive mounts.
- Expanded storage columns to show used percentage, available capacity, and total capacity when the agent provides those values.
- Removed the project roadmap from the dashboard and retained local API checks under Dashboard Diagnostics.
- Updated project, dashboard, and architecture documentation to describe the focused Linux operations scope.

- Clarified the local-first architecture: the live dashboard runs on the user's Linux host.
- Added a dedicated GitHub Actions CI workflow while retaining a separate GitHub Pages deployment workflow for the sanitized, read-only public dashboard demonstration.
- Added automated regression tests for configuration parsing, public snapshot sanitization, and unauthenticated API behavior.
- Standardized the project release version at 2.0.0 in the configuration and dashboard status response.
- Corrected backup documentation and removed unused host-wide backup source settings that did not match actual behavior.
- Expanded installation, security, architecture, and troubleshooting documentation.
- Rebuilt public snapshot publication around a strict allowlist; the committed demo snapshot contains no host/service/path/backup/report/log inventory.
- Made pairing-code consumption atomic and added a five-attempt rolling throttle.
- Enforced strict integer-only configuration updates and atomic config replacement.
- Disabled dashboard-triggered privileged service restarts by default and removed sudo guidance for the dashboard service.
- Fixed configured service lists and absolute/relative path handling in monitoring/report/backup scripts.
- Made backup archives temporary-first, verified, atomic, and explicit about excluding runtime secrets and generated data.
- Made the installer refuse to overwrite an unrelated existing `sysguard` command.
- Removed developer-specific paths from the systemd example and corrected its home-directory sandboxing guidance.
- Added regression tests for snapshot privacy, one-time pairing, authentication status, restart policy, and strict configuration input.

Release verification: the automated regression suite passed, the local dashboard and API endpoints returned HTTP 200, and the public GitHub Pages demonstration was visually checked. These checks do not guarantee identical behavior on every Linux distribution or host configuration.
