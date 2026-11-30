# Changelog

## 2.0.0 — Linux-first release candidate

### Dashboard usability update

- Moved Configuration & Usage next to Overview in the primary navigation.
- Placed the monitoring action and its live command output side by side on wider screens, stacking them on smaller screens.
- Renamed Filesystem Inventory to Disk Usage & Storage and clarified mount-point examples, including WSL drive mounts.
- Expanded storage columns to show used percentage, available capacity, and total capacity when the agent provides those values.
- Removed the project roadmap from the dashboard and retained local API checks under Dashboard Diagnostics.
- Updated project, dashboard, and architecture documentation to describe the focused Linux operations scope.

- Clarified the local-first architecture: the live dashboard runs on the user's Linux host.
- Added GitHub Actions CI validation and gated the sanitized GitHub Pages demo deployment on successful CI.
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

This remains a release candidate until the full Flask API test suite and install/pair/dashboard end-to-end checks pass on the target WSL/Linux environment.
