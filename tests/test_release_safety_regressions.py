"""Release safety regressions; no network, installs or physical devices."""
import importlib.util
from pathlib import Path
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parent.parent


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class UpgradeSafetyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        paths = ModuleType("core.paths")
        paths.data_dir = lambda: Path(self.temp.name)
        with patch.dict(sys.modules, {"core.paths": paths}):
            self.u = load("core/upgrader.py", "_safe_upgrader")

    def test_source_update_is_blocked_without_git_mutation(self):
        with patch.object(self.u, "_git", side_effect=AssertionError("unexpected git call")):
            result = self.u.apply_upstream_upgrade()
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "BLOCKED")

    def test_legacy_cache_cannot_activate_models(self):
        self.u.MODEL_CACHE_FILE.parent.mkdir(parents=True)
        self.u.MODEL_CACHE_FILE.write_text('{"live_models":["unverified"]}')
        self.assertEqual(self.u.load_cached_models(), {})

    def test_discovery_does_not_activate_unknown_prices(self):
        google = ModuleType("google")
        genai = ModuleType("google.genai")
        model = SimpleNamespace(name="models/gemini-99-pro", supported_actions=["generateContent"])
        genai.Client = Mock(return_value=SimpleNamespace(models=SimpleNamespace(list=lambda: [model])))
        google.genai = genai
        with patch.dict(sys.modules, {"google": google, "google.genai": genai}):
            result = self.u.discover_and_upgrade_models("dummy")
        self.assertTrue(result["ok"])
        self.assertFalse(result["upgraded"])
        self.assertFalse(result["pricing_verified"])
        self.assertEqual(result["smart_top"], ["gemini-99-pro"])
        self.assertFalse(self.u.MODEL_CACHE_FILE.exists())


class SetupSafetyTests(unittest.TestCase):
    def setUp(self):
        self.s = load("setup.py", "_safe_setup")

    def test_setup_subprocess_uses_project_directory(self):
        with patch.object(self.s.subprocess, "run") as run:
            self.s._run("test", ["dummy"])
        run.assert_called_once_with(["dummy"], check=True, cwd=ROOT)

    def test_no_browser_download_by_default(self):
        with patch.object(sys, "argv", ["setup.py"]), patch.object(self.s, "_run") as run, patch.object(self.s, "_check_python"), patch.object(self.s, "_check_assets"), patch.object(self.s, "OS", "Linux"):
            self.s.main()
        self.assertEqual(run.call_count, 1)

    def test_browser_download_is_opt_in(self):
        with patch.object(sys, "argv", ["setup.py", "--with-browsers"]), patch.object(self.s, "_run") as run, patch.object(self.s, "_check_python"), patch.object(self.s, "_check_assets"), patch.object(self.s, "OS", "Linux"):
            self.s.main()
        self.assertEqual(run.call_count, 2)


if __name__ == "__main__":
    unittest.main()
