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
            "alerts": {
                "active": [{"component": "Private service", "value": "failed"}],
                "history": [{"event": "ALERT", "component": "private-host-alert"}],
                "active_count": 1,
            },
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
        self.assertEqual(
            result["alerts"],
            {"active": [], "history": [], "active_count": 0},
        )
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
        import json
        import tempfile
        import time
        from pathlib import Path

        with tempfile.TemporaryDirectory() as directory:
            pairing_file = Path(directory) / "pair.json"
            attempts_file = Path(directory) / "attempts.json"
            pairing_file.write_text(json.dumps({
                "code": "one-time-code",
                "expires_at": time.time() + 60,
            }))
            headers = {"Origin": "http://127.0.0.1:8765"}

            with (
                patch.object(agent, "SESSION_SECRET", "session-secret"),
                patch.dict(agent.app.config, {"SECRET_KEY": "session-secret"}),
                patch.object(agent, "PAIRING_FILE", pairing_file),
                patch.object(agent, "PAIRING_ATTEMPTS_FILE", attempts_file),
            ):
                first = self.client.post(
                    "/api/session/pair",
                    json={"code": "one-time-code"},
                    headers=headers,
                    base_url="http://127.0.0.1:8765",
                )
                second = self.client.post(
                    "/api/session/pair",
                    json={"code": "one-time-code"},
                    headers=headers,
                    base_url="http://127.0.0.1:8765",
                )

            self.assertEqual(first.status_code, 200)
            self.assertEqual(second.status_code, 401)
            self.assertTrue(attempts_file.is_file())
            self.assertEqual(attempts_file.stat().st_mode & 0o777, 0o600)

    def test_pairing_throttle_is_shared_between_clients(self):
        import json
        import tempfile
        import time
        from pathlib import Path

        with tempfile.TemporaryDirectory() as directory:
            pairing_file = Path(directory) / "pair.json"
            attempts_file = Path(directory) / "attempts.json"
            pairing_file.write_text(json.dumps({
                "code": "correct-code",
                "expires_at": time.time() + 300,
            }))
            headers = {"Origin": "http://127.0.0.1:8765"}
            another_client = agent.app.test_client()

            with (
                patch.object(agent, "SESSION_SECRET", "session-secret"),
                patch.dict(agent.app.config, {"SECRET_KEY": "session-secret"}),
                patch.object(agent, "PAIRING_FILE", pairing_file),
                patch.object(agent, "PAIRING_ATTEMPTS_FILE", attempts_file),
            ):
                # Distribute failed attempts across two independent Flask clients.
                for index in range(agent.PAIRING_MAX_ATTEMPTS):
                    client = self.client if index % 2 == 0 else another_client
                    response = client.post(
                        "/api/session/pair",
                        json={"code": "incorrect-code"},
                        headers=headers,
                        base_url="http://127.0.0.1:8765",
                    )
                    self.assertEqual(response.status_code, 401)

                # The shared persisted counter must reject the next attempt.
                blocked = another_client.post(
                    "/api/session/pair",
                    json={"code": "correct-code"},
                    headers=headers,
                    base_url="http://127.0.0.1:8765",
                )

            self.assertEqual(blocked.status_code, 429)
            self.assertTrue(pairing_file.is_file())
            self.assertTrue(attempts_file.is_file())
            self.assertEqual(attempts_file.stat().st_mode & 0o777, 0o600)
            stored = json.loads(attempts_file.read_text())
            self.assertEqual(len(stored["127.0.0.1"]), agent.PAIRING_MAX_ATTEMPTS)


class AlertTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path

        self.temp_dir = tempfile.TemporaryDirectory()
        root = Path(self.temp_dir.name)

        self.log_file = root / "alerts.jsonl"
        self.state_file = root / "alert-state.json"
        self.lock_file = root / "alert.lock"

        self.patches = [
            patch.object(agent, "ALERT_LOG_FILE", self.log_file),
            patch.object(agent, "ALERT_STATE_FILE", self.state_file),
            patch.object(agent, "ALERT_LOCK_FILE", self.lock_file),
        ]
        for item in self.patches:
            item.start()

    def tearDown(self):
        for item in reversed(self.patches):
            item.stop()
        self.temp_dir.cleanup()

    @staticmethod
    def resources(cpu=40, memory=40, disk=40):
        return {
            "cpu": cpu,
            "memory": memory,
            "disk": {"used_percent": disk},
        }

    @staticmethod
    def config(cpu=80, memory=80, disk=80):
        return {"cpu": cpu, "memory": memory, "disk": disk}

    def test_cpu_alert_is_logged_once_and_recovery_is_recorded(self):
        first = agent.evaluate_alerts(
            self.resources(cpu=90),
            self.config(cpu=80),
            [{"name": "nginx", "state": "active"}],
        )
        self.assertEqual(first["active_count"], 1)
        self.assertEqual(first["history"][0]["event"], "ALERT")
        self.assertEqual(first["history"][0]["component"], "CPU")

        repeated = agent.evaluate_alerts(
            self.resources(cpu=95),
            self.config(cpu=80),
            [{"name": "nginx", "state": "active"}],
        )
        self.assertEqual(repeated["active_count"], 1)
        self.assertEqual(len(repeated["history"]), 1)

        recovered = agent.evaluate_alerts(
            self.resources(cpu=30),
            self.config(cpu=80),
            [{"name": "nginx", "state": "active"}],
        )
        self.assertEqual(recovered["active_count"], 0)
        self.assertEqual(
            [event["event"] for event in recovered["history"]],
            ["RECOVERED", "ALERT"],
        )

    def test_threshold_changes_are_applied_on_next_check(self):
        below_old_threshold = agent.evaluate_alerts(
            self.resources(cpu=85),
            self.config(cpu=90),
            [{"name": "nginx", "state": "active"}],
        )
        self.assertEqual(below_old_threshold["active_count"], 0)

        changed_threshold = agent.evaluate_alerts(
            self.resources(cpu=85),
            self.config(cpu=80),
            [{"name": "nginx", "state": "active"}],
        )
        self.assertEqual(changed_threshold["active_count"], 1)
        self.assertEqual(changed_threshold["active"][0]["threshold"], 80)

    def test_disk_and_memory_use_configured_thresholds(self):
        result = agent.evaluate_alerts(
            self.resources(memory=90, disk=95),
            self.config(memory=85, disk=90),
            [{"name": "nginx", "state": "active"}],
        )
        self.assertEqual(
            {item["key"] for item in result["active"]},
            {"memory", "disk"},
        )

    def test_service_failure_and_recovery_are_recorded(self):
        failed = agent.evaluate_alerts(
            self.resources(),
            self.config(),
            [{"name": "nginx", "state": "failed"}],
        )
        self.assertEqual(failed["active_count"], 1)
        self.assertEqual(failed["history"][0]["event"], "ALERT")
        self.assertEqual(failed["history"][0]["component"], "Service: nginx")

        recovered = agent.evaluate_alerts(
            self.resources(),
            self.config(),
            [{"name": "nginx", "state": "active"}],
        )
        self.assertEqual(recovered["active_count"], 0)
        self.assertEqual(recovered["history"][0]["event"], "RECOVERED")

    def test_removing_failed_service_closes_its_alert(self):
        agent.evaluate_alerts(
            self.resources(),
            self.config(),
            [{"name": "nginx", "state": "failed"}],
        )

        result = agent.evaluate_alerts(
            self.resources(),
            self.config(),
            [],
        )
        self.assertEqual(result["active_count"], 0)
        self.assertEqual(
            result["history"][0]["event"],
            "MONITORING_REMOVED",
        )

    def test_alert_files_have_restrictive_permissions(self):
        agent.evaluate_alerts(
            self.resources(cpu=95),
            self.config(cpu=80),
            [],
        )
        self.assertEqual(self.log_file.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.state_file.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.lock_file.stat().st_mode & 0o777, 0o600)

    def test_rotation_keeps_exact_configured_archive_count(self):
        rotations = agent.ALERT_LOG_ROTATIONS

        self.log_file.write_text("current")
        for index in range(1, rotations + 1):
            archive = self.log_file.with_name(
                f"{self.log_file.name}.{index}"
            )
            archive.write_text(f"archive-{index}")

        with patch.object(agent, "ALERT_LOG_MAX_BYTES", 1):
            agent._rotate_alert_log()

        self.assertEqual(
            self.log_file.with_name(f"{self.log_file.name}.1").read_text(),
            "current",
        )
        self.assertEqual(
            self.log_file.with_name(f"{self.log_file.name}.2").read_text(),
            "archive-1",
        )
        self.assertEqual(
            self.log_file.with_name(f"{self.log_file.name}.3").read_text(),
            "archive-2",
        )
        self.assertFalse(
            self.log_file.with_name(
                f"{self.log_file.name}.{rotations + 1}"
            ).exists()
        )



if __name__ == "__main__":
    unittest.main()
