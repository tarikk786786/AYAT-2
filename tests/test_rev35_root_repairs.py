"""Hermetic root-repair regressions; no live credentials or paid calls."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest


@pytest.fixture
def config(tmp_path, monkeypatch):
    from memory import config_manager as cm
    from core import oskey, secretstore
    monkeypatch.setattr(cm, "CONFIG_FILE", tmp_path / "config" / "api_keys.json")
    monkeypatch.setattr(cm, "CONFIG_DIR", cm.CONFIG_FILE.parent)
    monkeypatch.setattr(oskey, "key", lambda: b"\x91" * 32)
    monkeypatch.setattr(secretstore, "os_key", True)
    cm.CONFIG_FILE.parent.mkdir()
    return cm


def test_secure_config_roundtrip_and_legacy_migration(config):
    legacy = {"gemini_api_key": "test-gemini-credential",
              "plugin_config": {"printer": {"token": "test-printer-token", "enabled": True}},
              "providers": {"some_llm": {"api_key": "test-provider-key"}},
              "mcp_token_a": "test-mcp-token", "ui_scale": 1.25}
    config.CONFIG_FILE.write_text(json.dumps(legacy), encoding="utf-8")
    assert config.load_api_keys() == legacy
    raw = config.CONFIG_FILE.read_text()
    for secret in ("test-gemini-credential", "test-printer-token", "test-provider-key", "test-mcp-token"):
        assert secret not in raw
    assert json.loads(raw)["ui_scale"] == 1.25
    assert config.load_api_keys() == legacy
    config.update_config_values({"assistant_name": "AYAT"})
    assert config.get_gemini_key() == legacy["gemini_api_key"]
    assert not list(config.CONFIG_FILE.parent.glob("*.tmp"))


def test_failed_protection_and_corruption_preserve_original(config):
    from core import secretstore
    config.save_api_keys("test-original-secret")
    old = config.CONFIG_FILE.read_bytes()
    with patch.object(secretstore, "protect", side_effect=lambda value, name: value):
        with pytest.raises(config.CredentialStorageError):
            config.save_api_keys("test-new-secret")
    assert config.CONFIG_FILE.read_bytes() == old
    config.CONFIG_FILE.write_text("{broken")
    with pytest.raises(config.CredentialStorageError):
        config.update_config_values({"ui_scale": 1})
    assert config.CONFIG_FILE.read_text() == "{broken"


def test_tampered_or_moved_credential_cannot_be_used_or_overwritten(config):
    config.update_config_values({"gemini_api_key": "test-one-key", "provider_groq_api_key": "test-two-key"})
    raw = json.loads(config.CONFIG_FILE.read_text())
    raw["provider_groq_api_key"] = raw["gemini_api_key"]
    config.CONFIG_FILE.write_text(json.dumps(raw))
    before = config.CONFIG_FILE.read_bytes()
    assert config.load_api_keys()["provider_groq_api_key"] == ""
    with pytest.raises(config.CredentialStorageError):
        config.update_config_values({"assistant_name": "AYAT"})
    assert config.CONFIG_FILE.read_bytes() == before


def test_migration_fails_closed(config):
    from core import secretstore
    config.CONFIG_FILE.write_text('{"gemini_api_key":"test-legacy-secret","ui_scale":1}')
    before = config.CONFIG_FILE.read_bytes()
    with patch.object(secretstore, "protect", side_effect=lambda value, name: value):
        assert not config.get_gemini_key()
        with pytest.raises(config.CredentialStorageError):
            config.update_config_values({"ui_scale": 2})
    assert config.CONFIG_FILE.read_bytes() == before


def test_backup_never_exports_plaintext_credentials(config, tmp_path, monkeypatch):
    from core import backup_manager as bm
    monkeypatch.setattr(bm, "BASE_DIR", tmp_path)
    monkeypatch.setattr(bm, "BACKUP_DIR", tmp_path / "backups")
    config.CONFIG_FILE.write_text('{"gemini_api_key":"test-legacy-backup-secret"}')
    result = bm.create_backup("secure", include_api_keys=True)
    assert result["ok"], result
    with bm.open_backup(result["path"]) as (archive, authenticated):
        assert authenticated
        raw = archive.read("config/api_keys.json")
    assert b"test-legacy-backup-secret" not in raw
    assert config.validate_config_restore(raw)["gemini_api_key"] == "test-legacy-backup-secret"
    config.save_api_keys("test-replacement-secret")
    restored = bm.restore_backup(result["path"], include_api_keys=True)
    assert restored["ok"], restored
    assert config.get_gemini_key() == "test-legacy-backup-secret"
    assert b"test-legacy-backup-secret" not in config.CONFIG_FILE.read_bytes()


def test_private_paths_are_ignored():
    root = Path(__file__).resolve().parents[1]
    paths = ["config/api_keys.json", "config/api_keys.json.123.tmp", "config/api_keys.json.broken-1",
             "config/certs/private.key", "config/asterisk/pjsip.conf", "config/activepieces/env",
             "config/whatsapp_web/session", "plugins/token_gmail.json",
             "plugins/client_secret_gmail.json", "memory/knowledge_index.db-wal"]
    for path in paths:
        proc = subprocess.run(["git", "check-ignore", "--no-index", path], cwd=root,
                              capture_output=True, text=True)
        assert proc.returncode == 0, path


def test_opt_in_router_is_in_real_fallback_and_events_are_metadata_only(config):
    from core import multi_brain as mb
    from core.event_bus import EVENT_BUS
    EVENT_BUS.clear()
    config.update_config_values({"omniroute_model": "free/model",
                                 "provider_omniroute_api_key": "test-router-credential"})
    with patch("core.security_hub.is_emergency_stopped", return_value=False), \
         patch.object(mb, "select_provider_chain", return_value=[]), \
         patch.object(mb, "_generation_cost_allowed", side_effect=lambda pid, model: pid == "omniroute"), \
         patch.object(mb, "omniroute_chat", return_value={"ok": True, "provider": "omniroute", "text": "hi"} ) as chat:
        result = mb.chat_with_fallback("private prompt")
        assert result["ok"] and result["model"] == "free/model"
        assert chat.call_args.args == ("private prompt", "free/model")
        assert chat.call_args.kwargs["timeout"] <= 20
        assert mb.chat_with_fallback("next", images=[{"url": "x"}])["ok"] is False
        assert mb.chat_with_fallback("offline", task_type="offline")["ok"] is False
        assert mb.chat_with_fallback("excluded", excluded_providers={"omniroute"})["ok"] is False
        assert chat.call_count == 1
    events = EVENT_BUS.query()
    assert any(e["state"] == "COMPLETED" for e in events)
    assert "private prompt" not in str(events)
    assert "test-router-credential" not in str(events)

    with patch.object(mb, "select_provider_chain", return_value=[]), patch.object(mb, "omniroute_chat") as chat:
        assert not mb.chat_with_fallback("unverified router")["ok"]
        chat.assert_not_called()


def test_router_is_not_enabled_by_key_alone_and_error_is_bounded(config):
    from core import multi_brain as mb
    config.update_config_values({"provider_omniroute_api_key": "test-router-credential"})
    with patch("core.security_hub.is_emergency_stopped", return_value=False), \
         patch.object(mb, "select_provider_chain", return_value=[]), \
         patch.object(mb, "omniroute_chat") as chat:
        assert mb.chat_with_fallback("test")["ok"] is False
        chat.assert_not_called()
    config.update_config_values({"omniroute_model": "free/model"})
    with patch("core.security_hub.is_emergency_stopped", return_value=True), \
         patch.object(mb, "omniroute_chat") as chat:
        assert mb.chat_with_fallback("test")["error"] == "Emergency stop active"
        chat.assert_not_called()


def test_recursion_guard_survives_second_turn(config):
    from core import multi_brain as mb
    from unittest.mock import Mock

    def nested(*args, **kwargs):
        assert not mb.chat_with_fallback("nested", preferred="openrouter")["ok"]
        response = Mock(status_code=200)
        response.json.return_value = {"choices": [{"message": {"content": "answer"}}]}
        return response

    with patch("core.security_hub.is_emergency_stopped", return_value=False), \
         patch.object(mb, "select_provider_chain", return_value=["openrouter"]), \
         patch.object(mb, "_next_key", return_value="test-router-credential"), \
         patch.object(mb, "_cooldowns", {}), \
         patch.object(mb, "_record_stat"), \
         patch("httpx.Client") as client:
        post = client.return_value.__enter__.return_value.post
        post.side_effect = nested
        for _ in range(2):
            assert mb.chat_with_fallback("turn")["ok"]
        assert post.call_count == 2


def test_synthetic_gemini_recursion_guard(config):
    from core import multi_brain as mb, gemini
    def nested(*args, **kwargs):
        assert not mb.chat_with_fallback("nested", preferred="gemini")["ok"]
        return "answer"
    with patch("core.security_hub.is_emergency_stopped", return_value=False), \
         patch.object(mb, "select_provider_chain", return_value=["gemini"]), \
         patch.object(mb, "_generation_cost_allowed", side_effect=lambda pid, model: pid == "gemini"), \
         patch.object(mb, "_next_key", return_value="test-gemini-credential"), \
         patch.object(gemini, "text", side_effect=nested):
        for _ in range(2):
            assert mb.chat_with_fallback("turn")["ok"]

def test_female_voice_default_and_male_rejection():
    from core.tts import create_tts_player, pick_indian_female_edge_voice
    assert pick_indian_female_edge_voice("Hello", "en-US-GuyNeural") == "en-IN-NeerjaNeural"
    assert pick_indian_female_edge_voice("नमस्ते", "en-US-GuyNeural") == "hi-IN-SwaraNeural"
    assert pick_indian_female_edge_voice("السلام علیکم", "en-US-GuyNeural") == "ur-IN-GulNeural"
    with patch("core.tts.EdgeTTSEngine") as edge:
        create_tts_player({})
        edge.assert_called_once_with(voice="en-IN-NeerjaNeural")

def test_asterisk_fails_closed_when_secure_store_cannot_write(config, tmp_path, monkeypatch):
    from core import asterisk_bridge, secretstore
    config.CONFIG_FILE.write_text('{"gemini_api_key":"test-legacy-credential"}')
    original = config.CONFIG_FILE.read_bytes()
    monkeypatch.setattr(asterisk_bridge, "BASE_DIR", tmp_path)
    monkeypatch.setattr(asterisk_bridge, "ASTERISK_DIR", tmp_path / "config" / "asterisk")
    with patch.object(secretstore, "protect", side_effect=lambda value, name: value):
        result = asterisk_bridge.setup_asterisk_config(enable=False)
    assert result["ok"] is False
    assert "storage unavailable" in result["error"]
    assert config.CONFIG_FILE.read_bytes() == original
    assert not asterisk_bridge.ASTERISK_DIR.exists()
