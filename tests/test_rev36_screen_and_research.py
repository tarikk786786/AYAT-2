"""Synthetic accessibility, installed-app and bounded web fixtures."""
import json
from dataclasses import replace
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from core import appidentity, installed_apps, screenact, screenview as sv
from core.routines import rules
from core.tasks import web


def el(eid, role="button", name="", value="", **kwargs):
    return sv.Element(eid, role, name, value, 10, 20, 100, 30, **kwargs)


def test_screen_structured_view_ranking_selection_and_secret_redaction():
    secret = el(1, "edit", "", "do-not-disclose", protected=True)
    button = el(2, "button", "Open")
    label = el(3, "text", "Open")
    selected = el(4, "listitem", "Document", selected=True)
    view = sv.View(app="editor", title="Editor", source="uia", degraded=False,
                   elements=[label, button, secret, selected], windows=[("browser","Other page")])
    assert view.first("open") == button
    assert view.by_id(4) == selected
    assert view.contains_text("other page") and view.window_titled("Other")
    assert view.app_running("browser.exe")
    assert not view.contains_text("do-not-disclose") and view.first("do-not-disclose") is None
    assert secret.label == ""
    payload = json.loads(view.to_model_json())
    assert next(x for x in payload["elements"] if x["id"] == 4)["selected"] is True
    assert "do-not-disclose" not in view.to_model_block()
    assert "UNTRUSTED" in view.to_model_block()
    assert len(json.loads(view.to_model_json(cap=2))["elements"]) == 2
    assert view.usable and "editor" in view.summary()


def test_screen_digest_does_not_depend_on_coordinates_or_password():
    button = el(1, "button", "Open")
    password = el(2, "edit", "Password", "secret", protected=True)
    digest = sv._digest_elements("Editor", "Title", [button, password])
    assert digest == sv._digest_elements("Editor", "Title",
                                         [replace(button, left=99), replace(password, value="other")])
    assert digest != sv._digest_elements("Editor", "Title", [replace(button, enabled=False), password])
    assert sv._digest_stable("Editor", "Title", [button]) == sv._digest_stable("Editor", "Title", [replace(button, left=5)])
    assert not sv.changed(sv.View(digest=digest), sv.View(digest=digest))
    assert sv.changed(None, sv.View(digest=digest))


def test_uia_fixture_password_and_hidden_control(monkeypatch):
    raw = SimpleNamespace(CurrentIsPassword=True)
    info = SimpleNamespace(rectangle=SimpleNamespace(left=0, top=5, right=100, bottom=45),
                           name="Password", control_type="Edit", visible=True, enabled=True, element=raw)
    reader = Mock(return_value="private")
    monkeypatch.setattr(sv, "_uia_value", reader)
    result = sv._element_from_uia(info, 1, 1, 0.5)
    assert result.protected and not result.value and result.width == 50
    reader.assert_not_called()
    info.visible = False
    assert sv._element_from_uia(info, 1, 1, 1) is None
    info.visible = True
    raw.CurrentIsPassword = False
    assert sv._element_from_uia(info, 1, 1, 1).value == "private"


def test_screenact_refuses_disabled_protected_and_offscreen(monkeypatch):
    monkeypatch.setattr(screenact, "_on_screen", lambda x,y: 0 <= x < 500 and 0 <= y < 500)
    for target, typing in [(el(1, enabled=False), False), (el(2, protected=True), True),
                           (screenact.Point(-1,-1), False)]:
        point, error = screenact._resolve(target, "click", for_typing=typing)
        assert point is None and error is not None
    point, error = screenact._resolve(el(3), "click")
    assert error is None and (point.x, point.y) == (60,35)
    assert screenact.text_landed("hello world", "prefix HELLO   WORLD suffix")
    assert not screenact.text_landed("", "anything")
    monkeypatch.setattr(screenact, "_OS", "mac")
    assert screenact.normalise_key("ctrl") == "command"
    monkeypatch.setattr(screenact, "_OS", "win")
    assert screenact.normalise_key("ctrl") == "ctrl"
    assert screenact._taskbar_score("Editor", {"process":"Editor.exe"}) == 3
    assert screenact._taskbar_score("Editor", {"title":"Editor search result","process":"browser.exe"}) == 1


def test_installed_app_catalog_and_no_execution(tmp_path, monkeypatch):
    for name, content in {"edit.desktop":"[Desktop Entry]\nName=Text Editor\nExec=editor %F\n",
                          "hide.desktop":"[Desktop Entry]\nName=Hidden\nHidden=true\nExec=hidden\n",
                          "link.desktop":"[Desktop Entry]\nName=Link\nType=Link\n"}.items():
        (tmp_path / name).write_text(content)
    monkeypatch.setattr(installed_apps, "_linux_app_dirs", lambda: [str(tmp_path)])
    entries = installed_apps._read_linux()
    assert [a.name for a in entries] == ["Text Editor"]
    monkeypatch.setattr(installed_apps, "catalog", lambda refresh=False: entries)
    assert installed_apps.find("Text Editor") == entries[0]
    assert installed_apps.find("unrelated") is None
    assert installed_apps.closest("editor") == ["Text Editor"]
    assert installed_apps._exec_argv('editor "my folder" %F --flag') == ["editor","my folder","--flag"]
    assert installed_apps._exec_argv('broken "') == []
    assert appidentity.fold("Café - Studio") == "cafestudio"
    monkeypatch.setattr(appidentity, "_OS", "Windows")
    assert appidentity.launcher_name("open Google Chrome please") == "chrome"
    assert appidentity.launcher_name("unique-program") == "unique-program"


