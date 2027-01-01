"""Windows release contracts; OS and subprocess fixtures never modify the owner PC."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import runpy
import socket
import sqlite3
import subprocess
import sys
from types import SimpleNamespace as NS
from unittest.mock import Mock

import pytest

import build_windows_exe as builder
from core import installed_apps, paths, resource_governor as governor, runtime_pins as pins
from core import system_diagnostics as diag
from tools import candidate_acceptance as candidate


@pytest.fixture
def build_tree(tmp_path, monkeypatch):
    root = tmp_path / "clean-source"
    root.mkdir()
    for rel in ("main.py", "LICENSE", "config/ayat.ico", "config/ayat_icon.png", "config/brain_hashes.json",
                "config/api_keys.json", "core/face_model.obj", "core/prompt.txt",
                "dashboard/static/index.html", "gui/demo.py"):
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("fixture", encoding="utf-8")
    monkeypatch.setattr(builder, "ROOT", root)
    monkeypatch.setattr(builder, "_pyinstaller_command", lambda: ["fake-pyinstaller"])
    monkeypatch.setattr(builder, "BASE_SITES", [root / "test-site"])
    monkeypatch.setattr(builder.importlib.util, "find_spec", lambda module: object() if module == "miniaudio" else None)
    return root


@pytest.mark.parametrize("existing", [False, True])
def test_build_candidate_isolation(build_tree, monkeypatch, capsys, existing):
    root = build_tree
    installed = root / "dist" / "AYAT"
    if existing:
        installed.mkdir(parents=True)
        (installed / "AYAT.exe").write_bytes(b"old")
        (installed / "owner-data.txt").write_text("preserve", encoding="utf-8")

    def run(cmd, *, cwd, env, check):
        assert cwd == str(root) and not check
        assert cmd[0] == "fake-pyinstaller"
        assert {"--clean", "--onedir", "--windowed"} <= set(cmd)
        assert env["PYTHONPATH"].split(os.pathsep) == [str(root), str(root / "test-site")]
        assert str(root / "config" / "api_keys.json") not in " ".join(cmd)
        assert f"{root / 'config' / 'brain_hashes.json'};config" in cmd
        assert f"{root / 'gui'};gui" in cmd
        assert "miniaudio" in cmd and "edge_tts" not in cmd
        folder = Path(cmd[cmd.index("--distpath") + 1]) / "AYAT"
        folder.mkdir()
        (folder / "AYAT.exe").write_bytes(b"MZcandidate")
        if existing:
            (folder / "dashboard/static").mkdir(parents=True)
            (folder / "dashboard/static/index.html").write_text("already bundled", encoding="utf-8")
        return NS(returncode=0)

    monkeypatch.setattr(builder.subprocess, "run", run)
    assert builder.build_candidate(["fake-pyinstaller"], root, "fixture-commit") == 0
    result = json.loads(capsys.readouterr().out.split("BUILD_RESULT_JSON=")[1])
    exe = Path(result["path"])
    assert exe.read_bytes() == b"MZcandidate"
    assert result["launcher_bytes"] == exe.stat().st_size
    assert result["installed_bytes"] == sum(f.stat().st_size for f in exe.parent.rglob("*") if f.is_file())
    assert all((exe.parent / x).is_dir() for x in ("config", "memory", "logs", "exports", "backups"))
    assert (exe.parent / "core/prompt.txt").read_text() == "fixture"
    if existing:
        assert exe.parent != installed and (installed / "owner-data.txt").read_text() == "preserve"
        assert (installed / "AYAT.exe").read_bytes() == b"old"
        assert (exe.parent / "dashboard/static/index.html").read_text() == "already bundled"
    else:
        assert exe.parent == installed
        assert (installed / "dashboard/static/index.html").read_text() == "fixture"


@pytest.mark.parametrize("rc,expected", [(5, 5), (0, 1)])
def test_builder_missing_output_is_handled(build_tree, monkeypatch, capsys, rc, expected):
    monkeypatch.setattr(builder, "BASE_SITES", [])
    monkeypatch.setattr(builder.subprocess, "run", lambda *a, **kw: NS(returncode=rc))
    assert builder.build_candidate(["fake-pyinstaller"], build_tree, "fixture-commit") == expected
    assert "BUILD_OK" not in capsys.readouterr().out
    assert not (build_tree / "dist/AYAT").exists()


def test_builder_resolution_and_sites(tmp_path, monkeypatch):
    override = tmp_path / "PyInstaller.exe"
    monkeypatch.setenv("AYAT_PYINSTALLER", str(override))
    assert builder._pyinstaller_command() == []
    override.write_bytes(b"fixture")
    assert builder._pyinstaller_command() == [str(override)]
    monkeypatch.delenv("AYAT_PYINSTALLER")
    monkeypatch.setattr(builder.importlib.util, "find_spec", lambda _: None)
    monkeypatch.setattr(builder, "ROOT", tmp_path)
    assert builder._pyinstaller_command() == []
    legacy = tmp_path / "evaluation/.venv/Scripts/pyinstaller.exe"
    legacy.parent.mkdir(parents=True)
    legacy.write_bytes(b"fixture")
    assert builder._pyinstaller_command() == [str(legacy)]
    site1, site2 = tmp_path / "site1", tmp_path / "site2"
    site1.mkdir(); site2.mkdir()
    monkeypatch.setenv("AYAT_BUILD_SITE", os.pathsep.join([str(site1), "", str(site1), str(tmp_path/"missing")]))
    monkeypatch.setattr(builder.sysconfig, "get_path", lambda _: str(site2))
    monkeypatch.setattr(builder.site, "getusersitepackages", lambda: str(site1))
    assert builder._detect_base_sites() == [site1, site2]
    monkeypatch.setattr(builder.site, "getusersitepackages", lambda: None)
    assert builder._detect_base_sites() == [site1, site2]


def test_builder_cli_no_installer(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("AYAT_PYINSTALLER", str(tmp_path / "missing"))
    with pytest.raises(SystemExit) as exc:
        runpy.run_path(builder.__file__, run_name="__main__")
    assert exc.value.code == 1
    assert "PyInstaller not found" in capsys.readouterr().out


def test_windows_catalog_keeps_valid_entries_after_invalid_rows(tmp_path, monkeypatch):
    desktop = tmp_path / "Desktop"
    desktop.mkdir()
    shortcut = desktop / "Hand Installed.lnk"
    shortcut.touch()
    monkeypatch.setattr(installed_apps, "_windows_folder", lambda csidl: str(desktop) if csidl == 0x10 else "")
    rows = [None, {"Name":"Calculator","AppID":"Microsoft.WindowsCalculator_abcdefgh"},
            {"Name":"Web", "AppID":"HTTPS://example.invalid/"}, {"Name":"Missing"},
            {"Name":"Other", "AppID":"Vendor.Other"}]
    query = Mock(return_value=NS(returncode=0, stdout=b"\xef\xbb\xbf"+json.dumps(rows).encode()))
    monkeypatch.setattr(installed_apps.subprocess, "run", query)
    apps = installed_apps._read_windows()
    assert [a.name for a in apps] == ["Calculator", "Other", "Hand Installed"]
    assert apps[-1].launch == str(shortcut)
    assert query.call_args.kwargs["timeout"] == 15
    assert "-NonInteractive" in query.call_args.args[0]
    query.return_value = NS(returncode=0, stdout=json.dumps(rows[-1]).encode())
    assert [a.name for a in installed_apps._read_windows()] == ["Other", "Hand Installed"]


@pytest.mark.parametrize("failure", ["timeout", "exit", "bad-json", "null"])
def test_windows_catalog_fallback_to_shortcuts(tmp_path, monkeypatch, failure):
    (tmp_path / "Safe.lnk").touch()
    monkeypatch.setattr(installed_apps, "_windows_folder", lambda csidl: str(tmp_path) if csidl == 0x19 else "")
    run = Mock()
    if failure == "timeout":
        run.side_effect = subprocess.TimeoutExpired("powershell", 15)
    else:
        run.return_value = NS(returncode=1 if failure == "exit" else 0,
                              stdout=b'{"Name":"Wrong","AppID":"Wrong"}' if failure=="exit" else b"bad[" if failure=="bad-json" else b"null")
    monkeypatch.setattr(installed_apps.subprocess, "run", run)
    assert [a.name for a in installed_apps._read_windows()] == ["Safe"]


def test_catalog_dispatch_cache_and_windows_launch(monkeypatch):
    app = installed_apps.App("Calculator", "Vendor.Calculator", "appid", ["calculator"])
    now = [100.0]
    monkeypatch.setattr(installed_apps.time, "monotonic", lambda: now[0])
    read = Mock(return_value=[app])
    monkeypatch.setattr(installed_apps, "_read_windows", read)
    monkeypatch.setattr(installed_apps, "_OS", "Windows")
    monkeypatch.setattr(installed_apps, "_cache", (0, []))
    assert installed_apps.catalog() == [app]
    assert installed_apps.catalog() == [app] and read.call_count == 1
    assert installed_apps.catalog(refresh=True) == [app] and read.call_count == 2
    now[0] += installed_apps.CACHE_S + 1
    assert installed_apps.catalog() == [app] and read.call_count == 3
    popen = Mock()
    start = Mock()
    monkeypatch.setattr(installed_apps.subprocess, "Popen", popen)
    monkeypatch.setattr(os, "startfile", start, raising=False)
    assert installed_apps.launch(app)
    assert popen.call_args.args[0] == ["explorer.exe", "shell:AppsFolder\\Vendor.Calculator"]
    assert installed_apps.launch(installed_apps.App("Shortcut", "a.lnk", "path"))
    start.assert_called_once_with("a.lnk")
    start.side_effect = OSError("blocked")
    assert not installed_apps.launch(installed_apps.App("Shortcut", "a.lnk", "path"))
    assert not installed_apps.launch(installed_apps.App("Unknown", "", "?"))


@pytest.fixture
def diagnostic_tree(tmp_path, monkeypatch):
    monkeypatch.setattr(diag, "BASE_DIR", tmp_path)
    return tmp_path


def test_storage_sizes_skips_dev_and_prunes_only_managed_backups(diagnostic_tree, monkeypatch):
    root = diagnostic_tree
    assert diag._dir_size_mb(root / "absent") == 0
    for rel in ("models/model.bin", "memory/state.json", "config/profile.json",
                ".git/large", "models/__pycache__/large", "other.dat"):
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x" * 1024 * 1024)
    assert diag.storage_report() == {"app_mb":4.0,"models_mb":1.0,"backups_mb":0.0,"memory_mb":1.0,"config_mb":1.0}
    assert diag.prune_storage() == {"ok":True,"removed_backups":0,"errors":[]}
    bdir = root / "backups"
    bdir.mkdir()
    for name in ("ayat-backup-01.zip","ayat-backup-02.ayatbak","ayat-backup-03.ayatbak","ayat-backup-04.ayatportable","manual.zip"):
        (bdir / name).touch()
    assert diag.prune_storage(0)["removed_backups"] == 2
    assert sorted(p.name for p in bdir.iterdir()) == ["ayat-backup-03.ayatbak","ayat-backup-04.ayatportable","manual.zip"]


def test_diagnostics_respects_locked_files(diagnostic_tree, monkeypatch):
    root = diagnostic_tree
    f = root / "unreadable"
    f.touch()
    stat = Path.stat
    def selective_stat(p, *a, **kw):
        if p == f:
            raise PermissionError("locked")
        return stat(p, *a, **kw)
    monkeypatch.setattr(Path, "stat", selective_stat)
    assert diag._dir_size_mb(root) == 0
    bdir = root / "backups"
    bdir.mkdir()
    for i in range(3):
        (bdir/f"ayat-backup-{i}.zip").touch()
    unlink = Path.unlink
    def selective_unlink(p, *a, **kw):
        if p.name == "ayat-backup-0.zip":
            raise PermissionError("locked")
        return unlink(p, *a, **kw)
    monkeypatch.setattr(Path, "unlink", selective_unlink)
    result = diag.prune_storage(1)
    assert result["removed_backups"] == 1 and not result["ok"]
    assert result["errors"][0]["file"] == "ayat-backup-0.zip"
    assert (bdir/"ayat-backup-0.zip").exists()


def test_audio_diagnostics_error_and_channel_counts(monkeypatch):
    sd = NS(query_devices=lambda:[{"name":"headset","max_input_channels":1,"max_output_channels":2},
                                  {"name":"speaker","max_output_channels":2},{"name":"disabled"}])
    monkeypatch.setitem(sys.modules, "sounddevice", sd)
    assert diag.audio_devices_summary() == {"ok":True,"input_count":1,"output_count":2,"inputs":["headset"],"outputs":["headset","speaker"],
                                             "verification":"enumeration_only","audio_flow_tested":False}
    sd.query_devices = Mock(side_effect=RuntimeError("driver unavailable"))
    assert diag.audio_devices_summary() == {"ok":False,"error":"driver unavailable","inputs":[],"outputs":[]}


def test_real_sqlite_integrity_closes_corrupt_files(diagnostic_tree):
    folder = diagnostic_tree / "memory"
    folder.mkdir()
    good, bad = folder/"good.db", folder/"corrupt.db"
    conn = sqlite3.connect(good)
    try:
        conn.execute("CREATE TABLE item (n INTEGER)")
        conn.execute("INSERT INTO item VALUES (1)")
        conn.commit()
    finally:
        conn.close()
    bad.write_bytes(b"not a database")
    result = diag._check_sqlite_dbs()
    assert result["good.db"] == "ok" and result["corrupt.db"].startswith("error:")
    bad.unlink()  # on Windows an open SQLite handle would prevent this
    good.unlink()


def test_sqlite_empty_integrity_response(monkeypatch, diagnostic_tree):
    folder = diagnostic_tree/"memory"
    folder.mkdir()
    (folder/"fixture.db").touch()
    connection = Mock()
    connection.execute.return_value.fetchall.return_value = []
    monkeypatch.setattr(sqlite3,"connect",lambda *a, **kw: connection)
    assert diag._check_sqlite_dbs() == {"fixture.db":"unknown"}
    connection.close.assert_called_once()


def test_ports_real_loopback(monkeypatch):
    # Only a listener that belongs to this test; never contact an external service.
    with socket.socket() as server:
        server.bind(("127.0.0.1",0)); server.listen()
        port = server.getsockname()[1]
        assert diag._check_ports((port,)) == {port:True}
    monkeypatch.setattr(socket, "create_connection", Mock(side_effect=ConnectionRefusedError))
    assert diag._check_ports((port,)) == {port:False}


@pytest.mark.parametrize("warning", [False,True])
def test_doctor_status_and_ari_error(monkeypatch, warning):
    monkeypatch.setattr(diag,"full_diagnostics",lambda:{"resources":{"system_ram_used_pct":90 if warning else 40,
                                                                  "disk_free_gb":2 if warning else 50},
        "brain_integrity":{"ok":True},"audio":{"ok":True},
        "dependencies": {k:True for k in ("PyQt6","psutil","numpy","sounddevice","httpx")}})
    monkeypatch.setattr(diag,"_check_sqlite_dbs",lambda:{"ok.db":"ok","bad.db":"corrupt"} if warning else {"ok.db":"ok"})
    monkeypatch.setattr(diag,"_check_ports",lambda:{8000:False})
    monkeypatch.setattr(diag,"_dir_size_mb",lambda _:110 if warning else 1)
    from core import asterisk_bridge
    ari = Mock()
    if warning:
        ari.get_status.side_effect=RuntimeError("not provisioned")
    else:
        ari.get_status.return_value={"ari_reachable":True}
    monkeypatch.setattr(asterisk_bridge,"ARI_CLIENT",ari)
    res=diag.run_system_doctor()
    assert res["status"] == ("WARNING" if warning else "PASS")
    assert len(res["warnings"]) == (4 if warning else 0)
    assert res["asterisk_ari"]["ari_reachable"] is (not warning)


def test_process_tree_failures(monkeypatch):
    ps=governor.psutil
    bad=Mock()
    bad.memory_info.side_effect=ps.AccessDenied(pid=52)
    root=Mock(pid=51)
    root.children.return_value=[bad]
    root.memory_info.return_value=NS(rss=2*1024*1024)
    root.create_time.return_value=1
    root.cpu_times.return_value=NS(user=4,system=1)
    monkeypatch.setattr(ps,"Process",lambda _:root)
    monkeypatch.setattr(governor,"_previous_cpu",{})
    assert governor._ayat_process_tree_usage()==(2.0,0.0,1)
    monkeypatch.setattr(ps,"Process",Mock(side_effect=RuntimeError("process disappeared")))
    assert governor._ayat_process_tree_usage()==(0.0,0.0,0)


def test_diagnostic_process_tree_handles_denied_child(monkeypatch, diagnostic_tree):
    ps=diag.psutil
    root=Mock(pid=51)
    bad=Mock()
    bad.memory_info.side_effect=ps.AccessDenied(pid=52)
    root.children.return_value=[bad]
    root.memory_info.return_value=NS(rss=3*1024*1024)
    root.cpu_percent.return_value=1.2
    monkeypatch.setattr(ps,"Process",lambda _:root)
    monkeypatch.setattr(ps,"virtual_memory",lambda:NS(percent=80, available=2*1024**3))
    monkeypatch.setattr(ps,"disk_usage",lambda _:NS(free=20*1024**3,percent=30))
    res=diag.measure_process_tree()
    assert (res["app_ram_mb"],res["app_cpu_percent"],res["process_count"]) == (3.0,1.2,2)


def test_paths_frozen_and_source_contracts(monkeypatch, tmp_path):
    monkeypatch.setattr(paths,"_SOURCE_ROOT",tmp_path/"src")
    monkeypatch.setattr(sys,"frozen",False,raising=False)
    monkeypatch.delattr(sys,"_MEIPASS",raising=False)
    assert paths.config_dir()==tmp_path/"src/config"
    assert paths.memory_dir()==tmp_path/"src/memory"
    assert paths.api_keys_file()==tmp_path/"src/config/api_keys.json"
    assert paths.resource("x")==tmp_path/"src/x"
    assert paths.pip_install_argv("example")==[sys.executable,"-m","pip","install","example"]
    assert "pip install example" in paths.missing_hint("example")
    assert paths.user_python()==sys.executable
    assert paths.migrate_legacy_runtime()==[]
    monkeypatch.setattr(sys,"frozen",True)
    monkeypatch.setattr(sys,"executable",str(tmp_path/"app/AYAT.exe"))
    monkeypatch.setattr(sys,"_MEIPASS",str(tmp_path/"app/_internal"),raising=False)
    assert paths.app_dir()==tmp_path/"app"
    assert paths.resource("x")==tmp_path/"app/_internal/x"
    assert paths.pip_install_argv("example") is None
    assert "does not include" in paths.missing_hint("example")
    import shutil
    monkeypatch.setattr(shutil,"which",lambda name:"C:/WindowsApps/python.exe" if name=="python" else "C:/Python/py.exe" if name=="py" else None)
    assert paths.user_python()=="C:/Python/py.exe"
    monkeypatch.setattr(shutil,"which",lambda _:None)
    assert paths.user_python() is None


def test_migration_never_overwrites_concurrent_file(monkeypatch, tmp_path):
    old,new=tmp_path/"old",tmp_path/"new"
    src=old/"config/permissions.json"
    src.parent.mkdir(parents=True)
    src.write_text("old")
    assert paths.migrate_legacy_runtime(old,old)==[]
    def link(src,dst):
        Path(dst).write_text("concurrent")
        raise FileExistsError(dst)
    monkeypatch.setattr(os,"link",link)
    assert paths.migrate_legacy_runtime(old,new)==[]
    assert (new/"config/permissions.json").read_text()=="concurrent"
    assert not list(new.rglob(".ayat-migrate-*"))


@pytest.mark.skipif(sys.platform != "win32", reason="Real Windows DPAPI and shell API acceptance")
def test_real_windows_dpapi_and_known_folders(monkeypatch):
    from core import secretstore
    monkeypatch.setattr(secretstore,"_opened",{})
    blob=secretstore.protect("AYAT synthetic token", "rev41-fixture")
    assert blob.startswith("dpapi1:") and "AYAT synthetic token" not in blob
    assert secretstore.reveal(blob,"rev41-fixture",cache=False)=="AYAT synthetic token"
    assert secretstore.reveal(blob,"wrong-setting",cache=False)==""
    import base64
    raw=bytearray(base64.b64decode(blob.split(":",1)[1]))
    raw[-1]^=1
    assert secretstore.reveal("dpapi1:"+base64.b64encode(raw).decode(),"rev41-fixture",cache=False)==""
    folder=installed_apps._windows_folder(0x19)
    assert folder and Path(folder).is_absolute()
    assert installed_apps._windows_folder(0x7fffffff)==""


def pin_entry(base, rel, content=b"fixture"):
    p=base/rel
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_bytes(content)
    return {"path":rel,"bytes":len(content),"sha256":hashlib.sha256(content).hexdigest()}


@pytest.fixture
def speech_tree(tmp_path):
    manifest={"schema":1,"target":"win32-x64","speechOnly":True,
              "files":[pin_entry(tmp_path,"whisper/whisper-cli.exe"),
                       pin_entry(tmp_path,"models/ggml-base.bin")]}
    return tmp_path,manifest


def test_runtime_verifies_only_pinned_vad_and_detects_tamper(speech_tree):
    root,m=speech_tree
    extra=pin_entry(root,"models/ggml-silero-v6.2.0.bin")
    result=pins.verify_speech_runtime(root,m)
    assert result["ok"] and result["files"]==2 and result["vad_model"] is None
    m["files"].append(extra); m["vadModel"]=extra["path"]
    assert pins.verify_speech_runtime(root,m)["vad_model"]==str(root/extra["path"])
    (root/extra["path"]).write_bytes(b"altered")
    assert "SHA-256 mismatch" in pins.verify_speech_runtime(root,m)["error"]
    (root/extra["path"]).write_bytes(b"bigger file")
    assert "Size mismatch" in pins.verify_speech_runtime(root,m)["error"]
    (root/extra["path"]).unlink()
    assert not pins.verify_speech_runtime(root,m)["ok"]
    assert not pins.verify_speech_runtime(root/"absent",m)["ok"]


@pytest.mark.parametrize("bad_entry", [None,{"path":"whisper/../evil.exe"},{"path":"whisper/evil.exe\n","sha256":"a"*64,"bytes":1},
    {"path":"whisper/evil.exe","sha256":"a"*64+"\n","bytes":1},{"path":"whisper/evil.exe","sha256":"a"*64,"bytes":True},
    {"path":"whisper/evil.exe","sha256":"a"*64,"bytes":0},{"path":"whisper/evil.exe","sha256":"x"*64,"bytes":1}])
def test_invalid_pins_rejected(speech_tree,bad_entry):
    _,m=speech_tree;m["files"].append(bad_entry)
    with pytest.raises(ValueError):
        pins.validate_runtime_pins(m)


def test_speech_manifest_requires_unique_members_and_expected_models(speech_tree):
    root,m=speech_tree
    with pytest.raises(ValueError,match="node"):
        pins.validate_runtime_pins(m,require_node=True)
    node=pin_entry(root,"node/node.exe")
    m["files"].append(node)
    assert len(pins.validate_runtime_pins(m,require_node=True))==3
    m["files"].append(dict(node))
    with pytest.raises(ValueError,match="Duplicate"):
        pins.validate_runtime_pins(m)
    m["files"].pop()
    extra=pin_entry(root,"models/other.bin");m["files"].append(extra)
    with pytest.raises(ValueError,match="Unexpected model"):
        pins.validate_runtime_pins(m)
    m["files"].pop();m["files"].pop(0)
    with pytest.raises(ValueError,match="Missing mandatory whisper"):
        pins.validate_runtime_pins(m)


@pytest.fixture
def router_tree(tmp_path):
    m={"schema":1,"target":"win32-x64","version":"3.8.56",
       "files":[pin_entry(tmp_path,"OmniRoute.3.8.56.exe"),
                pin_entry(tmp_path,"OMNIROUTE-LICENSE.txt")]}
    return tmp_path,m


@pytest.mark.parametrize("bad",["duplicate","traversal","absolute","wrong-name","nonobject","boolean-size","invalid-digest"])
def test_router_requires_exact_pinned_members(router_tree,bad):
    root,m=router_tree
    if bad=="duplicate": m["files"][1]=dict(m["files"][0])
    elif bad=="traversal": m["files"][1]["path"]="../outside"
    elif bad=="absolute": m["files"][1]["path"]=str(root/"OMNIROUTE-LICENSE.txt")
    elif bad=="wrong-name": m["files"][1]["path"]="untrusted.exe"
    elif bad=="nonobject": m["files"][1]=None
    elif bad=="boolean-size": m["files"][1]["bytes"]=True
    else:m["files"][1]["sha256"]="x"*64
    assert not pins.verify_router_binary(root,m)["ok"]


def test_router_detects_wrong_size_hash_and_manifest(router_tree):
    root,m=router_tree
    assert pins.verify_router_binary(root,m)["executable"]==str(root/"OmniRoute.3.8.56.exe")
    f=root/"OmniRoute.3.8.56.exe"
    f.write_bytes(b"altered")
    assert "SHA-256 mismatch" in pins.verify_router_binary(root,m)["error"]
    f.write_bytes(b"too large")
    assert "size mismatch" in pins.verify_router_binary(root,m)["error"]
    assert not pins.verify_router_binary(root,{**m,"version":"0"})["ok"]
    assert not pins.verify_router_binary(root/"missing",m)["ok"]


def test_default_runtime_paths_and_json(monkeypatch,tmp_path):
    monkeypatch.setenv("LOCALAPPDATA",str(tmp_path))
    assert pins.default_rev30_runtime_dir()==tmp_path/"AYAT/runtime/rev30"
    monkeypatch.delenv("LOCALAPPDATA")
    monkeypatch.setattr(Path,"home",lambda:tmp_path)
    assert pins.default_rev30_runtime_dir()==tmp_path/".local/share/AYAT/runtime/rev30"
    assert pins.load_pin_manifest(kind="router")["version"]=="3.8.56"
    assert pins.load_pin_manifest()["speechOnly"] is True
    f=tmp_path/"invalid.json";f.write_text("[]")
    with pytest.raises(ValueError,match="manifest object"):
        pins.load_pin_manifest(f)
