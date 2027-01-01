"""Regression tests for preflight and conflict-aware ordinary JSON recovery."""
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


class OrdinaryRecoveryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.first = self.root / "memory/memory.json"
        self.second = self.root / "memory/routines.json"
        self.first.parent.mkdir()
        self.first.write_bytes(b'{"current":"first"}')
        self.second.write_bytes(b'{"current":"second"}')
        for obj, name, val in (
            (backups, "BASE_DIR", self.root), (backups, "BACKUP_DIR", self.root / "backups"),
            (backups, "audit_event", lambda *_: None), (secretstore, "os_key", True),
            (oskey, "key", lambda: b"\x91" * 32),
        ):
            p = patch.object(obj, name, val)
            p.start()
            self.addCleanup(p.stop)

    def make_archive(self, entries=None):
        if entries is None:
            entries = {"memory/memory.json": b'{"archive":"first"}',
                       "memory/routines.json": b'{"archive":"second"}'}
        path = self.root / f"fixture-{uuid.uuid4().hex}.ayatbak"
        with crypto.encrypted_writer(path) as stream, zipfile.ZipFile(stream, "w") as zf:
            for name, raw in entries.items():
                zf.writestr(name, raw)
            zf.writestr("manifest.json", json.dumps({"files": {
                name: hashlib.sha256(raw).hexdigest() for name, raw in entries.items()}}))
        return path

    def test_invalid_json_preflight_before_any_mutation(self):
        for bad in (b'{"truncated":', b'{"a":1,"a":2}', b'{"a":NaN}', b'{"a":1e999}', b'42'):
            with self.subTest(bad=bad):
                self.first.write_bytes(b'{"current":"first"}')
                self.second.write_bytes(b'{"current":"second"}')
                archive = self.make_archive({"memory/memory.json": b'{"archive":"first"}',
                                             "memory/routines.json": bad})
                result = backups.restore_backup(archive)
                self.assertFalse(result["ok"], result)
                self.assertFalse(result["may_be_partial"])
                self.assertIsNone(result["pre_restore_backup"])
                self.assertEqual(self.first.read_bytes(), b'{"current":"first"}')
                self.assertEqual(self.second.read_bytes(), b'{"current":"second"}')

    def test_later_json_failure_compensates_earlier_success(self):
        archive = self.make_archive()
        replace = os.replace
        def fail_second(src, dst):
            if Path(dst).resolve() == self.second.resolve():
                raise OSError("fixture second replacement failure")
            return replace(src, dst)
        with patch("os.replace", side_effect=fail_second):
            result = backups.restore_backup(archive)
        self.assertFalse(result["ok"], result)
        self.assertIn("memory/memory.json", result["rolled_back"])
        self.assertFalse(result["may_be_partial"])
        self.assertEqual(self.first.read_bytes(), b'{"current":"first"}')
        self.assertEqual(self.second.read_bytes(), b'{"current":"second"}')
        self.assertTrue(backups.validate_backup(result["pre_restore_backup"])["ok"])

    def test_post_snapshot_change_is_not_overwritten(self):
        archive = self.make_archive()
        create = backups.create_backup
        def update_after_snapshot(*args, **kwargs):
            result = create(*args, **kwargs)
            if args and args[0] == "pre-restore":
                self.second.write_bytes(b'{"concurrent":"newer"}')
            return result
        with patch.object(backups, "create_backup", side_effect=update_after_snapshot):
            result = backups.restore_backup(archive)
        self.assertFalse(result["ok"], result)
        self.assertFalse(result["may_be_partial"])
        self.assertEqual(self.first.read_bytes(), b'{"current":"first"}')
        self.assertEqual(self.second.read_bytes(), b'{"concurrent":"newer"}')

    def test_rollback_does_not_overwrite_newer_ordinary_data(self):
        archive = self.make_archive()
        replace = os.replace
        def fail_after_update(src, dst):
            if Path(dst).resolve() == self.second.resolve():
                self.first.write_bytes(b'{"concurrent":"newer"}')
                raise OSError("fixture failure")
            return replace(src, dst)
        with patch("os.replace", side_effect=fail_after_update):
            result = backups.restore_backup(archive)
        self.assertFalse(result["ok"], result)
        self.assertTrue(result["may_be_partial"])
        self.assertIn("memory/memory.json", result["rollback_conflicts"])
        self.assertEqual(self.first.read_bytes(), b'{"concurrent":"newer"}')

    def test_exception_after_replace_compensates_both_files(self):
        archive = self.make_archive()
        replace = os.replace
        injected = False

        def replace_then_fail(src, dst):
            nonlocal injected
            result = replace(src, dst)
            if Path(dst).resolve() == self.second.resolve() and not injected:
                injected = True
                raise OSError("fixture post-replace exception")
            return result

        with patch("os.replace", side_effect=replace_then_fail):
            result = backups.restore_backup(archive)
        self.assertFalse(result["ok"], result)
        self.assertFalse(result["may_be_partial"])
        self.assertEqual(set(result["rolled_back"]), {"memory/memory.json", "memory/routines.json"})
        self.assertEqual(self.first.read_bytes(), b'{"current":"first"}')
        self.assertEqual(self.second.read_bytes(), b'{"current":"second"}')

    def test_redirected_destination_within_base_is_refused(self):
        archive = self.make_archive()
        executable = self.root / "main.py"
        executable.write_bytes(b"fixture executable source")
        resolve = backups.safe_resolve_path

        def redirected(base, rel):
            return executable.resolve() if rel == "memory/routines.json" else resolve(base, rel)

        with patch.object(backups, "safe_resolve_path", side_effect=redirected):
            result = backups.restore_backup(archive)
            self.assertFalse(backups.create_backup()["ok"])
        self.assertFalse(result["ok"], result)
        self.assertIsNone(result["pre_restore_backup"])
        self.assertEqual(executable.read_bytes(), b"fixture executable source")
        self.assertEqual(self.first.read_bytes(), b'{"current":"first"}')

    def test_oversized_ordinary_json_rejected_before_restore(self):
        archive = self.make_archive()
        with patch.object(backups, "_MAX_ORDINARY_JSON", 8):
            result = backups.restore_backup(archive)
        self.assertFalse(result["ok"])
        self.assertIsNone(result["pre_restore_backup"])
        self.assertEqual(self.first.read_bytes(), b'{"current":"first"}')

    def test_duplicate_manifest_keys_rejected(self):
        archive = self.root / "duplicates.ayatbak"
        rel = "memory/memory.json"
        raw = b'{"archive":"first"}'
        entry = json.dumps({rel: hashlib.sha256(raw).hexdigest()})
        with crypto.encrypted_writer(archive) as stream, zipfile.ZipFile(stream, "w") as zf:
            zf.writestr(rel, raw)
            zf.writestr("manifest.json", '{"files":{},"files":' + entry + '}')
        self.assertFalse(backups.validate_backup(archive)["ok"])
        self.assertFalse(backups.restore_backup(archive)["ok"])
        self.assertEqual(self.first.read_bytes(), b'{"current":"first"}')

    def test_valid_recovery_still_restores_object_and_array(self):
        archive = self.make_archive({"memory/memory.json": b'{"archive":"first"}',
                                     "memory/routines.json": b'[{"routine":"fixture"}]'})
        result = backups.restore_backup(archive)
        self.assertTrue(result["ok"], result)
        self.assertEqual(self.first.read_bytes(), b'{"archive":"first"}')
        self.assertEqual(self.second.read_bytes(), b'[{"routine":"fixture"}]')

    def test_newly_created_file_removed_after_failure(self):
        archive = self.make_archive()
        self.first.unlink()
        replace = os.replace
        def fail_second(src, dst):
            if Path(dst).resolve() == self.second.resolve():
                raise OSError("fixture failure")
            return replace(src, dst)
        with patch("os.replace", side_effect=fail_second):
            result = backups.restore_backup(archive)
        self.assertFalse(result["ok"], result)
        self.assertFalse(result["may_be_partial"])
        self.assertFalse(self.first.exists())
        self.assertIn("memory/memory.json", result["rolled_back"])


if __name__ == "__main__":
    unittest.main()
