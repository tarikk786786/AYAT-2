"""Synthetic credential restore fault-injection regressions."""
import hashlib
import json
import os
import tempfile
import unittest
import uuid
import zipfile
from pathlib import Path
from unittest.mock import patch

from core import archive_crypto as crypto, backup_manager as backups, oskey, secretstore
from memory import config_manager as settings


class CredentialRecoveryTests(unittest.TestCase):
    rel = "config/api_keys.json"

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        # Windows hosted runners may supply a short (8.3) TEMP path; recovery
        # resolves its destination to the long path. Normalize both sides of
        # the injector or no fault occurs and the test silently exercises success.
        self.root = Path(folder.name).resolve()
        self.injected_faults = 0
        self.path = self.root / self.rel
        self.other = self.root / "memory/routines.json"
        self.other.parent.mkdir()
        self.other.write_bytes(b'{"old":true}')
        for obj, name, value in (
            (backups, "BASE_DIR", self.root), (backups, "BACKUP_DIR", self.root / "backups"),
            (backups, "audit_event", lambda *_: None), (secretstore, "os_key", True),
            (oskey, "key", lambda: b"\x97" * 32), (settings, "CONFIG_FILE", self.path),
        ):
            p = patch.object(obj, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.old = {"provider_key_demo": "fixture-old", "unknown": {"enabled": True}}
        self.new = {"provider_key_demo": "fixture-new", "unknown": {"enabled": False}}
        settings._write_config(self.old)

    def read(self):
        return settings._decode_credentials(json.loads(self.path.read_bytes()))

    def archive(self, raw=None):
        if raw is None:
            source = self.root / "source.json"
            settings._write_config(self.new, source)
            raw = source.read_bytes()
        entries = {self.rel: raw, "memory/routines.json": b'{"new":true}'}
        path = self.root / f"fixture-{uuid.uuid4().hex}.ayatbak"
        with crypto.encrypted_writer(path) as stream, zipfile.ZipFile(stream, "w") as zf:
            for rel, data in entries.items():
                zf.writestr(rel, data)
            zf.writestr("manifest.json", json.dumps({"files": {
                rel: hashlib.sha256(data).hexdigest() for rel, data in entries.items()}}))
        return path

    def fail_other(self, newer=False):
        replace = os.replace
        def operation(src, dst):
            if Path(dst).resolve() == self.other.resolve():
                self.injected_faults += 1
                if newer:
                    settings.update_config_values({"provider_key_demo": "fixture-concurrent"})
                raise OSError("fixture subsequent failure")
            return replace(src, dst)
        return patch("os.replace", side_effect=operation)

    def test_later_failure_restores_old_protected_settings(self):
        archive = self.archive()
        with self.fail_other():
            result = backups.restore_backup(archive, include_api_keys=True)
        self.assertEqual(self.injected_faults, 1, "expected destination fault was not triggered")
        self.assertFalse(result["ok"], result)
        self.assertFalse(result["may_be_partial"], result)
        self.assertIn(self.rel, result["rolled_back"])
        self.assertEqual(self.read(), self.old)
        self.assertNotIn(b"fixture-old", self.path.read_bytes())

    def test_concurrent_update_before_install_is_preserved(self):
        archive = self.archive()
        create = backups.create_backup
        def create_then_update(*args, **kwargs):
            result = create(*args, **kwargs)
            settings.update_config_values({"provider_key_demo": "fixture-concurrent"})
            return result
        with patch.object(backups, "create_backup", side_effect=create_then_update):
            result = backups.restore_backup(archive, include_api_keys=True)
        self.assertFalse(result["ok"], result)
        self.assertFalse(result["may_be_partial"], result)
        self.assertEqual(self.read()["provider_key_demo"], "fixture-concurrent")

    def test_rollback_refuses_newer_settings(self):
        archive = self.archive()
        with self.fail_other(newer=True):
            result = backups.restore_backup(archive, include_api_keys=True)
        self.assertEqual(self.injected_faults, 1, "expected destination fault was not triggered")
        self.assertFalse(result["ok"], result)
        self.assertTrue(result["may_be_partial"])
        self.assertIn(self.rel, result["rollback_conflicts"])
        self.assertEqual(self.read()["provider_key_demo"], "fixture-concurrent")

    def test_absent_settings_removed_on_failure(self):
        archive = self.archive()
        self.path.unlink()
        with self.fail_other():
            result = backups.restore_backup(archive, include_api_keys=True)
        self.assertEqual(self.injected_faults, 1, "expected destination fault was not triggered")
        self.assertFalse(result["ok"], result)
        self.assertFalse(result["may_be_partial"], result)
        self.assertFalse(self.path.exists())

    def test_exception_after_replace_recovers(self):
        archive = self.archive()
        replace = os.replace
        injected = False
        def operation(src, dst):
            nonlocal injected
            result = replace(src, dst)
            if Path(dst).resolve() == self.path.resolve() and not injected:
                injected = True
                raise OSError("fixture post-replace failure")
            return result
        with patch("os.replace", side_effect=operation):
            result = backups.restore_backup(archive, include_api_keys=True)
        self.assertTrue(injected, "post-replace fault was not triggered")
        self.assertFalse(result["ok"], result)
        self.assertFalse(result["may_be_partial"], result)
        self.assertEqual(self.read(), self.old)

    def test_failure_before_replace_leaves_original_bytes(self):
        archive = self.archive()
        old = self.path.read_bytes()
        replace = os.replace
        def operation(src, dst):
            if Path(dst).resolve() == self.path.resolve():
                self.injected_faults += 1
                raise OSError("fixture pre-replace failure")
            return replace(src, dst)
        with patch("os.replace", side_effect=operation):
            result = backups.restore_backup(archive, include_api_keys=True)
        self.assertEqual(self.injected_faults, 1, "pre-replace fault was not triggered")
        self.assertFalse(result["ok"], result)
        self.assertFalse(result["may_be_partial"], result)
        self.assertEqual(self.path.read_bytes(), old)

    def test_legacy_previous_credentials_rollback_protected(self):
        archive = self.archive()
        self.path.write_text(json.dumps(self.old), encoding="utf-8")
        with self.fail_other():
            result = backups.restore_backup(archive, include_api_keys=True)
        self.assertEqual(self.injected_faults, 1, "expected destination fault was not triggered")
        self.assertFalse(result["ok"], result)
        self.assertFalse(result["may_be_partial"], result)
        self.assertEqual(self.read(), self.old)
        self.assertNotIn(b"fixture-old", self.path.read_bytes())

    def test_concurrent_creation_not_overwritten(self):
        archive = self.archive()
        self.path.unlink()
        create = backups.create_backup
        def create_then_update(*args, **kwargs):
            result = create(*args, **kwargs)
            settings._write_config(self.old)
            return result
        with patch.object(backups, "create_backup", side_effect=create_then_update):
            result = backups.restore_backup(archive, include_api_keys=True)
        self.assertFalse(result["ok"], result)
        self.assertFalse(result["may_be_partial"], result)
        self.assertEqual(self.read(), self.old)

    def test_success_and_explicit_opt_in(self):
        archive = self.archive()
        self.assertTrue(backups.restore_backup(archive)["ok"])
        self.assertEqual(self.read(), self.old)
        result = backups.restore_backup(archive, include_api_keys=True)
        self.assertTrue(result["ok"], result)
        self.assertEqual(self.read(), self.new)
        self.assertNotIn(b"fixture-new", self.path.read_bytes())

    def test_ambiguous_json_rejected(self):
        archive = self.archive(b'{"provider_key_demo":"fixture-a","provider_key_demo":"fixture-b"}')
        result = backups.restore_backup(archive, include_api_keys=True)
        self.assertFalse(result["ok"], result)
        self.assertIsNone(result["pre_restore_backup"])
        self.assertEqual(self.read(), self.old)


if __name__ == "__main__":
    unittest.main()
