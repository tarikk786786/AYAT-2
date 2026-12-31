"""Integrity manifests must never report success on incomplete/untrusted data."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core import security_hub as security


PATHS = (
    "main.py", "core/gemini.py", "core/llm_client.py", "core/tasks/brain.py",
    "core/tasks/engine.py", "providers/engine_pipeline.py",
    "core/tasks/effects.py", "core/tasks/store.py", "core/tasks/research.py",
    "core/tasks/tools.py", "core/brain_manifest.py", "core/security_hub.py",
)


class BrainManifestTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.manifest = self.root / "config" / "brain_hashes.json"
        self.manifest.parent.mkdir()
        self.hashes = {}
        for rel in PATHS:
            p = self.root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"pass\r\n")
            self.hashes[rel] = hashlib.sha256(b"pass\n").hexdigest()
        for key, value in (("BASE_DIR", self.root), ("BRAIN_HASH_FILE", self.manifest)):
            p = patch.object(security, key, value)
            p.start()
            self.addCleanup(p.stop)
        self.write(self.hashes)

    def write(self, hashes):
        self.manifest.write_text(json.dumps({"hashes": hashes}), encoding="utf-8")

    def test_complete_inventory_and_lf_normalization(self):
        result = security.verify_brain_integrity()
        self.assertTrue(result["ok"], result)
        self.assertEqual(set(result["files"]), set(PATHS))

    def test_empty_and_incomplete_inventory_cannot_pass(self):
        for bad in ({}, {k:v for k,v in self.hashes.items() if k != "core/tasks/effects.py"}):
            with self.subTest(bad=bool(bad)):
                self.write(bad)
                self.assertFalse(security.verify_brain_integrity()["ok"])

    def test_wrong_type_never_raises_or_passes(self):
        for bad in ([], None, "invalid", 42):
            with self.subTest(bad=bad):
                self.write(bad)
                self.assertFalse(security.verify_brain_integrity()["ok"])

    def test_duplicate_json_keys_rejected(self):
        self.manifest.write_text('{"hashes": {}, "hashes": '+json.dumps(self.hashes)+'}', encoding="utf-8")
        self.assertFalse(security.verify_brain_integrity()["ok"])

    def test_unexpected_path_rejected_before_read(self):
        self.write({**self.hashes, "../unrelated-fixture": "0"*64})
        result = security.verify_brain_integrity()
        self.assertFalse(result["ok"])
        self.assertEqual(result["files"], {})

    def test_changed_and_missing_sources_never_pass(self):
        (self.root / "core/tasks/effects.py").write_bytes(b"changed")
        (self.root / "main.py").unlink()
        result = security.verify_brain_integrity()
        self.assertFalse(result["ok"])
        self.assertEqual(result["files"]["main.py"]["status"], "missing")
        self.assertEqual(result["files"]["core/tasks/effects.py"]["status"], "modified")

    def test_symlinked_source_rejected_even_if_bytes_match(self):
        source = self.root / "main.py"
        other = self.root / "fixture.py"
        other.write_bytes(source.read_bytes())
        source.unlink()
        try:
            source.symlink_to(other)
        except OSError as exc:
            self.skipTest(f"Symlink creation unavailable: {exc}")
        self.assertFalse(security.verify_brain_integrity()["ok"])

    def test_invalid_digest_rejected_before_source_checks(self):
        self.write({**self.hashes, "main.py": "not-a-digest"})
        result = security.verify_brain_integrity()
        self.assertFalse(result["ok"])
        self.assertEqual(result["files"], {})

    def test_oversized_manifest_fails_closed(self):
        self.manifest.write_bytes(b" " * (128 * 1024 + 1))
        self.assertFalse(security.verify_brain_integrity()["ok"])

    def test_explicit_complete_refresh_keeps_every_entry(self):
        (self.root / "main.py").write_bytes(b"reviewed fixture modification")
        self.assertFalse(security.verify_brain_integrity()["ok"])
        updated = security.refresh_brain_hashes()
        self.assertEqual(set(updated), set(PATHS))
        self.assertTrue(security.verify_brain_integrity()["ok"])

    def test_refresh_does_not_silently_remove_missing_source(self):
        before = self.manifest.read_bytes()
        (self.root / "main.py").unlink()
        with self.assertRaises((OSError, ValueError)):
            security.refresh_brain_hashes()
        self.assertEqual(self.manifest.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
