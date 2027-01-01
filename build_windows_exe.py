"""
build_windows_exe.py — Reproducible, secret-free Windows production build for AYAT.

Builds dist/AYAT/AYAT.exe using PyInstaller (--onedir, --noconsole, icon=config/ayat.ico),
excluding dev/test tools and never bundling user secrets or personal memories.
"""
from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import os
import shutil
import site
import subprocess
import sys
import sysconfig
import tempfile
import zipfile
import stat
from pathlib import Path

ROOT = Path(__file__).resolve().parent
def _pyinstaller_command() -> list[str]:
    override = os.environ.get("AYAT_PYINSTALLER")
    if override:
        exe = Path(override)
        return [str(exe)] if exe.is_file() else []
    # Use the invoking environment, not an Antigravity-specific absolute path.
    if importlib.util.find_spec("PyInstaller") is not None:
        return [sys.executable, "-m", "PyInstaller"]
    legacy = ROOT / "evaluation" / ".venv" / "Scripts" / "pyinstaller.exe"
    return [str(legacy)] if legacy.is_file() else []

def _detect_base_sites() -> list[Path]:
    sites: list[Path] = []
    env_site = os.environ.get("AYAT_BUILD_SITE")
    if env_site:
        for part in env_site.split(os.pathsep):
            p = Path(part.strip())
            if part.strip() and p.exists() and p not in sites:
                sites.append(p)
    for cand in (sysconfig.get_path("purelib"), site.getusersitepackages()):
        if cand:
            p = Path(cand)
            if p.exists() and p not in sites:
                sites.append(p)
    return sites
BASE_SITES = _detect_base_sites()

DATA_DIRS = [
    ("gui", "gui"),
    ("core", "core"),
    ("dashboard", "dashboard"),
    ("providers", "providers"),
    ("actions", "actions"),
    ("plugins", "plugins"),
    ("locales", "locales"),
    ("agents", "agents"),
    ("models", "models"),
]

EXCLUDES = [
    "pytest",
    "deepeval",
    "ruff",
    "coverage",
    "matplotlib",
    "plotly",
    "tkinter.test",
]

HIDDEN_IMPORTS = [
    "uvicorn.logging",
    "uvicorn.loops.auto",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan.on",
    "fastapi",
    "starlette",
    "cryptography",
    "sounddevice",
    "psutil",
    "google.genai",
    "core.asterisk_bridge",
    "core.ntfy_notifier",
    "core.call_manager",
    "core.multi_brain",
    "core.continuous_discovery",
    "providers.tts_kokoro",
]


# Only public runtime source and assets from the selected commit enter the build.
# Never include the working copy's configuration, caches or ignored plugin files.
PUBLIC_FILES = ("extensions/world/earth.sha256", "main.py", "ui.py", "LICENSE", "config/__init__.py",
                "config/ayat.ico", "config/ayat_icon.png", "config/brain_hashes.json",
                "memory/__init__.py", "memory/config_manager.py", "memory/memory_manager.py")
PRIVATE_NAMES = frozenset({"api_keys.json", "long_term.json", "owner_voiceprint.json", "hey_ayat_template.npz",
                           "permissions.json", "audit_log.jsonl", "knowledge_index.db",
                           ".env", "credentials.json", "token.json"})


def snapshot_sources(root: Path, destination: Path) -> str:
    """Extract immutable committed runtime files, not a second Git checkout."""
    status = subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no"], cwd=root)
    if status.strip():
        raise ValueError("Commit tracked source changes before building a candidate")
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root).decode().strip()
    paths = [*PUBLIC_FILES, *(src for src, _ in DATA_DIRS)]
    # Resolve only tracked files; optional directories and assets can be absent.
    inventory = subprocess.check_output(["git", "ls-tree", "-r", "--name-only", "-z", commit, "--", *paths], cwd=root)
    tracked = [name.decode("utf-8") for name in inventory.split(b"\0") if name]
    if not all(name in tracked for name in ("main.py", "ui.py", "LICENSE", "config/brain_hashes.json", "config/ayat.ico")):
        raise ValueError("Required public runtime source, license or assets are missing")
    archive = subprocess.check_output(["git", "archive", "--format=zip", commit, "--", *tracked], cwd=root)
    extracted = set()
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        for entry in z.infolist():
            rel = Path(entry.filename)
            if (rel.is_absolute() or ".." in rel.parts or "\\" in entry.filename
                    or stat.S_ISLNK(entry.external_attr >> 16)):
                raise ValueError(f"Unsafe committed asset: {entry.filename}")
            if entry.is_dir():
                continue
            if (rel.as_posix() not in tracked or rel.name.casefold() in PRIVATE_NAMES
                    or rel.suffix.casefold() in {".db", ".sqlite", ".sqlite3", ".jsonl", ".pem", ".key", ".pyc"}):
                raise ValueError(f"Unexpected or private committed asset: {entry.filename}")
            target = destination / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(entry) as src, target.open("xb") as out:
                shutil.copyfileobj(src, out)
            extracted.add(rel.as_posix())
    if extracted != set(tracked):
        raise ValueError("Committed archive omitted runtime source or assets")
    return commit


