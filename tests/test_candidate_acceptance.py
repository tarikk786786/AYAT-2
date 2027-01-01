import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.candidate_acceptance import inspect_candidate
from build_windows_exe import _pyinstaller_command


class CandidateInspectionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.exe = self.root / "AYAT.exe"
        self.exe.write_bytes(b"MZtest fixture")
        payload = self.root / "_internal"
        paths = ("main.py", "core/gemini.py", "core/llm_client.py", "core/tasks/brain.py",
                 "core/tasks/engine.py", "providers/engine_pipeline.py",
                 "core/tasks/effects.py", "core/tasks/store.py", "core/tasks/research.py",
                 "core/tasks/tools.py", "core/brain_manifest.py", "core/security_hub.py")
        hashes = {}
        for rel in paths:
            p = payload / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"pass\r\n")
            hashes[rel] = hashlib.sha256(b"pass\n").hexdigest()
        manifest = payload / "config" / "brain_hashes.json"
        manifest.parent.mkdir()
        manifest.write_text(json.dumps({"hashes": hashes}), encoding="utf-8")

    def test_clean_candidate(self):
        result = inspect_candidate(self.exe)
        self.assertTrue(result["ok"])
        self.assertEqual(len(result["protected"]), 12)
        self.assertGreater(result["installed_bytes"], result["launcher_bytes"])

    def test_tampered_candidate_and_private_file(self):
        (self.root / "_internal" / "main.py").write_text("changed", encoding="utf-8")
        config = self.root / "config"
        config.mkdir()
        (config / "api_keys.json").write_text("{}", encoding="utf-8")
        result = inspect_candidate(self.exe)
        self.assertFalse(result["ok"])
        self.assertFalse(result["protected"]["main.py"])
        self.assertEqual(result["known_private_files"], [str(Path("config/api_keys.json"))])

    def test_candidate_rejects_private_wake_enrollment(self):
        folder = self.root / "_internal" / "models"
        folder.mkdir()
        (folder / "hey_ayat_template.npz").write_bytes(b"fixture")
        result = inspect_candidate(self.exe)
        self.assertFalse(result["ok"])
        self.assertIn(str(Path("_internal/models/hey_ayat_template.npz")), result["known_private_files"])


    def test_incomplete_candidate_manifest_is_rejected(self):
        manifest = self.root / "_internal" / "config" / "brain_hashes.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        del data["hashes"]["core/tasks/effects.py"]
        manifest.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(ValueError):
            inspect_candidate(self.exe)

    def test_new_guard_source_tampering_blocks_candidate(self):
        (self.root / "_internal" / "core/tasks/effects.py").write_bytes(b"tampered")
        result = inspect_candidate(self.exe)
        self.assertFalse(result["ok"])
        self.assertFalse(result["protected"]["core/tasks/effects.py"])

    def test_rewritten_payload_and_manifest_cannot_replace_trusted_hashes(self):
        import shutil
        trusted = self.root / "trusted" / "config" / "brain_hashes.json"
        trusted.parent.mkdir(parents=True)
        manifest = self.root / "_internal" / "config" / "brain_hashes.json"
        shutil.copy2(manifest, trusted)
        changed = b"changed source"
        (self.root / "_internal" / "main.py").write_bytes(changed)
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["hashes"]["main.py"] = hashlib.sha256(changed).hexdigest()
        manifest.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "trusted source inventory"):
            inspect_candidate(self.exe, trusted)

    def test_smoke_never_changes_clean_candidate(self):
        from tools.candidate_acceptance import smoke_candidate_copy
        def fake_smoke(exe):
            self.assertNotEqual(exe, self.exe)
            self.assertEqual(exe.read_bytes(), self.exe.read_bytes())
            (exe.parent / "credentials.json").write_text("fixture", encoding="utf-8")
            return {"ok": True}
        with patch("tools.candidate_acceptance.smoke_window", side_effect=fake_smoke):
            self.assertTrue(smoke_candidate_copy(self.exe)["ok"])
        self.assertFalse((self.root / "credentials.json").exists())
        self.assertTrue(inspect_candidate(self.exe)["ok"])

    def test_pyinstaller_uses_invoking_python(self):
        with patch.dict("os.environ", {"AYAT_PYINSTALLER": ""}), patch("importlib.util.find_spec", return_value=True):
            import sys
            self.assertEqual(_pyinstaller_command(), [sys.executable, "-m", "PyInstaller"])



class CommittedBuildSourceTests(unittest.TestCase):
    def setUp(self):
        import subprocess
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "repo"
        self.root.mkdir()
        self.snapshot = Path(self.temp.name) / "snapshot"
        self.snapshot.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        for name in ("main.py", "ui.py", "LICENSE", "config/brain_hashes.json",
                     "config/ayat.ico", "core/prompt.txt", "plugins/approved.py"):
            self.write(name, "committed public fixture")
        self.write(".gitignore", "*.db\n.env\nplugins/local.py\nconfig/api_keys.json\n")
        self.commit()

    def write(self, name, value):
        p = self.root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(value, encoding="utf-8")

    def commit(self):
        import subprocess
        subprocess.run(["git", "add", "."], cwd=self.root, check=True)
        subprocess.run(["git", "-c", "user.email=fixture@example.test", "-c", "user.name=Fixture",
                        "commit", "-qm", "fixture"], cwd=self.root, check=True)

    def test_archive_excludes_ignored_and_untracked_runtime_data(self):
        from build_windows_exe import snapshot_sources
        for name in ("config/api_keys.json", "core/local.db", "plugins/local.py", "plugins/untracked.py", "core/.env"):
            self.write(name, "private fixture")
        commit = snapshot_sources(self.root, self.snapshot)
        self.assertEqual(len(commit), 40)
        self.assertEqual((self.snapshot / "plugins/approved.py").read_text(), "committed public fixture")
        self.assertEqual(sorted(p.relative_to(self.snapshot).as_posix() for p in self.snapshot.rglob("*") if p.is_file()),
                         ["LICENSE", "config/ayat.ico", "config/brain_hashes.json", "core/prompt.txt", "main.py", "plugins/approved.py", "ui.py"])

    def test_dirty_tracked_source_fails_closed(self):
        from build_windows_exe import snapshot_sources
        self.write("main.py", "local unsaved source")
        with self.assertRaisesRegex(ValueError, "Commit tracked"):
            snapshot_sources(self.root, self.snapshot)

    def test_committed_private_runtime_file_fails_closed(self):
        from build_windows_exe import snapshot_sources
        self.write("core/credentials.json", "fixture private")
        self.commit()
        with self.assertRaisesRegex(ValueError, "private committed asset"):
            snapshot_sources(self.root, self.snapshot)

    def test_committed_wake_template_fails_closed(self):
        from build_windows_exe import snapshot_sources
        self.write("models/hey_ayat_template.npz", "private enrollment fixture")
        self.commit()
        with self.assertRaisesRegex(ValueError, "private committed asset"):
            snapshot_sources(self.root, self.snapshot)


if __name__ == "__main__":
    unittest.main()
