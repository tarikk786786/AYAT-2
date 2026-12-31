"""Real encryption, authenticated archive, rollback/format and limits regressions."""
import hashlib
import json
import os
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from core import archive_crypto as crypto, backup_manager as backups, oskey, secretstore, protected_profile


class EncryptedBackupTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.dest = self.root / "backups"
        self.profile = self.root / "config" / "ayat_personality.json"
        self.profile.parent.mkdir()
        self.profile.write_text('{"private":"fixture private information"}', encoding="utf-8")
        for target, name, value in (
            (backups, "BASE_DIR", self.root), (backups, "BACKUP_DIR", self.dest),
            (backups, "audit_event", lambda *_: None),
            (secretstore, "os_key", True), (oskey, "key", lambda: b"\x91" * 32),
        ):
            p = patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)

    def make_backup(self):
        result = backups.create_backup()
        self.assertTrue(result["ok"], result)
        return Path(result["path"])

    def test_default_archive_hides_manifest_profile_and_sqlite(self):
        db = self.root / "memory" / "life_context.db"
        db.parent.mkdir()
        with sqlite3.connect(db) as conn:
            conn.execute("CREATE TABLE fixture(v TEXT)")
            conn.execute("INSERT INTO fixture VALUES('fixture database secret')")
        conn.close()
        archive = self.make_backup()
        raw = archive.read_bytes()
        self.assertEqual(archive.suffix, crypto.SUFFIX)
        self.assertFalse(zipfile.is_zipfile(archive))
        for needle in (b"fixture private information", b"fixture database secret", b"manifest.json", b"ayat_personality.json"):
            self.assertNotIn(needle, raw)
        self.assertTrue(backups.validate_backup(archive)["authenticated"])
        with backups.open_backup(archive) as (zf, protected):
            self.assertTrue(protected)
            profile, encrypted = protected_profile.decode(zf.read("config/ayat_personality.json"))
            self.assertTrue(encrypted)
            self.assertEqual(profile["private"], "fixture private information")
            self.assertIn(b"fixture database secret", zf.read("memory/life_context.db"))
        self.profile.write_text('{"private":"modified"}')
        with sqlite3.connect(db) as conn:
            conn.execute("UPDATE fixture SET v='modified'")
        conn.close()
        restored = backups.restore_backup(archive)
        self.assertTrue(restored["ok"], restored)
        self.assertTrue(restored["authenticated"])
        self.assertEqual(protected_profile.read(self.profile)["private"], "fixture private information")
        with sqlite3.connect(db) as conn:
            self.assertEqual(conn.execute("SELECT v FROM fixture").fetchone()[0], "fixture database secret")
        conn.close()
        self.assertTrue(backups.validate_backup(restored["pre_restore_backup"])["authenticated"])

    def test_ciphertext_tag_nonce_and_header_tamper_never_restore(self):
        original = self.make_backup().read_bytes()
        size = int.from_bytes(original[len(crypto.MAGIC):len(crypto.MAGIC)+4], "big")
        payload_start = len(crypto.MAGIC) + 4 + size + 12
        self.profile.write_text('{"private":"must survive"}')
        for index in (0, len(crypto.MAGIC)+3, payload_start-1, payload_start+5, len(original)-1):
            with self.subTest(index=index):
                blob = bytearray(original)
                blob[index] ^= 1
                path = self.dest / f"bad-{index}.ayatbak"
                path.write_bytes(blob)
                self.assertFalse(backups.validate_backup(path)["ok"])
                self.assertFalse(backups.restore_backup(path)["ok"])
                self.assertIn("must survive", self.profile.read_text())
        self.assertEqual(len(backups.list_backups()), 1)

    def test_unavailable_key_fails_closed_without_new_archive(self):
        with patch.object(secretstore, "protect", side_effect=lambda value, name: value):
            self.assertFalse(backups.create_backup()["ok"])
        self.assertFalse(list(self.dest.iterdir()))
        archive = self.make_backup()
        before = self.profile.read_bytes()
        with patch.object(secretstore, "reveal", return_value=""):
            self.assertFalse(backups.validate_backup(archive)["ok"])
            self.assertFalse(backups.restore_backup(archive)["ok"])
        self.assertEqual(self.profile.read_bytes(), before)
        self.assertEqual(protected_profile.read(self.profile)["private"], "fixture private information")

    def test_legacy_requires_explicit_trusted_source_restore(self):
        path = self.root / "legacy.zip"
        old = b'{"private":"old fixture"}'
        rel = "config/ayat_personality.json"
        with zipfile.ZipFile(path, "w") as zf:
            zf.writestr(rel, old)
            zf.writestr("manifest.json", json.dumps({"files": {rel: hashlib.sha256(old).hexdigest()}}))
        validation = backups.validate_backup(path)
        self.assertTrue(validation["ok"], validation)
        self.assertFalse(validation["authenticated"])
        self.assertFalse(backups.restore_backup(path)["ok"])
        self.assertIn("fixture private information", self.profile.read_text())
        restored = backups.restore_backup(path, allow_legacy=True)
        self.assertTrue(restored["ok"], restored)
        self.assertFalse(restored["authenticated"])
        self.assertNotIn(b"old fixture", self.profile.read_bytes())
        self.assertEqual(protected_profile.read(self.profile), json.loads(old))
        path.rename(self.root / "legacy.ayatbak")
        self.assertFalse(backups.validate_backup(self.root / "legacy.ayatbak")["ok"])

    def test_authenticated_but_damaged_sqlite_preflight_prevents_partial_restore(self):
        archive = self.root / "damaged.ayatbak"
        entries = {"config/ayat_personality.json": b'{"private":"changed"}',
                   "memory/life_context.db": b"not a SQLite database"}
        with crypto.encrypted_writer(archive) as stream, zipfile.ZipFile(stream, "w") as zf:
            for name, value in entries.items():
                zf.writestr(name, value)
            zf.writestr("manifest.json", json.dumps({"files": {name: hashlib.sha256(value).hexdigest()
                                                           for name, value in entries.items()}}))
        result = backups.restore_backup(archive)
        self.assertFalse(result["ok"], result)
        self.assertFalse(result["may_be_partial"])
        self.assertIsNone(result["pre_restore_backup"])
        self.assertIn("fixture private information", self.profile.read_text())
        self.assertFalse((self.root / "memory" / "life_context.db").exists())

    def test_streams_large_archive_and_rejects_truncation(self):
        path = self.root / "large.ayatbak"
        data = os.urandom(5 * 1024 * 1024)
        with crypto.encrypted_writer(path) as sink:
            for offset in range(0, len(data), crypto.CHUNK):
                sink.write(data[offset:offset + crypto.CHUNK])
        with crypto.decrypted_archive(path) as stream:
            self.assertEqual(hashlib.sha256(stream.read()).digest(), hashlib.sha256(data).digest())
        path.write_bytes(path.read_bytes()[:-1])
        with self.assertRaises(ValueError):
            with crypto.decrypted_archive(path):
                self.fail("Unauthenticated plaintext exposed")

    def test_archive_size_limits_leave_no_published_files(self):
        with patch.object(backups, "_MAX_BYTES", 8):
            self.assertFalse(backups.create_backup()["ok"])
        with patch.object(crypto, "MAX_ARCHIVE", 8):
            self.assertFalse(backups.create_backup()["ok"])
        self.assertFalse(list(self.dest.iterdir()))

    def test_new_and_legacy_discovery_ignore_unrelated_files(self):
        path = self.make_backup()
        legacy = self.dest / "ayat-backup-0000.zip"
        legacy.touch()
        (self.dest / "manual.zip").touch()
        (self.dest / "ayat-backup-0000.tmp").touch()
        self.assertEqual(backups.managed_backup_paths(self.dest), [path, legacy])
        self.assertEqual([item["protected"] for item in backups.list_backups()], [True, False])


if __name__ == "__main__":
    unittest.main()