def main() -> int:
    installer = _pyinstaller_command()
    if not installer:
        print("PyInstaller not found in this environment. Install it in the build venv.")
        return 1
    if sys.platform != "win32":
        print("BUILD_FAILED: Windows packaging must run on Windows")
        return 1
    try:
        with tempfile.TemporaryDirectory(prefix="ayat-build-source-") as tmp:
            source = Path(tmp)
            commit = snapshot_sources(ROOT, source)
            return build_candidate(installer, source, commit)
    except (OSError, ValueError, subprocess.CalledProcessError, zipfile.BadZipFile) as exc:
        print(f"BUILD_FAILED: {exc}")
        return 1


def build_candidate(installer: list[str], source: Path, commit: str) -> int:
    dist_dir = ROOT / "dist"
    build_dir = ROOT / "build"
    # Build in a fresh directory. Never remove or overwrite an installed copy,
    # including legacy runtime data that may live inside _internal.
    dist_dir.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix="ayat-candidate-", dir=dist_dir))
    (build_dir / stage.name).mkdir(parents=True, exist_ok=True)
    cmd = [
        *installer,
        "--noconfirm",
        "--clean",
        "--onedir",
        "--windowed",
        "--name", "AYAT",
        "--distpath", str(stage),
        "--workpath", str(build_dir / stage.name),
        "--specpath", str(build_dir / stage.name),
        "--icon", str(source / "config" / "ayat.ico"),
        "--paths", str(source),
    ]
    for s in BASE_SITES:
        cmd.extend(["--paths", str(s)])

    for src, dst in DATA_DIRS:
        p = source / src
        if p.exists():
            cmd.extend(["--add-data", f"{p};{dst}"])

    # Include only public icon and integrity metadata (never user config or secrets).
    for icon_name in ("ayat.ico", "ayat_icon.png", "brain_hashes.json"):
        ip = source / "config" / icon_name
        if ip.exists():
            cmd.extend(["--add-data", f"{ip};config"])

    # A separate explicit build step prepares this one asset. Never include
    # node_modules or a developer's other output in a release.
    if os.environ.get("AYAT_BUILD_EXPLORE") == "1":
        earth = ROOT / "extensions/world/build/earth.html"
        expected = (source / "extensions/world/earth.sha256").read_text().strip()
        payload = earth.read_bytes() if earth.is_file() and not earth.is_symlink() else b""
        if not payload or hashlib.sha256(payload).hexdigest() != expected:
            raise ValueError("Missing or unreviewed Earth bundle. Run npm ci and npm run build in extensions/world.")
        target = source / "extensions/world/build"
        target.mkdir(exist_ok=True)
        (target / "earth.html").write_bytes(payload)
        cmd.extend(["--add-data", f"{target / 'earth.html'};extensions/world/build"])
        for package in ("langgraph", "livekit.rtc", "PyQt6.QtWebEngineWidgets"):
            if importlib.util.find_spec(package) is None:
                raise RuntimeError(f"Missing Explore package: {package}")
            cmd.extend(["--collect-all", package])

    for mod in EXCLUDES:
        cmd.extend(["--exclude-module", mod])
    for mod in HIDDEN_IMPORTS:
        cmd.extend(["--hidden-import", mod])
    # Retain installed optional lightweight voices/connectors; do not install
    # models or packages implicitly during a build.
    for mod in ("miniaudio", "edge_tts", "mcp", "websockets", "truststore"):
        if importlib.util.find_spec(mod) is not None:
            cmd.extend(["--hidden-import", mod])

    cmd.extend(["--add-data", f"{source / 'main.py'};."])
    cmd.append(str(source / "main.py"))

    print("Building AYAT.exe...")
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join([str(source), *(str(s) for s in BASE_SITES)])
    env["PYTHONNOUSERSITE"] = "1"
    res = subprocess.run(cmd, cwd=str(source), env=env, check=False)
    if res.returncode != 0:
        return res.returncode

    # Ensure empty runtime folders exist beside AYAT.exe without any user secrets
    out_app = stage / "AYAT"
    if not (out_app / "AYAT.exe").is_file():
        print("BUILD_FAILED: PyInstaller did not produce AYAT.exe")
        return 1
    for sub in ("config", "memory", "logs", "exports", "backups"):
        (out_app / sub).mkdir(exist_ok=True)
    # Copy static dashboard & face_model.obj cleanly beside EXE for get_base_dir()
    for rel in ("dashboard/static", "core/face_model.obj", "core/prompt.txt"):
        src_p = source / rel
        dst_p = out_app / rel
        if src_p.is_dir():
            if not dst_p.exists():
                shutil.copytree(src_p, dst_p)
        elif src_p.is_file():
            dst_p.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_p, dst_p)

    shutil.copy2(source / "LICENSE", out_app / "LICENSE")
    installed = dist_dir / "AYAT"
    if not installed.exists():
        out_app.rename(installed)
        stage.rmdir()
        out_app = installed
    else:
        print(f"Existing installation preserved. Test candidate before migrating user data: {out_app}")
    exe_path = out_app / "AYAT.exe"
    total_bytes = sum(p.stat().st_size for p in out_app.rglob("*") if p.is_file())
    print(f"BUILD_OK: {exe_path} (launcher {exe_path.stat().st_size / 1048576:.2f} MB, total installed tree {total_bytes / 1048576:.2f} MB)")
    print("BUILD_RESULT_JSON=" + json.dumps({"path": str(exe_path), "launcher_bytes": exe_path.stat().st_size,
                                            "installed_bytes": total_bytes, "source_commit": commit,
                                            "launcher_sha256": hashlib.sha256(exe_path.read_bytes()).hexdigest()}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
