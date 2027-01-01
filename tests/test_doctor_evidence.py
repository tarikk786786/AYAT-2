"""Doctor modes must not manufacture live acceptance from presence or a swallowed error."""
import sqlite3
from unittest.mock import Mock

import pytest

from core import nearby_alerts as awareness
from tools import ayat_doctor as doctor


@pytest.fixture
def db(monkeypatch, tmp_path):
    path = tmp_path / "awareness.db"
    monkeypatch.setattr(awareness, "AWARENESS_DB", path)
    return path


def test_missing_db_and_configured_gateway_are_not_live_success(db, monkeypatch):
    monkeypatch.setattr("core.mcp_registry.sdk_available", lambda: True)
    monkeypatch.setattr("memory.config_manager.load_api_keys",
                        lambda: {"activepieces_mcp_url": "https://example.test/mcp"})
    gateway = Mock(side_effect=AssertionError("offline doctor must not contact or approve endpoint"))
    monkeypatch.setattr("core.activepieces_gateway.get_gateway_status", gateway)
    r = doctor.mode_integration()
    assert not r["ok"] and r["status"] == "PARTIAL"
    assert r["awareness_db_integrity"] is None
    assert r["activepieces_state"] == "NOT TESTED (CONFIGURED)"
    assert not r["live_tool_execution_tested"]
    assert not db.exists()
    gateway.assert_not_called()


def test_db_integrity_rejects_empty_container_and_invalid_database(db):
    with sqlite3.connect(db) as con:
        con.execute("CREATE TABLE wrong_table (value TEXT)")
    assert doctor._db_integrity(db)[0] is False
    db.write_bytes(b"not sqlite")
    assert doctor._db_integrity(db) == (False, "UNREADABLE")


def test_good_db_and_no_gateway_are_still_partial(db, monkeypatch):
    awareness._db_conn().close()
    monkeypatch.setattr("core.mcp_registry.sdk_available", lambda: True)
    monkeypatch.setattr("memory.config_manager.load_api_keys", dict)
    result = doctor.mode_integration()
    assert result["awareness_db_integrity"] is True
    assert result["activepieces_state"] == "NOT CONFIGURED"
    assert not result["ok"]


def test_missing_mcp_sdk_is_failed(db, monkeypatch):
    monkeypatch.setattr("core.mcp_registry.sdk_available", lambda: False)
    monkeypatch.setattr("memory.config_manager.load_api_keys", dict)
    assert doctor.mode_integration()["status"] == "FAIL"


def test_perf_is_only_doctor_measurement(tmp_path, monkeypatch):
    monkeypatch.setattr(doctor, "BASE_DIR", tmp_path)
    r = doctor.mode_perf()
    assert not r["ok"] and r["status"] == "MEASURED_NOT_ACCEPTED"
    assert r["ram_mb"] > 0 and not r["exe_exists"]


def test_audio_hardware_and_tts_probe_do_not_prove_speech(monkeypatch):
    monkeypatch.setattr("core.audio_devices.list_devices", lambda _: ["Fixture"])
    monkeypatch.setattr("providers.tts_kokoro.KokoroAyatTTS.probe", lambda _: (True, "Dependency found"))
    r = doctor.mode_voice()
    assert r["status"] == "PARTIAL" and not r["ok"]
    assert r["tts_dependency_detected"] and not r["audio_flow_tested"] and not r["synthesis_tested"]


def test_windows_file_presence_is_not_a_valid_candidate(tmp_path, monkeypatch):
    monkeypatch.setattr(doctor, "BASE_DIR", tmp_path)
    assert doctor.mode_windows()["status"] == "BLOCKED"
    exe = tmp_path / "dist" / "AYAT" / "AYAT.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"not an exe")
    r = doctor.mode_windows()
    assert r["exe_exists"] and not r["ok"] and r["status"] == "FAIL"
    assert r["static_candidate_integrity"] is False and not r["launch_tested"]


def test_stability_actual_read_only_database_soak(db, monkeypatch):
    awareness._db_conn().close()
    monkeypatch.setattr(doctor.time, "sleep", lambda _: None)
    before = db.read_bytes()
    r = doctor.mode_stability(0.05)
    assert r["ok"] and r["iterations"] > 0
    assert db.read_bytes() == before


def test_stability_missing_corrupt_or_incompatible_db_fails(db):
    assert doctor.mode_stability(1)["status"] == "BLOCKED"
    db.write_bytes(b"corrupt")
    assert doctor.mode_stability(1)["status"] == "FAIL"
    db.unlink()
    with sqlite3.connect(db) as con:
        con.execute("CREATE TABLE awareness_items (hash_id TEXT)")
    r = doctor.mode_stability(1)
    assert not r["ok"] and r["awareness_db_status"] == "READ FAILED"
    assert doctor.mode_stability(0)["status"] == "FAIL"
