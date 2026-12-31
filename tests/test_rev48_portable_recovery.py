"""Real portable encryption and local voiceprint protection regressions."""
import base64
import contextlib
import hashlib
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import numpy as np

from core import archive_crypto as crypto, backup_manager as backups, oskey, secretstore, voice_guard as voice
from memory import memory_manager as memory
from tools import portable_recovery as cli

PASSWORD = "fixture unique portable passphrase"


class PortableRecoveryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "source"
        self.target = self.root / "target"
        self.source.mkdir()
        self.target.mkdir()
        for obj, attr, value in (
            (backups, "BASE_DIR", self.source), (backups, "BACKUP_DIR", self.root / "backups"),
            (backups, "audit_event", lambda *_: None), (memory, "MEMORY_PATH", self.source / "memory/long_term.json"),
            (secretstore, "os_key", True), (oskey, "key", lambda: b"\x91"*32),
            (secretstore, "_ids", lambda: ("fixture-source",)),
        ):
            p = patch.object(obj, attr, value)
            p.start()
            self.addCleanup(p.stop)

    def test_portable_memory_rewraps_under_distinct_protection_context(self):
        memory.remember("portable fact", "private recovery fixture")
        old = memory.MEMORY_PATH.read_bytes()
        cfg = self.source / "config"
        cfg.mkdir()
        for name in ("api_keys.json", "permissions.json", "owner_voiceprint.json", "mcp_registry.json"):
            (cfg / name).write_text('{"fixture":"excluded secret"}')
        result = backups.create_backup("portable", passphrase=PASSWORD)
        self.assertTrue(result["ok"], result)
        path = Path(result["path"])
        self.assertEqual(path.suffix, crypto.PORTABLE_SUFFIX)
        self.assertNotIn(b"private recovery fixture", path.read_bytes())
        self.assertEqual(result["files"], ["memory/long_term.json"])
        self.assertEqual(backups.list_backups(), [])
        self.assertFalse(backups.validate_backup(path)["ok"])
        with patch.object(backups, "BASE_DIR", self.target), patch.object(memory, "MEMORY_PATH", self.target / "memory/long_term.json"), patch.object(secretstore, "_ids", return_value=("fixture-target",)), patch.object(oskey, "key", return_value=b"\x92"*32):
            with self.assertRaises(RuntimeError):
                memory.prepare_memory_restore(old)
            self.assertTrue(backups.validate_backup(path, passphrase=PASSWORD)["ok"])
            recovery = backups.restore_backup(path, passphrase=PASSWORD)
            self.assertTrue(recovery["ok"], recovery)
            new = memory.MEMORY_PATH.read_bytes()
            self.assertNotIn(b"private recovery fixture", new)
            self.assertNotEqual(new, old)
            self.assertEqual(memory.load_memory()["notes"]["portable fact"]["value"], "private recovery fixture")
            self.assertFalse((self.target / "config/api_keys.json").exists())

    def test_wrong_password_and_modified_header_never_write(self):
        memory.remember("source", "fixture")
        archive = Path(backups.create_backup(passphrase=PASSWORD)["path"])
        before = memory.MEMORY_PATH.read_bytes()
        self.assertFalse(backups.restore_backup(archive, passphrase="different fixture phrase")["ok"])
        raw = bytearray(archive.read_bytes())
        raw[len(crypto.PORTABLE_MAGIC)] ^= 1
        archive.write_bytes(raw)
        self.assertFalse(backups.restore_backup(archive, passphrase=PASSWORD)["ok"])
        self.assertEqual(memory.MEMORY_PATH.read_bytes(), before)

    def test_portable_never_accepts_credentials_and_nonportable_archive(self):
        self.assertFalse(backups.create_backup(include_api_keys=True, passphrase=PASSWORD)["ok"])
        self.assertFalse(backups.create_backup(passphrase="short")["ok"])
        archive = Path(backups.create_backup()["path"])
        self.assertFalse(backups.validate_backup(archive, passphrase=PASSWORD)["ok"])
        crafted = self.root / "crafted.ayatportable"
        rel, raw = "config/api_keys.json", b'{"secret":"fixture"}'
        with crypto.encrypted_writer(crafted, passphrase=PASSWORD) as stream, zipfile.ZipFile(stream, "w") as zf:
            zf.writestr(rel, raw)
            zf.writestr("manifest.json", json.dumps({"files": {rel: hashlib.sha256(raw).hexdigest()}}))
        self.assertFalse(backups.validate_backup(crafted, passphrase=PASSWORD)["ok"])
        self.assertFalse(backups.restore_backup(crafted, passphrase=PASSWORD)["ok"])

    def test_cli_confirmation_and_passphrase_not_printed(self):
        with patch.object(cli, "_secret", side_effect=[PASSWORD, "different"]), patch.object(backups, "create_backup") as create, contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main(["create"]), 1)
            create.assert_not_called()
            self.assertNotIn(PASSWORD, out.getvalue())
        with patch.object(cli, "_secret", return_value=PASSWORD), patch.object(backups, "validate_backup", return_value={"ok": True}), patch.object(backups, "restore_backup") as restore, patch("builtins.input", return_value="no"), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["restore", "fixture.ayatportable"]), 1)
            restore.assert_not_called()


class VoiceprintProtectionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.file = Path(temp.name) / "owner_voiceprint.json"
        for obj, name, value in ((voice, "VOICEPRINT_FILE", self.file), (voice, "audit_event", lambda *_: None),
                                 (secretstore, "os_key", True), (oskey, "key", lambda: b"\x91"*32)):
            p = patch.object(obj, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.pcm = np.sin(np.arange(16000, dtype=np.float32) * 0.07)

    def test_enrollment_encrypted_and_tampering_fails_closed(self):
        self.assertFalse(voice.enroll_owner_voiceprint(self.pcm)["ok"])
        self.assertTrue(voice.enroll_owner_voiceprint(self.pcm, consent=True)["ok"])
        self.assertTrue(voice.verify_owner_voiceprint(self.pcm)["verified"])
        raw = json.loads(self.file.read_bytes())
        self.assertNotIn("vector", raw)
        prefix, encoded = raw["payload"].split(":", 1)
        data = bytearray(base64.b64decode(encoded))
        data[-1] ^= 1
        raw["payload"] = prefix + ":" + base64.b64encode(data).decode("ascii")
        self.file.write_text(json.dumps(raw))
        before = self.file.read_bytes()
        self.assertFalse(voice.verify_owner_voiceprint(self.pcm)["verified"])
        self.assertFalse(voice.enroll_owner_voiceprint(self.pcm, consent=True)["ok"])
        self.assertEqual(self.file.read_bytes(), before)

    def test_migration_and_failed_encryption_preserve_original(self):
        raw = json.dumps({"enrolled": True, "vector": [1.0] + [0.0]*31})
        self.file.write_text(raw)
        with patch.object(secretstore, "protect", side_effect=lambda value, name: value):
            self.assertFalse(voice.verify_owner_voiceprint(self.pcm)["verified"])
        self.assertEqual(self.file.read_text(), raw)
        voice.verify_owner_voiceprint(self.pcm)
        self.assertEqual(json.loads(self.file.read_bytes())["format"], "AYAT_VOICEPRINT_PROTECTED_1")

    def test_silence_nonfinite_and_invalid_rate_never_enroll(self):
        for pcm, rate in ((np.zeros(16000), 16000), (np.full(16000, np.nan), 16000), (self.pcm, 0)):
            self.assertFalse(voice.enroll_owner_voiceprint(pcm, sample_rate=rate, consent=True)["ok"])
        self.assertFalse(self.file.exists())


if __name__ == "__main__":
    unittest.main()
