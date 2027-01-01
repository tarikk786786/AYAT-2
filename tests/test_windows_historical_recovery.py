"""Portable fixtures for critical restored Windows contracts; no real OS calls."""
import hashlib
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


class WindowsRecoveryTests(unittest.TestCase):
    def test_probe_closes_device_when_start_or_stop_fails(self):
        from core import audio_devices as audio
        for kind in ("input", "output"):
            with self.subTest(kind=kind):
                sd = Mock()
                stream = sd.InputStream.return_value if kind == "input" else sd.RawOutputStream.return_value
                stream.start.side_effect = RuntimeError("fixture disconnected")
                stream.stop.side_effect = RuntimeError("fixture stop failed")
                with patch.dict(sys.modules, {"sounddevice": sd}), \
                     patch.object(audio, "_probe_results", {}), \
                     patch.object(audio, "_platform_is", return_value="Windows"):
                    self.assertFalse(audio._transport_works(1, kind, ("MME", kind)))
                stream.close.assert_called_once()

    def test_missing_output_never_changes_master(self):
        from core import audio_devices as audio
        from actions import computer_settings as settings
        with patch.object(audio, "_platform_is", return_value="Windows"), \
             patch.object(audio, "_endpoint_for", return_value=None), \
             patch.object(settings, "volume_get") as get, patch.object(settings, "volume_set") as set_:
            self.assertIsNone(audio.get_output_volume("missing"))
            self.assertFalse(audio.set_output_volume(60, "missing"))
            get.assert_not_called()
            set_.assert_not_called()

    def test_failed_windows_catalog_does_not_accept_stdout(self):
        from core import installed_apps as apps
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "Safe.lnk").touch()
            query = SimpleNamespace(returncode=1, stdout=b'{"Name":"Wrong","AppID":"Wrong"}')
            with patch.object(apps, "_windows_folder", side_effect=lambda x: tmp if x == 0x19 else ""), \
                 patch.object(apps.subprocess, "run", return_value=query):
                self.assertEqual([a.name for a in apps._read_windows()], ["Safe"])

    def test_router_duplicate_manifest_members_rejected(self):
        from core import runtime_pins
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "OmniRoute.3.8.56.exe"
            target.write_bytes(b"fixture")
            entry = {"path": target.name, "bytes": 7, "sha256": hashlib.sha256(b"fixture").hexdigest()}
            manifest = {"schema": 1, "target": "win32-x64", "version": "3.8.56", "files": [entry, entry]}
            self.assertFalse(runtime_pins.verify_router_binary(root, manifest)["ok"])

    def test_build_success_exit_without_binary_is_failure(self):
        import build_windows_exe as builder
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(builder, "ROOT", Path(tmp)), \
             patch.object(builder, "_pyinstaller_command", return_value=["fixture"]), \
             patch.object(builder, "BASE_SITES", []), \
             patch.object(builder.subprocess, "run", return_value=SimpleNamespace(returncode=0)):
            self.assertEqual(builder.build_candidate(["fixture"], Path(tmp), "fixture-commit"), 1)
            self.assertFalse((Path(tmp)/"dist/AYAT").exists())

    def test_window_geometry_error_is_not_a_zero_rectangle(self):
        from actions import window_control as control
        import ctypes
        from ctypes import wintypes
        fake = Mock()
        fake.GetWindowRect.return_value = 0
        with patch.object(control, "ctypes", ctypes, create=True), \
             patch.object(control, "wintypes", wintypes, create=True), \
             patch.object(control, "_user32", fake, create=True):
            with self.assertRaisesRegex(OSError, "geometry"):
                control._rect(1)


if __name__ == "__main__":
    unittest.main()
