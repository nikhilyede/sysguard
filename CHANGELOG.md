# Changelog

## 2.0.0 — Published 2026-11-29

### Dashboard usability update

- Moved Configuration & Usage next to Overview in the primary navigation.
- Placed monitoring actions and live command output side by side on wider screens.
- Renamed Filesystem Inventory to Disk Usage & Storage.
- Expanded storage columns to show used percentage, available capacity, and total capacity.
- Removed the project roadmap and retained local API checks under Dashboard Diagnostics.
- Improved responsive dashboard navigation and layout.

### Linux monitoring and security

- Clarified the local-first architecture: the live dashboard runs on the user's Linux host.
- Added GitHub Actions CI validation and gated public demo deployment on successful CI.
- Added automated regression tests for configuration parsing, authentication, and snapshot privacy.
- Standardized the release version at 2.0.0.
- Removed unused host-wide backup source settings.
- Rebuilt public snapshot publication around a strict allowlist.
- Made pairing-code consumption atomic and added a five-attempt rolling throttle.
- Enforced strict integer-only configuration updates and atomic config replacement.
- Disabled dashboard-triggered privileged service restarts by default.
- Fixed configured service lists and absolute/relative path handling.
- Made backup archives temporary-first, verified, and atomic, with sensitive runtime data excluded.
- Made the installer refuse to overwrite an unrelated existing sysguard command.
- Updated installation, security, architecture, and troubleshooting documentation.
- Improved systemd deployment guidance and removed developer-specific paths.

### Public demonstration and CI

- Added a sanitized, static, read-only GitHub Pages dashboard demonstration.
- Kept live monitoring and authenticated operations on the user's Linux host.
- Added automated checks for Bash, Python, JavaScript, and regression tests.

### Release verification

The automated regression suite passed, including tests for snapshot privacy, one-time pairing, authentication, restart policy, and strict configuration input. Additional local functional checks passed. A fresh end-to-end installation and systemd deployment on another Linux host have not been independently verified.
