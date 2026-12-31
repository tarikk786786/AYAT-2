"""Offline regression tests for discovery metadata and Piper downloads."""
import importlib.util
from pathlib import Path
import sys
import tempfile
from types import ModuleType
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parent.parent


def load_discovery(directory):
    paths = ModuleType("core.paths")
    paths.data_dir = lambda: Path(directory)
    security = ModuleType("core.security_hub")
    security.audit_event = Mock()
    security.wrap_untrusted = lambda source, text: text
    security.is_emergency_stopped = lambda: False
    spec = importlib.util.spec_from_file_location("_test_discovery", ROOT / "core/continuous_discovery.py")
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {"core.paths": paths, "core.security_hub": security}):
        spec.loader.exec_module(module)
    return module


def load_piper(directory):
    audio = ModuleType("providers.audio")
    base = ModuleType("providers.base")
    base.DEFAULT_CAPS = {}
    base.Field = Mock()
    package = ModuleType("providers")
    package.__path__ = [str(ROOT / "providers")]
    spec = importlib.util.spec_from_file_location("providers.tts_piper", ROOT / "providers/tts_piper.py")
    module = importlib.util.module_from_spec(spec)
    # Prevent import-time writes to the application's real voice directory.
    with patch.dict(sys.modules, {"providers": package, "providers.audio": audio, "providers.base": base}):
        with patch.object(Path, "mkdir"), patch.object(Path, "write_text"), patch.object(Path, "unlink"):
            spec.loader.exec_module(module)
    module._VOICE_DIR = Path(directory)
    return module


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.d = load_discovery(self.temp.name)

    def test_unknown_license_not_open_source(self):
        self.d._fetch_json = lambda *a: {"items": [
            {"full_name": "unknown"}, {"full_name": "custom", "license": {"spdx_id": "LicenseRef-Custom"}},
            {"full_name": "known", "license": {"spdx_id": "MIT"}}]}
        rows = self.d.discover_github_tech("voice")
        self.assertEqual([r["free_open_source"] for r in rows], [False, False, True])
        self.assertTrue(all(r["license_review_required"] for r in rows))

    def test_partial_results_are_not_cached_as_success(self):
        self.d.discover_github_tech = Mock(side_effect=OSError("offline"))
        self.d.discover_huggingface_models = Mock(return_value=[])
        self.d.check_pypi_package = lambda p: {"name": p}
        self.d.check_npm_package = lambda p: {"name": p}
        first = self.d.run_discovery_sweep()
        self.assertEqual(first["status"], "PARTIAL")
        self.assertIn("github_error", first["failed_sources"])
        self.d.discover_github_tech.side_effect = None
        self.d.discover_github_tech.return_value = []
        self.assertEqual(self.d.run_discovery_sweep()["status"], "PASS")
        self.assertTrue(self.d.run_discovery_sweep()["skipped"])

    def test_busy_and_emergency_skip(self):
        self.d.is_emergency_stopped = lambda: True
        self.assertTrue(self.d.run_discovery_sweep()["skipped"])
        self.d.is_emergency_stopped = lambda: False
        with self.d._SWEEP_LOCK:
            self.assertTrue(self.d.run_discovery_sweep()["skipped"])

    def test_only_one_background_worker(self):
        with patch.object(self.d.threading, "Thread") as thread:
            thread.return_value.is_alive.return_value = True
            self.d.start_daily_discovery()
            self.d.start_daily_discovery()
            thread.assert_called_once()
            thread.return_value.start.assert_called_once()


class PiperTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.p = load_piper(self.temp.name)
        self.path = Path(self.temp.name)

    def test_orphan_model_is_not_installed(self):
        (self.path / "hi_IN-test.onnx").write_bytes(b"model")
        self.assertEqual(self.p.installed(), [])
        (self.path / "hi_IN-test.onnx.json").write_text("{}")
        self.assertEqual(self.p.installed(), ["hi_IN-test"])

    def _download_with(self, callback):
        piper = ModuleType("piper")
        downloader = ModuleType("piper.download_voices")
        downloader.download_voice = callback
        with patch.dict(sys.modules, {"piper": piper, "piper.download_voices": downloader}):
            return self.p.download("hi_IN-test")

    def test_incomplete_download_does_not_publish_model(self):
        def partial(voice, directory):
            (directory / (voice + ".onnx")).write_bytes(b"model")
        with self.assertRaises(RuntimeError):
            self._download_with(partial)
        self.assertEqual(list(self.path.iterdir()), [])

    def test_orphan_is_repaired_and_staging_cleaned(self):
        (self.path / "hi_IN-test.onnx").write_bytes(b"old")
        def complete(voice, directory):
            (directory / (voice + ".onnx")).write_bytes(b"new")
            (directory / (voice + ".onnx.json")).write_text("{}")
        target = self._download_with(complete)
        self.assertEqual(target.read_bytes(), b"new")
        self.assertEqual(self.p.installed(), ["hi_IN-test"])
        self.assertEqual(len(list(self.path.iterdir())), 2)

    def test_prepare_repairs_missing_config(self):
        (self.path / "hi_IN-test.onnx").write_bytes(b"model")
        with patch.object(self.p, "download") as download:
            report = Mock()
            self.p.prepare({"voice": "hi_IN-test"}, report)
        download.assert_called_once_with("hi_IN-test")
        self.assertIsNone(report.call_args_list[0].args[0])

    def test_catalog_retries_after_network_failure(self):
        httpx = ModuleType("httpx")
        # Use a tiny context manager to model one failed and one successful request.
        from unittest.mock import MagicMock
        httpx.Client = MagicMock()
        client = httpx.Client.return_value.__enter__.return_value
        response = Mock()
        response.json.return_value = {"hi_IN-test": {"language": {"code": "hi_IN"}}}
        client.get.side_effect = [OSError("offline"), response]
        with patch.dict(sys.modules, {"httpx": httpx}):
            self.assertEqual(self.p.catalog(), {})
            self.assertIn("hi_IN-test", self.p.catalog())

    def test_invalid_path(self):
        for name in ("../bad", "..\\bad", "C:bad"):
            with self.assertRaises(ValueError):
                self.p._model_path(name)


if __name__ == "__main__":
    unittest.main()
