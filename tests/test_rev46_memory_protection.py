"""Actual protected memory codec, migration, cooperative process lock and backup tests."""
import base64
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from core import backup_manager as backups, oskey, secretstore
from memory import memory_manager as memory


class MemoryProtectionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "memory" / "long_term.json"
        self.path.parent.mkdir()
        for target, name, value in (
            (memory, "MEMORY_PATH", self.path), (memory, "BASE_DIR", self.root),
            (backups, "BASE_DIR", self.root), (backups, "BACKUP_DIR", self.root / "backups"),
            (secretstore, "os_key", True), (oskey, "key", lambda: b"\xa5" * 32),
            (backups, "audit_event", lambda *_: None),
        ):
            p = patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)

    def test_legacy_migration_and_new_writes_are_protected(self):
        self.path.write_text(json.dumps({"notes": {"old": "fixture private Urdu اردو"}}, ensure_ascii=False), encoding="utf-8")
        self.assertEqual(memory.load_memory()["notes"]["old"], "fixture private Urdu اردو")
        raw = self.path.read_bytes()
        self.assertNotIn(b"fixture private", raw)
        self.assertEqual(json.loads(raw)["format"], "AYAT_MEMORY_PROTECTED_1")
        memory.remember("new", "fixture new private fact")
        self.assertNotIn(b"fixture new private fact", self.path.read_bytes())
        self.assertEqual(memory.load_memory()["notes"]["new"]["value"], "fixture new private fact")

    def test_failed_encryption_preserves_legacy_bytes(self):
        raw = b'{"notes":{"old":"fixture secret"}}'
        self.path.write_bytes(raw)
        with patch.object(secretstore, "protect", side_effect=lambda value, name: value):
            with self.assertRaises(RuntimeError):
                memory.remember("new", "new")
        self.assertEqual(self.path.read_bytes(), raw)

    def test_tampered_ciphertext_cannot_be_overwritten(self):
        memory.remember("old", "private")
        obj = json.loads(self.path.read_bytes())
        prefix, encoded = obj["payload"].split(":", 1)
        # DPAPI has a metadata header that is not necessarily integrity-checked.
        # Alter the trailing authenticated bytes, not the version/header.
        data = bytearray(base64.b64decode(encoded, validate=True))
        data[-1] ^= 1
        obj["payload"] = prefix + ":" + base64.b64encode(data).decode("ascii")
        raw = json.dumps(obj).encode()
        self.path.write_bytes(raw)
        with self.assertRaises(RuntimeError):
            memory.remember("new", "new")
        self.assertEqual(self.path.read_bytes(), raw)

    def test_default_export_is_protected(self):
        memory.remember("old", "private fixture text")
        exported = Path(memory.export_memory())
        self.assertNotIn(b"private fixture text", exported.read_bytes())
        self.assertEqual(json.loads(exported.read_bytes())["format"], "AYAT_MEMORY_PROTECTED_1")

    def test_backup_migrates_legacy_without_plaintext_archive_and_restores(self):
        self.path.write_text('{"notes":{"old":"fixture archived secret"}}', encoding="utf-8")
        result = backups.create_backup()
        self.assertTrue(result["ok"], result)
        with backups.open_backup(result["path"]) as (zf, authenticated):
            self.assertTrue(authenticated)
            raw = zf.read("memory/long_term.json")
        self.assertNotIn(b"fixture archived secret", raw)
        memory.remember("new", "new")
        restore = backups.restore_backup(result["path"])
        self.assertTrue(restore["ok"], restore)
        self.assertEqual(memory.load_memory()["notes"]["old"], "fixture archived secret")
        self.assertNotIn("new", memory.load_memory()["notes"])
        self.assertNotIn(b"fixture archived secret", self.path.read_bytes())

    def test_restore_rejects_invalid_memory_before_other_files_change(self):
        memory.remember("old", "private")
        folder = self.root / "config"
        folder.mkdir()
        target = folder / "ayat_personality.json"
        target.write_text('{"mode":"old"}', encoding="utf-8")
        archive = self.root / "bad.zip"
        entries = {"config/ayat_personality.json": b'{"mode":"changed"}',
                   "memory/long_term.json": b'{"format":"AYAT_MEMORY_PROTECTED_1","payload":"invalid"}'}
        with zipfile.ZipFile(archive, "w") as zf:
            for name, data in entries.items():
                zf.writestr(name, data)
            zf.writestr("manifest.json", json.dumps({"files": {name: hashlib.sha256(data).hexdigest() for name, data in entries.items()}}))
        before = self.path.read_bytes()
        result = backups.restore_backup(archive, allow_legacy=True)
        self.assertFalse(result["ok"], result)
        self.assertEqual(target.read_text(), '{"mode":"old"}')
        self.assertEqual(self.path.read_bytes(), before)

    def test_computer_control_reads_protected_identity(self):
        from actions import computer_control as computer
        memory.remember("name", "Fixture Person", "identity")
        with patch.object(computer, "_MEMORY_PATH", self.path):
            self.assertEqual(computer._user_profile()["name"], "Fixture Person")
        self.assertNotIn(b"Fixture Person", self.path.read_bytes())

    def test_monitor_write_respects_encryption_and_unrelated_facts(self):
        from actions import background_monitor as monitor
        self.assertIn("Now monitoring", monitor.add_monitor("weather fixture"))
        memory.remember("other", "keep me")
        self.assertIn("weather fixture", monitor.list_monitors())
        self.assertIn("Stopped monitoring", monitor.remove_monitor("weather fixture"))
        self.assertEqual(memory.load_memory()["notes"]["other"]["value"], "keep me")
        self.assertNotIn(b"keep me", self.path.read_bytes())
        self.assertEqual(monitor.list_monitors(), [])

    def test_monitor_conflict_never_resurrects_removed_item(self):
        from actions import background_monitor as monitor
        import copy
        monitor.add_monitor("weather fixture")
        previous = monitor._load()
        modified = copy.deepcopy(previous)
        modified["weather_fixture"]["last_check"] = "2026-12-31"
        monitor.remove_monitor("weather fixture")
        with self.assertRaises(RuntimeError):
            monitor._save(modified, previous)
        self.assertEqual(monitor.list_monitors(), [])

    def test_memory_restore_conflict_preserves_newer_data(self):
        memory.remember("old", "fixture")
        prior = memory.snapshot_memory_file(self.path)
        expected = hashlib.sha256(prior).hexdigest()
        memory.remember("new", "newer")
        current = self.path.read_bytes()
        with self.assertRaises(RuntimeError):
            memory.restore_memory_file(self.path, prior, expected_sha=expected)
        self.assertEqual(self.path.read_bytes(), current)
        self.assertIn("new", memory.load_memory()["notes"])

    def test_restore_plaintext_api_cannot_bypass_encryption(self):
        with self.assertRaises(RuntimeError):
            memory.restore_memory_file(self.path, b'{"notes": {}}', expected_sha=None)
        self.assertFalse(self.path.exists())

    def test_legacy_windows_console_encoding_does_not_fail_committed_write(self):
        with io.TextIOWrapper(io.BytesIO(), encoding="cp1252", errors="strict") as console:
            with patch("sys.stdout", console):
                memory.remember("नाम", "fixture")
                memory.save_session_summary("fixture")
        self.assertIn("नाम", memory.load_memory()["notes"])

    def test_closed_log_sink_does_not_fail_committed_write(self):
        with patch("builtins.print", side_effect=OSError("closed output")):
            memory.remember("fixture", "saved")
        self.assertEqual(memory.load_memory()["notes"]["fixture"]["value"], "saved")

    def test_cross_process_updates_are_serialized(self):
        worker = """
import sys,time
from pathlib import Path
from memory import memory_manager as m
from core import oskey,secretstore
oskey.key=lambda: b'\\xa5'*32
secretstore.os_key=True
m.MEMORY_PATH=Path(sys.argv[1])
gate=Path(sys.argv[2])
end=time.monotonic()+10
while not gate.exists():
    if time.monotonic()>end: raise RuntimeError('fixture gate timed out')
    time.sleep(.005)
for i in range(5): m.remember(sys.argv[3]+'-'+str(i), 'fixture')
"""
        gate = self.root / "start"
        procs = [subprocess.Popen([sys.executable, "-c", worker, str(self.path), str(gate), str(i)],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                 for i in range(4)]
        try:
            gate.touch()
            for process in procs:
                _, err = process.communicate(timeout=25)
                self.assertEqual(process.returncode, 0, err)
        finally:
            for process in procs:
                if process.poll() is None:
                    process.kill()
                    process.communicate()
        self.assertEqual(len(memory.load_memory()["notes"]), 20)


if __name__ == "__main__":
    unittest.main()
