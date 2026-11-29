"""Focused regression tests for the SysGuard dashboard agent."""
import unittest
from unittest.mock import patch

import app as agent
from publish_snapshot import sanitize_public_snapshot


class ConfigTests(unittest.TestCase):
    def test_reads_release_version_and_thresholds(self):
        with patch.object(agent, "CONFIG") as config_path:
            config_path.is_file.return_value = True
            config_path.read_text.return_value = '''\
VERSION="2.0.0"
CPU_THRESHOLD=75
MEMORY_THRESHOLD=82
DISK_THRESHOLD=90
BACKUP_RETENTION_DAYS=14
SERVICES=("ssh" "nginx" "cron")
'''
            result = agent.read_config()
        self.assertEqual(result["version"], "2.0.0")
        self.assertEqual(result["cpu"], 75)
        self.assertEqual(result["memory"], 82)
        self.assertEqual(result["disk"], 90)
        self.assertEqual(result["backup_retention_days"], 14)
        self.assertEqual(result["services"], ["ssh", "nginx", "cron"])

    def test_uses_safe_defaults_when_config_is_missing(self):
        with patch.object(agent, "CONFIG") as config_path:
            config_path.is_file.return_value = False
            result = agent.read_config()
        self.assertEqual(result["version"], "2.0.0")
        self.assertEqual(result["services"], ["ssh", "nginx"])


class PublicSnapshotTests(unittest.TestCase):
    def test_snapshot_removes_host_identifiers_and_sensitive_details(self):
        source = {
            "hostname": "private-host-123",
            "metrics": {
                "disk": {"mount": "/", "used_percent": 42.5, "free_bytes": 123456},
                "filesystems": [
                    {"mount": "/", "used_percent": 42.5, "filesystem": "/dev/mapper/private"},
                    {"mount": "/home/user", "used_percent": 90, "filesystem": "/dev/sda2"},
                ],
            },
            "logs": [{"text": "private log line"}],
            "services": [{"name": "private-service"}],
            "backups": [{"name": "private-backup.tar.gz", "path": "/secret"}],
            "reports": [{"name": "private-report.txt"}],
            "warnings": ["secret warning"],
            "thresholds": {"token": "SECRET_TOKEN"},
            "operating_system": "Private distro version",
        }
        result = sanitize_public_snapshot(source)
        self.assertEqual(result["hostname"], "SysGuard demo host")
        self.assertEqual(result["metrics"]["disk"], {"mount": "root filesystem", "used_percent": 42.5})
        self.assertEqual(result["metrics"]["filesystems"], [])
        self.assertEqual(result["services"], [])
        self.assertEqual(result["backups"], [])
        self.assertEqual(result["reports"], [])
        self.assertEqual(result["logs"], [])
        self.assertEqual(result["warnings"], [])
        self.assertTrue(result["public_snapshot"])
        for secret in ["private-host-123", "private log line", "private-service", "private-backup", "/secret", "SECRET_TOKEN", "secret warning", "Private distro"]:
            self.assertNotIn(secret, str(result))


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.client = agent.app.test_client()

    def test_health_endpoint_is_available_without_authentication(self):
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["status"], "ok")

    def test_status_endpoint_rejects_unpaired_clients(self):
        with patch.object(agent, "API_TOKEN", ""), patch.object(agent, "SESSION_SECRET", ""):
            response = self.client.get("/api/status")
        self.assertEqual(response.status_code, 503)
        self.assertIn("Authentication is not configured", response.get_json()["error"])

    def test_health_reports_session_authentication_as_configured(self):
        with patch.object(agent, "API_TOKEN", ""), patch.object(agent, "SESSION_SECRET", "session-secret"):
            response = self.client.get("/api/health")
        self.assertTrue(response.get_json()["authentication_configured"])

    def test_dashboard_restart_is_disabled_even_for_allowlisted_service(self):
        with patch.object(agent, "API_TOKEN", "token"), patch.object(agent, "DASHBOARD_RESTART_ENABLED", False):
            response = self.client.post("/api/actions/restart-service", json={"service": "ssh"}, headers={"X-SysGuard-Token": "token"})
        self.assertEqual(response.status_code, 403)
        self.assertIn("disabled by default", response.get_json()["error"])

    def test_config_rejects_boolean_float_and_string_values(self):
        with patch.object(agent, "API_TOKEN", "token"):
            for invalid in (True, 75.5, "75"):
                response = self.client.post("/api/config", json={"cpu": invalid}, headers={"X-SysGuard-Token": "token"})
                self.assertEqual(response.status_code, 400)

    def test_pairing_code_is_consumed_once(self):
        import json, tempfile, time
        from pathlib import Path
        with tempfile.TemporaryDirectory() as directory:
            pairing_file = Path(directory) / "pair.json"
            pairing_file.write_text(json.dumps({"code": "one-time-code", "expires_at": time.time() + 60}))
            headers = {"Origin": "http://127.0.0.1:8765"}
            with patch.object(agent, "SESSION_SECRET", "session-secret"), patch.dict(agent.app.config, {"SECRET_KEY": "session-secret"}), patch.object(agent, "PAIRING_FILE", pairing_file):
                first = self.client.post("/api/session/pair", json={"code": "one-time-code"}, headers=headers, base_url="http://127.0.0.1:8765")
                second = self.client.post("/api/session/pair", json={"code": "one-time-code"}, headers=headers, base_url="http://127.0.0.1:8765")
            self.assertEqual(first.status_code, 200)
            self.assertEqual(second.status_code, 401)


if __name__ == "__main__":
    unittest.main()
