"""Protected settings and conflict-aware recovery regressions."""
import base64
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from core import archive_crypto as crypto, backup_manager as backups, oskey, protected_profile as profile, secretstore
from core import settings_service as settings
from memory import memory_manager as memory


class ProtectedSettingsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "config" / "ayat_personality.json"
        self.path.parent.mkdir()
        self.mem = self.root / "memory" / "long_term.json"
        self.ordinary = self.root / "memory" / "routines.json"
        self.ordinary.parent.mkdir()
        for obj, name, val in (
            (backups, "BASE_DIR", self.root), (backups, "BACKUP_DIR", self.root / "backups"),
            (backups, "audit_event", lambda *_: None), (memory, "MEMORY_PATH", self.mem),
            (settings, "SETTINGS_FILE", self.path), (secretstore, "os_key", True),
            (oskey, "key", lambda: b"\x93" * 32),
        ):
            p = patch.object(obj, name, val)
            p.start()
            self.addCleanup(p.stop)

    def test_legacy_profile_migration_and_unknown_field_preservation(self):
        self.path.write_text('{"mode":"caring","future_field":"fixture private data"}')
        self.assertEqual(settings.load_settings()["mode"], "caring")
        self.assertNotIn(b"fixture private data", self.path.read_bytes())
        self.assertEqual(json.loads(self.path.read_bytes())["format"], profile.FORMAT)
        settings.update_settings({"wake_phrase": "fixture private wake phrase"}, strict=True)
        self.assertEqual(settings.load_settings()["wake_phrase"], "fixture private wake phrase")
        self.assertNotIn(b"fixture private wake phrase", self.path.read_bytes())
        self.assertEqual(profile.read(self.path)["future_field"], "fixture private data")

    def test_personality_audit_does_not_log_private_values(self):
        from core import voice_guard
        with patch.object(voice_guard, "PERSONALITY_FILE", self.path), patch.object(voice_guard, "audit_event") as audit:
            voice_guard.update_personality_config(wake_phrase="fixture private wake phrase", life_bedtime="22:15")
            audit.assert_called_once_with("personality_update", {"changed": ["life_bedtime", "wake_phrase"]})
            self.assertEqual(settings.load_settings()["wake_phrase"], "fixture private wake phrase")

    def test_failed_protection_and_tamper_preserve_data_and_fail_safe(self):
        original = b'{"mode":"caring"}'
        self.path.write_bytes(original)
        with patch.object(secretstore, "protect", side_effect=lambda value, name: value):
            self.assertIn("_storage_error", settings.load_settings())
            with self.assertRaises(RuntimeError):
                settings.update_settings({"mode": "serious"})
        self.assertEqual(self.path.read_bytes(), original)
        settings.load_settings()
        envelope = json.loads(self.path.read_bytes())
        prefix, raw = envelope["payload"].split(":", 1)
        blob = bytearray(base64.b64decode(raw))
        blob[-1] ^= 1
        envelope["payload"] = prefix + ":" + base64.b64encode(blob).decode("ascii")
        self.path.write_text(json.dumps(envelope))
        bad = self.path.read_bytes()
        fallback = settings.load_settings()
        self.assertIn("_storage_error", fallback)
        self.assertFalse(fallback["continuous_mode"])
        self.assertFalse(fallback["camera_enabled"])
        with self.assertRaises(RuntimeError):
            settings.update_settings({"mode": "serious"})
        self.assertEqual(self.path.read_bytes(), bad)

    def test_cross_process_updates_are_not_lost(self):
        worker = """
import sys,time
from pathlib import Path
from core import settings_service as s, oskey, secretstore
oskey.key=lambda: b'\\x93'*32
secretstore.os_key=True
gate=Path(sys.argv[2])
end=time.monotonic()+10
while not gate.exists():
    if time.monotonic()>end:raise RuntimeError('gate timeout')
    time.sleep(.005)
s.update_settings({sys.argv[3]:sys.argv[4]},path=Path(sys.argv[1]),strict=True)
"""
        gate = self.root / "gate"
        values = {"mode": "caring", "language_style": "urdu", "wake_phrase": "fixture phrase",
                  "response_length": "detailed"}
        procs = [subprocess.Popen([sys.executable, "-c", worker, str(self.path), str(gate), k, v],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                 for k,v in values.items()]
        try:
            gate.touch()
            for proc in procs:
                _, err = proc.communicate(timeout=25)
                self.assertEqual(proc.returncode, 0, err)
        finally:
            for proc in procs:
                if proc.poll() is None:
                    proc.kill()
                    proc.communicate()
        cfg = settings.load_settings()
        for k,v in values.items():
            self.assertEqual(cfg[k], v)

    def test_portable_profile_rewraps_in_distinct_context(self):
        password = "fixture unique portable passphrase"
        with patch.object(secretstore, "_ids", return_value=("source-profile-context",)):
            settings.update_settings({"mode": "caring", "wake_phrase": "fixture phrase"})
            old = self.path.read_bytes()
            result = backups.create_backup(passphrase=password)
            self.assertTrue(result["ok"], result)
        dest = self.root / "destination"
        dest.mkdir()
        dest_profile = dest / "config/ayat_personality.json"
        with patch.object(secretstore, "_ids", return_value=("target-profile-context",)), patch.object(oskey, "key", return_value=b"\x94"*32), patch.object(backups, "BASE_DIR", dest):
            with self.assertRaises(RuntimeError):
                profile.decode(old)
            restored = backups.restore_backup(result["path"], passphrase=password)
            self.assertTrue(restored["ok"], restored)
            self.assertEqual(settings.load_settings(dest_profile)["wake_phrase"], "fixture phrase")
            self.assertNotIn(b"fixture phrase", dest_profile.read_bytes())

    def _restore_fixture(self):
        settings.update_settings({"mode": "caring"})
        memory.remember("old", "fixture")
        self.ordinary.write_text('{"routine":"archived"}')
        archive = backups.create_backup()
        self.assertTrue(archive["ok"], archive)
        settings.update_settings({"mode": "serious"})
        memory.remember("new", "keep")
        self.ordinary.write_text('{"routine":"current"}')
        return archive["path"]

    def test_later_write_failure_rolls_back_unchanged_protected_files(self):
        archive = self._restore_fixture()
        prior = (self.path.read_bytes(), self.mem.read_bytes())
        replace = os.replace
        def fail_routine(src, dst):
            if Path(dst).resolve() == self.ordinary.resolve():
                raise OSError("fixture replace failure")
            return replace(src, dst)
        with patch("os.replace", side_effect=fail_routine):
            result = backups.restore_backup(archive)
        self.assertFalse(result["ok"], result)
        self.assertEqual(set(result["rolled_back"]), {"memory/long_term.json", "config/ayat_personality.json"})
        self.assertEqual((self.path.read_bytes(), self.mem.read_bytes()), prior)
        self.assertEqual(self.ordinary.read_text(), '{"routine":"current"}')
        self.assertTrue(backups.validate_backup(result["pre_restore_backup"])["ok"])

    def test_rollback_refuses_to_overwrite_a_concurrent_update(self):
        archive = self._restore_fixture()
        replace = os.replace
        def concurrent(src, dst):
            if Path(dst).resolve() == self.ordinary.resolve():
                settings.update_settings({"mode": "playful"})
                raise OSError("fixture replace failure")
            return replace(src, dst)
        with patch("os.replace", side_effect=concurrent):
            result = backups.restore_backup(archive)
        self.assertFalse(result["ok"], result)
        self.assertIn("config/ayat_personality.json", result["rollback_conflicts"])
        self.assertIn("memory/long_term.json", result["rolled_back"])
        self.assertEqual(settings.load_settings()["mode"], "playful")
        self.assertIn("new", memory.load_memory()["notes"])

    def test_profile_change_after_pre_restore_snapshot_aborts_and_rolls_back_memory(self):
        archive = self._restore_fixture()
        before_memory = self.mem.read_bytes()
        create = backups.create_backup
        def update_after_snapshot(*args, **kwargs):
            result = create(*args, **kwargs)
            if args and args[0] == "pre-restore":
                settings.update_settings({"mode": "cheerful"})
            return result
        with patch.object(backups, "create_backup", side_effect=update_after_snapshot):
            result = backups.restore_backup(archive)
        self.assertFalse(result["ok"], result)
        self.assertFalse(result["may_be_partial"])
        self.assertIn("memory/long_term.json", result["rolled_back"])
        self.assertEqual(self.mem.read_bytes(), before_memory)
        self.assertEqual(settings.load_settings()["mode"], "cheerful")
        self.assertEqual(self.ordinary.read_text(), '{"routine":"current"}')

    def test_corrupt_profile_archive_fails_before_mutation(self):
        memory.remember("preserve", "fixture")
        before = self.mem.read_bytes()
        archive = self.root / "malformed.ayatbak"
        entries = {"config/ayat_personality.json": b'{"mode":"caring","mode":"serious"}',
                   "memory/long_term.json": b'{"notes":{"replacement":"fixture"}}'}
        with crypto.encrypted_writer(archive) as stream, zipfile.ZipFile(stream, "w") as zf:
            for name, value in entries.items():
                zf.writestr(name, value)
            zf.writestr("manifest.json", json.dumps({"files": {k: hashlib.sha256(v).hexdigest() for k,v in entries.items()}}))
        outcome = backups.restore_backup(archive)
        self.assertFalse(outcome["ok"], outcome)
        self.assertFalse(outcome["may_be_partial"])
        self.assertIsNone(outcome["pre_restore_backup"])
        self.assertEqual(self.mem.read_bytes(), before)
        self.assertFalse(self.path.exists())

    def test_rollback_removes_only_our_newly_created_protected_files(self):
        archive = self._restore_fixture()
        self.path.unlink()
        self.mem.unlink()
        replace = os.replace
        def fail_routine(src, dst):
            if Path(dst).resolve() == self.ordinary.resolve():
                raise OSError("fixture failure")
            return replace(src, dst)
        with patch("os.replace", side_effect=fail_routine):
            result = backups.restore_backup(archive)
        self.assertFalse(result["ok"], result)
        self.assertEqual(len(result["rolled_back"]), 2)
        self.assertFalse(self.path.exists())
        self.assertFalse(self.mem.exists())


if __name__ == "__main__":
    unittest.main()