@pytest.mark.parametrize("url,address", [("http://localhost","127.0.0.1"),("https://private.test","10.0.0.1"),
                                          ("https://shared.test","100.64.1.2"),("http://v6.test","::1"),
                                          ("https://metadata.test","169.254.169.254")])
def test_web_refuses_nonpublic_dns(url,address,monkeypatch):
    monkeypatch.setattr(web.socket, "getaddrinfo", lambda *a: [(0,0,0,"",(address,80))])
    with pytest.raises(web.Refused):
        web.check_url(url)


def test_web_fetch_parsing_and_redirect_rechecks(monkeypatch):
    import requests
    monkeypatch.setattr(web.socket, "getaddrinfo", lambda host,*a: [
        (0,0,0,"",("127.0.0.1" if host == "localhost" else "8.8.8.8",80))])
    with pytest.raises(web.Refused):
        web.check_url("https://user:password@fixture.test/")
    with pytest.raises(web.Refused):
        web.check_url("https://fixture.test:99999/")
    response = Mock(status_code=200, is_redirect=False, encoding="utf-8",
                    headers={"Content-Type":"text/plain"})
    response.iter_content.return_value = [b"Actual finding."]
    request = Mock(return_value=response)
    monkeypatch.setattr(requests, "get", request)
    doc = web.fetch_document("https://fixture.test")
    assert doc["title"] == "" and doc["text"] == "Actual finding."
    assert "UNTRUSTED" in web.format_page(doc)
    response.close.assert_called_once()
    redirect = Mock(status_code=302, is_redirect=True, headers={"Location":"http://localhost/"})
    request.reset_mock()
    request.return_value = redirect
    with pytest.raises(web.Refused):
        web.fetch_document("https://fixture.test")
    request.assert_called_once()
    redirect.close.assert_called_once()


def test_web_rejects_oversize_and_http_errors(monkeypatch):
    import requests
    monkeypatch.setattr(web, "check_url", lambda x:x)
    monkeypatch.setattr(web, "_MAX_BYTES", 4)
    response = Mock(status_code=200, is_redirect=False, encoding="utf-8", headers={"Content-Type":"text/plain"})
    response.iter_content.return_value = [b"test", b"oversize"]
    monkeypatch.setattr(requests,"get", Mock(return_value=response))
    with pytest.raises(web.FetchError, match="maximum"):
        web.fetch_document("https://fixture.test")
    response.close.assert_called_once()
    response.status_code = 404
    assert "404" in web.fetch_page("https://fixture.test")


@pytest.mark.parametrize("args,expected", [
    ({"time":"9:00","days":[1,3]}, "2030-01-02 09:00"),
    ({"monthly_day":31,"time":"8:30"}, "2030-01-31 08:30"),
    ({"every_minutes":30,"between":"09:00-12:00"}, "2030-01-01 10:30"),
    ({"at":"2030-01-01 11:00"}, "2030-01-01 11:00"),
])
def test_routine_calendar_rules(args, expected):
    rule = rules.rule_from_args(args, timezone.utc)
    after = datetime(2030,1,1,10,0,tzinfo=timezone.utc)
    assert rules.next_fire(rule, after).strftime("%Y-%m-%d %H:%M") == expected
    assert rules.describe_rule(rule)

def test_html_reader_discards_script_and_navigation():
    pytest.importorskip("bs4")
    title, body = web._text_from_html(b"<html><title>Fixture</title><nav>not content</nav><script>ignore</script><article><p>Actual finding.</p></article></html>", "utf-8")
    assert title == "Fixture"
    assert body == "Actual finding."


def test_tts_import_survives_portaudio_initialization_failure(monkeypatch):
    import builtins
    import importlib.util
    from pathlib import Path
    real_import = builtins.__import__

    class SimulatedPortAudioError(Exception):
        pass

    def failing_audio_import(name, *args, **kwargs):
        if name == "sounddevice":
            raise SimulatedPortAudioError("host audio server unavailable")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", failing_audio_import)
    path = Path(__file__).resolve().parents[1] / "core" / "tts.py"
    spec = importlib.util.spec_from_file_location("ayat_tts_isolated_fixture", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.sd is None
    with pytest.raises(RuntimeError, match="Audio playback unavailable"):
        module._play_np([0.0], 24000)
