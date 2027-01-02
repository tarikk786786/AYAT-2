"""Tests for Rev32 native api_key_health, frontend hash preservation, and Live Workbench."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.api_key_health import (  # noqa: E402
    classify_provider_error,
    clear_provider_health,
    get_provider_health_snapshot,
    redact_error,
)

_HAS_QT = importlib.util.find_spec("PyQt6") is not None


class TestRev32NativeWorkbench(unittest.TestCase):
    def test_api_key_error_classification_and_redaction(self):
        clear_provider_health()
        fake_key = "AIza" + "Sy" + "A" * 28
        err = f"received 1008 (policy violation) API key not valid: {fake_key}"
        res = classify_provider_error("gemini", err)
        self.assertEqual(res["kind"], "INVALID_API_KEY")
        self.assertFalse(res["retryable"])
        self.assertFalse(res["ollama_required"])
        self.assertNotIn("AIzaSy", res["message"])
        self.assertIn("omniroute", res["suggested_fallbacks"])

        rl = classify_provider_error("groq", "HTTP 429 rate limit Bearer secret-tok-123")
        self.assertEqual(rl["kind"], "QUOTA_OR_RATE_LIMIT")
        self.assertTrue(rl["retryable"])
        self.assertNotIn("secret-tok-123", rl["message"])

        snap = get_provider_health_snapshot()
        self.assertEqual(len(snap), 2)
        self.assertEqual(redact_error("sk-" + "1234567890" * 2), "[REDACTED]")
        clear_provider_health()

    def test_protected_native_frontend_files_match_reviewed_hashes(self):
        baseline_file = ROOT / "docs" / "rev32_baseline_frontend_hashes.json"
        self.assertTrue(baseline_file.is_file(), "Baseline frontend hash manifest missing")
        baseline = json.loads(baseline_file.read_text(encoding="utf-8"))
        # Keep the historical Rev32 baseline intact. Rev39 intentionally repairs
        # local-file drop validation and stale camera preview handling.
        # The later remote pairing repair changes only cached read-only firewall
        # diagnostics and the owner's network-policy notice in the overlay.
        # Everything else remains pinned to the original review baseline.
        self.assertEqual(baseline["gui/widgets.py"],
                         "962c8bcde8994f1162c0bc81ef2b49b339bf75d0a9d69de6a2a325ea55499a18")
        baseline["gui/widgets.py"] = "4e7f80cb31377448fe616ffc45b2ef92839038edd9a7b582308d6ed1c8b2dff4"
        self.assertEqual(baseline["gui/overlays.py"],
                         "54ee333b3ac5e24cd35f54000ad39463169448e54823d8477ce479cc0f4e2100")
        baseline["gui/overlays.py"] = "d8fed3a77c131d70ed19458fde2087f1ed04a6e344ad113cc3f180b52062bc75"
        # Owner explicitly requested the startup-workbench redesign. Keep the
        # historical manifest unchanged and pin each reviewed replacement.
        baseline.update({
            # Owner-requested bounded Earth/workbench splitter resizing; exact CRLF digest
            # independently computed from the reviewed source, not a wildcard.
            "gui/window.py": "dbdba903beaec9d0642b05620e9666a12a7351dc8909757462db85d628f7fb9e",
            "gui/hud.py": "f4dd835a4982a42311d6bfff7daaf4f0c11416f63b3831c2f4670ddf33b6a6e3",
            "gui/theme.py": "e410cef9dc529f58c4b33f02671a50fb52d50cdc561a919a1824bc0079cf6174",
            "gui/style.py": "101ebcdaba9ff0e44c9e631d78b0250f1a3369c62403685086fe225515bbb846",
            "gui/widgets.py": "484f05d026f2cc15e28a1c644e93eb369b52b8c242f51b3acf09a8fc9035e3eb",
            "gui/overlays.py": "d4c256c858949440bf8be990c2ace514e3b813d9e8afbf8724b4dde00562bfbc",
            "gui/look.py": "dd159c1d42afe9e250f075d615f4cb74571420f0817d0a9a134db6028c981eaf",
            # Explore entry point and pre-QApplication WebEngine context sharing.
            "ui.py": "9afdc1b16605b23cc366306dfd3af387134ce48d4cddada5d43dd5622066c619",
            "gui/workbench.py": "15a695703528574052c07ecb317b3afec158454b850637ccd98cf80a110bdd61",
            "gui/workspaces.py": "f5270e6e7b94aa1f3219a4550eeb14c08ea2bd23765eb19359b96b4d230bcdc0",
            "gui/metrics.py": "3f8f60ba0f6edd8ad5a6b3f85a9d1ad541b5ff9a2bb9caca48e579a27ffdf551",
        })
        # gui/ayat_hub.py has exactly one additive LIVE WORKBENCH button binding.
        for rel, expected in baseline.items():
            if rel == "gui/ayat_hub.py":
                continue
            raw = (ROOT / rel).read_bytes()
            # The original manifest was created from a Windows CRLF checkout.
            actual = hashlib.sha256(raw.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")).hexdigest()
            self.assertEqual(actual, expected, f"Protected frontend file modified: {rel}")

    @unittest.skipUnless(_HAS_QT, "PyQt6 not installed in this environment")
    def test_live_workbench_panel_offscreen_creation_and_snapshot(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PyQt6.QtWidgets import QApplication
        from gui.live_workbench_panel import NativeLiveWorkbench

        app = QApplication.instance() or QApplication([])
        self.assertIsNotNone(app)
        wb = NativeLiveWorkbench()
        self.assertEqual(wb._tabs.count(), 6)
        wb._apply_snapshot({
            "primary_app": "python-pyqt6-native",
            "brain_integrity_ok": True,
            "emergency_stopped": False,
            "pack_count": 14,
            "staged_runtimes": {"whisper_cpp": True, "silero_vad": True, "omniroute": True},
            "packs": [],
            "paired_status_devices": 0,
            "devices": [],
            "provider_health": [],
        })
        self.assertIn("14 packs", wb._status.text())
        self.assertIn("python-pyqt6-native", wb._packs_out.toPlainText())
        wb.deleteLater()


if __name__ == "__main__":
    unittest.main()
