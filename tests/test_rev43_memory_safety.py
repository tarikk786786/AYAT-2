"""Regressions for concurrent memory, corrupted files, and optional voice imports."""
import builtins
import json
import subprocess
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from memory import memory_manager as memory
from core import tts


class MemorySafetyTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "memory.json"
        patcher = patch.object(memory, "MEMORY_PATH", self.path)
        patcher.start()
        self.addCleanup(patcher.stop)
        from core import oskey, secretstore
        for target, name, value in ((oskey, "key", lambda: b"\x91" * 32), (secretstore, "os_key", True)):
            protection = patch.object(target, name, value)
            protection.start()
            self.addCleanup(protection.stop)

    def test_concurrent_distinct_updates_survive(self):
        start = threading.Barrier(12)
        def save(index):
            start.wait(timeout=10)
            memory.remember(str(index), f"value {index}")
        with ThreadPoolExecutor(max_workers=12) as pool:
            list(pool.map(save, range(12)))
        self.assertEqual(set(memory.load_memory()["notes"]), {str(i) for i in range(12)})

    def test_corruption_preserved_by_every_mutator(self):
        for raw in (b"{broken", b"[]", b'{"notes": []}', b'{"sessions": {}}'):
            for fn in (
                lambda: memory.remember("new", "value"),
                lambda: memory.save_memory({"notes": {}}),
                lambda: memory.forget("old"),
                memory.deduplicate_memory,
                lambda: memory.save_session_summary("summary"),
                memory.pop_last_session,
            ):
                with self.subTest(raw=raw, operation=fn):
                    self.path.write_bytes(raw)
                    with self.assertRaises(RuntimeError):
                        fn()
                    self.assertEqual(self.path.read_bytes(), raw)

    def test_failed_replace_preserves_original_and_cleans_temp(self):
        memory.remember("old", "original")
        before = self.path.read_bytes()
        with patch("os.replace", side_effect=OSError("injected")):
            with self.assertRaises(OSError):
                memory.remember("new", "not committed")
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(set(self.path.parent.iterdir()), {self.path, memory._lock_path(self.path)})

    def test_failed_trim_does_not_announce_deleted_memory(self):
        memory.remember("old", "original")
        before = self.path.read_bytes()
        with patch.object(memory, "MEMORY_MAX_CHARS", 130), patch.object(memory, "_trim_notifier") as notifier:
            with patch("os.replace", side_effect=OSError("injected")):
                with self.assertRaises(OSError):
                    memory.remember("new", "not committed")
            notifier.assert_not_called()
        self.assertEqual(self.path.read_bytes(), before)

    def test_corrupt_read_keeps_legacy_startup_shape_but_cannot_be_saved(self):
        self.path.write_bytes(b"{broken")
        invalid = memory.load_memory()
        self.assertEqual(invalid["notes"], {})
        self.path.unlink()
        with self.assertRaises(RuntimeError):
            memory.save_memory(invalid)
        self.assertFalse(self.path.exists())

    def test_stale_snapshot_cannot_remove_new_memory(self):
        memory.remember("old", "original")
        stale = memory.load_memory()
        memory.remember("new", "keep")
        stale["notes"].pop("old")
        with self.assertRaises(RuntimeError):
            memory.save_memory(stale)
        self.assertEqual(set(memory.load_memory()["notes"]), {"old", "new"})

    def test_current_snapshot_can_be_saved(self):
        memory.remember("old", "original")
        snapshot = memory.load_memory()
        snapshot["notes"].pop("old")
        memory.save_memory(snapshot)
        self.assertEqual(memory.load_memory()["notes"], {})

    def test_sessions_and_utf8_round_trip(self):
        memory.remember("language", "اردو हिन्दी")
        memory.save_session_summary("a", "ur")
        memory.save_session_summary("b")
        self.assertEqual(memory.pop_last_session()["summary"], "b")
        self.assertEqual(memory.pop_last_session()["summary"], "a")
        self.assertIsNone(memory.pop_last_session())
        self.assertEqual(memory.load_memory()["notes"]["language"]["value"], "اردو हिन्दी")

    def test_legacy_bare_value_is_not_deleted_by_dedup(self):
        self.path.write_text(json.dumps({"notes": {"legacy": "keep me"}}), encoding="utf-8")
        memory.deduplicate_memory()
        self.assertEqual(memory.load_memory()["notes"]["legacy"], "keep me")

    def test_export_cannot_overwrite_live_store(self):
        memory.remember("old", "original")
        before = self.path.read_bytes()
        with self.assertRaises(ValueError):
            memory.export_memory(self.path)
        self.assertEqual(self.path.read_bytes(), before)


class VoiceSafetyTests(unittest.TestCase):
    def test_compatibility_failure_never_installs_packages(self):
        real_import = builtins.__import__
        def fail_import(name, *args, **kwargs):
            if name == "kokoro":
                raise ImportError("cannot import name AlbertModel")
            return real_import(name, *args, **kwargs)
        with patch("builtins.__import__", side_effect=fail_import), patch.object(subprocess, "run") as run:
            with self.assertRaises(RuntimeError):
                tts._import_kokoro_pipeline()
            run.assert_not_called()

    def test_import_success_returns_pipeline(self):
        import sys
        from types import SimpleNamespace
        sentinel = object()
        with patch.dict(sys.modules, {"kokoro": SimpleNamespace(KPipeline=sentinel)}):
            self.assertIs(tts._import_kokoro_pipeline(), sentinel)


if __name__ == "__main__":
    unittest.main()
