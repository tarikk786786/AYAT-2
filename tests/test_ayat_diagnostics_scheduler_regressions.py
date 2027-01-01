"""Regression tests for System Doctor and scheduled maintenance (no devices/network)."""
import importlib.util
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import MagicMock, Mock, patch

ROOT = Path(__file__).resolve().parent.parent


def load_module(filename):
    paths = ModuleType("core.paths")
    paths.data_dir = lambda: ROOT
    security = ModuleType("core.security_hub")
    security.audit_event = Mock()
    security.is_emergency_stopped = lambda: False
    security.verify_brain_integrity = lambda: {"ok": True}
    psutil = ModuleType("psutil")
    psutil.Error = RuntimeError
    spec = importlib.util.spec_from_file_location("_test_ayat_" + filename, ROOT / "core" / (filename + ".py"))
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {"core.paths": paths, "core.security_hub": security, "psutil": psutil}):
        spec.loader.exec_module(module)
    return module


class DiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.d = load_module("system_diagnostics")

    def test_cpu_samples_are_primed(self):
        proc = Mock(pid=42)
        proc.children.return_value = []
        proc.memory_info.return_value = SimpleNamespace(rss=1024 * 1024)
        proc.cpu_percent.side_effect = [0.0, 17.5]
        self.d.psutil.Process = Mock(return_value=proc)
        self.d.psutil.virtual_memory = Mock(return_value=SimpleNamespace(percent=30, available=2**30))
        self.d.psutil.disk_usage = Mock(return_value=SimpleNamespace(free=10*2**30, percent=40))
        with patch.object(self.d.time, "sleep"):
            result = self.d.measure_process_tree()
        self.assertEqual(result["app_cpu_percent"], 17.5)
        self.assertEqual(proc.cpu_percent.call_count, 2)

    def test_missing_output_is_not_ok(self):
        sd = ModuleType("sounddevice")
        sd.query_devices = lambda: [{"name": "mic", "max_input_channels": 1, "max_output_channels": 0}]
        with patch.dict(sys.modules, {"sounddevice": sd}):
            result = self.d.audio_devices_summary()
        self.assertFalse(result["ok"])
        self.assertFalse(result["audio_flow_tested"])

    def test_doctor_reports_missing_dependencies_and_audio(self):
        self.d.full_diagnostics = lambda: {"resources": {}, "brain_integrity": {"ok": False},
                                           "audio": {"ok": False}, "dependencies": {}}
        self.d._check_sqlite_dbs = lambda: {}
        self.d._check_ports = lambda: {}
        self.d._dir_size_mb = lambda _: 0
        self.assertEqual(self.d.run_system_doctor()["status"], "WARNING")
        self.assertIn("audio_flow", self.d.run_system_doctor()["not_tested"])

    def test_backup_delete_error_is_reported(self):
        # sorted() needs comparable paths; use small path-like stubs.
        class Backup:
            def __init__(self, name, fail=False):
                self.name, self.fail = name, fail
            def __lt__(self, other):
                return self.name < other.name
            def unlink(self):
                if self.fail:
                    raise OSError("denied")
        directory = Mock()
        directory.exists.return_value = True
        directory.glob.return_value = [Backup("ayat-backup-2025.zip", True), Backup("ayat-backup-2026.zip")]
        with patch.object(self.d, "BASE_DIR", MagicMock(__truediv__=Mock(return_value=directory))), \
             patch("core.backup_manager.managed_backup_paths", return_value=sorted(directory.glob.return_value, reverse=True)):
            result = self.d.prune_storage(1)
        self.assertFalse(result["ok"])
        self.assertEqual(len(result["errors"]), 1)


class SchedulerTests(unittest.TestCase):
    def setUp(self):
        self.m = load_module("improvement_controller")
        self.c = self.m.ImprovementController()
        self.c._under_high_load = lambda cfg: False
        self.c._check_health = Mock(return_value={"ok": True})
        self.c._run_diagnostics = Mock(return_value={"ok": True})
        self.c._run_security_audit = Mock(return_value={"ok": True, "partial": True})
        self.cfg = dict(self.m.DEFAULT_SCHEDULE)

    def test_each_verified_job_runs_once_and_blocked_jobs_are_honest(self):
        for _ in range(5):
            self.c._dispatch_due(self.cfg)
        for job in (self.c._check_health, self.c._run_diagnostics, self.c._run_security_audit):
            job.assert_called_once()
        self.assertEqual(self.c._job_results["security_audit"]["status"], "PARTIAL")
        self.assertEqual(self.c._job_results["oss_research"]["status"], "BLOCKED")
        self.assertEqual(self.c._job_results["architecture_audit"]["status"], "BLOCKED")

    def test_pause_stop_and_load_prevent_dispatch(self):
        self.c._paused = True
        self.c._dispatch_due(self.cfg)
        self.c._paused = False
        self.c._under_high_load = lambda cfg: True
        self.c._dispatch_due(self.cfg)
        self.c._under_high_load = lambda cfg: False
        self.c._stop_event.set()
        self.c._dispatch_due(self.cfg)
        self.c._check_health.assert_not_called()

    def test_manual_check_updates_status_and_schedule(self):
        self.assertTrue(self.c.run_health_check_now()["ok"])
        self.assertIn("health_check", self.c._last_runs)
        self.c._dispatch_due(self.cfg)
        self.c._check_health.assert_called_once()
        self.c._run_diagnostics.assert_called_once()

    def test_status_does_not_run_expensive_scorecard(self):
        with patch.object(self.m, "compute_scorecard", side_effect=AssertionError("unexpected scan")):
            self.assertIsNone(self.c.status()["scorecard"]["overall_score"])

    def test_failure_is_recorded_and_other_jobs_progress(self):
        self.c._check_health.side_effect = ValueError("bad health")
        self.c._dispatch_due(self.cfg)
        self.assertEqual(self.c._job_results["health_check"]["status"], "FAIL")
        self.c._dispatch_due(self.cfg)
        self.c._run_diagnostics.assert_called_once()


if __name__ == "__main__":
    unittest.main()
