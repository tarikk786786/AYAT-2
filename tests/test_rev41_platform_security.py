"""Offline security/platform contracts, with real OS cryptography on Windows."""
from __future__ import annotations

import base64
import os
from pathlib import Path
import sys
from types import SimpleNamespace as NS
from unittest.mock import Mock

import pytest

from core import inputlock as lock, platform_support as platform, secretstore as secrets
from memory import config_manager


@pytest.fixture
def lock_state(monkeypatch):
    # Isolate locks, callbacks, settings and clock from other runtime tests.
    lock._reset_for_tests()
    conf={}
    monkeypatch.setattr(config_manager,"load_api_keys",lambda:dict(conf))
    monkeypatch.setattr(config_manager,"update_config",lambda **kw:conf.update(kw))
    yield conf
    lock._reset_for_tests()


def test_lock_ownership_ui_and_release_callbacks(lock_state):
    show,hide,frame=Mock(),Mock(),Mock()
    lock.bind_screen(show,hide,frame)
    assert lock.holder() is None and not lock.held()
    with pytest.raises(ValueError):lock.hold("")
    lock.hold("one","First","line")
    assert lock.held() and lock.holds("one") and lock.holder()=="one"
    assert show.call_args.args[0]["fallback"] is False
    lock.hold("two","Second","line",False)
    assert lock.holder()=="two"
    count=show.call_count
    lock.show("one",title="Updated")
    lock.show("unknown","ignored")
    assert show.call_count==count
    lock.show("two","Title","New","not-a-tone",{"count":1})
    s=show.call_args.args[0]
    assert s["title"]=="Title" and s["tone"]=="idle" and s["values"]=={"count":"1"}
    lock.show("two",tone="ok")
    assert show.call_args.args[0]["tone"]=="ok"
    lock.frame("one",b"ignored");lock.frame("two",b"");frame.assert_not_called()
    lock.frame("two",b"fixture");frame.assert_called_once_with(b"fixture")
    released=Mock();bad=Mock(side_effect=RuntimeError("callback"))
    lock.on_release(bad);lock.on_release(released)
    assert not lock.release("missing")
    assert lock.release("two") and lock.holder()=="one"
    assert show.call_args.args[0]["title"]=="Updated"
    hide.assert_not_called()
    assert lock.release("one") and not lock.held()
    hide.assert_called_once();released.assert_called_once();bad.assert_called_once()


def test_pin_hash_rotation_wrong_tries_and_owner_unlock(lock_state,monkeypatch):
    assert lock.pin_problem("123") and lock.pin_problem("1111")
    assert not lock.set_pin("1111")
    assert lock.set_pin("1234")
    old=lock_state["lock_pin"]
    assert old["hash"]!="1234" and len(old["salt"])==32
    assert not lock.set_pin("9876","wrong")
    assert lock.set_pin("9876","1234")
    assert lock_state["lock_pin"]!=old
    assert lock.fallback_name()=="unlock PIN" and lock.fallback_available()
    lock.hold("owner");lock.hold("other")
    assert lock._state()["fallback"]
    now=[1000.0];monkeypatch.setattr(lock.time,"monotonic",lambda:now[0])
    for i in range(5):
        ok,wait=lock.unlock_with_licence("wrong")
        assert not ok and lock.held()
    assert wait==30 and lock.wait_seconds()==30
    assert lock.unlock_with_licence("9876")== (False,30)
    now[0]+=31
    assert lock.unlock_with_licence("9876")== (True,0)
    assert not lock.held() and lock.wait_seconds()==0
    assert lock.unlock_with_licence("9876")== (True,0)
    assert not lock._pin_matches("1234",{"salt":"bad"})


def test_lock_callback_failures_do_not_hold_ui_and_attach(lock_state,monkeypatch):
    fail=Mock(side_effect=OSError("screen gone"))
    lock.bind_screen(fail,fail,fail)
    lock.hold("owner",fallback=False)
    lock.frame("owner",b"jpeg")
    assert lock.release("owner")
    assert lock.interface(0) is None and not lock.can_speak()
    ui=object();lock.attach(ui,lambda:True)
    assert lock.interface(0) is ui and lock.can_speak()
    lock.attach(ui,lambda:1/0)
    assert not lock.can_speak()
    monkeypatch.setattr(config_manager,"load_api_keys",Mock(side_effect=RuntimeError("read failed")))
    assert not lock.has_pin() and lock._saved_licence()==""


@pytest.mark.parametrize("system,session,wayland,display,focus,expected",[
    ("Windows","","","",False,(True,True,True)),
    ("Darwin","","","",False,(True,True,True)),
    ("Linux","","","",False,(False,False,False)),
    ("Linux","wayland","","",False,(False,False,False)),
    ("Linux","","wayland-0",":0",False,(False,False,False)),
    ("Linux","x11","","",False,(True,True,False)),
    ("Linux","","",":0",True,(True,True,True))])
def test_platform_capability_detection(monkeypatch,system,session,wayland,display,focus,expected):
    monkeypatch.setattr(platform.platform,"system",lambda:system)
    for k,v in (("XDG_SESSION_TYPE",session),("WAYLAND_DISPLAY",wayland),("DISPLAY",display)):
        monkeypatch.setenv(k,v)
    monkeypatch.setattr(platform.shutil,"which",lambda name:"/fixture/wmctrl" if focus and name=="wmctrl" else None)
    support=platform.detect()
    assert (support.can_control_input,support.can_capture_screen,support.can_focus_windows)==expected
    assert support.fully_capable is all(expected)
    assert bool(platform.describe_for_model(support)) is (not all(expected))
    assert all(line.startswith("SYS: ") for line in platform.describe_for_user(support))


@pytest.mark.parametrize("pipe,pulse,socket,expected",[(True,"",False,""),(False,"server",False,"pulseaudio"),
                      (False,"",True,"pulseaudio"),(False,"",False,"alsa")])
def test_non_windows_audio_backend_contract(monkeypatch,pipe,pulse,socket,expected):
    monkeypatch.setattr(platform.sys,"platform","linux")
    monkeypatch.setattr(platform.os,"getuid",lambda:1000,raising=False)
    monkeypatch.setenv("XDG_RUNTIME_DIR","test-run")
    monkeypatch.setenv("PIPEWIRE_REMOTE","pipewire-0")
    monkeypatch.setenv("PULSE_SERVER",pulse)
    monkeypatch.delenv("QT_AUDIO_BACKEND",raising=False)
    monkeypatch.setattr(platform,"_is_socket",lambda path:pipe if "pipewire" in path else socket)
    assert platform.choose_qt_audio_backend()==expected
    if expected: assert os.environ["QT_AUDIO_BACKEND"]==expected
    monkeypatch.setenv("QT_AUDIO_BACKEND","configured")
    assert platform.choose_qt_audio_backend()==""
    monkeypatch.setattr(platform.sys,"platform","win32")
    assert platform.choose_qt_audio_backend()==""


def test_platform_socket_detection(tmp_path):
    import stat
    file=tmp_path/"file";file.touch()
    assert not platform._is_socket(str(file))
    assert not platform._is_socket(str(tmp_path/"absent"))


def test_secret_cache_and_fallback_boundaries(monkeypatch):
    monkeypatch.setattr(secrets,"_opened",{})
    monkeypatch.setattr(secrets,"available",lambda:True)
    assert not secrets.is_protected(None)
    assert secrets.reveal(None,"name")=="" and secrets.reveal("legacy","name")=="legacy"
    assert secrets.reveal(secrets._PREFIX+"not-base64$","name")==""
    old=secrets._PREFIX+base64.b64encode(b"old").decode()
    monkeypatch.setattr(secrets,"_ids",lambda:("new","old"))
    def unprotect(raw,name,app_id):
        if app_id=="new": raise OSError("wrong entropy")
        return b"test"
    monkeypatch.setattr(secrets,"_unprotect",unprotect)
    assert secrets.reveal(old,"name",cache=False)=="test"
    assert not secrets._opened
    assert secrets.reveal(old,"name")=="test"
    assert secrets._opened[("name",old)]=="test"
    monkeypatch.setattr(secrets,"_protect",lambda data,name:b"fresh")
    assert secrets.rewrap(old,"name")==secrets._PREFIX+base64.b64encode(b"fresh").decode()
    assert secrets.rewrap("plain","name") is None
    monkeypatch.setattr(secrets,"_protect",Mock(side_effect=OSError("unavailable")))
    assert secrets.protect("fixture","name")=="fixture"
    assert secrets.rewrap(old,"name") is None
    monkeypatch.setattr(secrets,"available",lambda:False)
    assert secrets.reveal(old,"name")=="" and secrets.protect("fixture","name")=="fixture"


def test_secret_cache_bounded(monkeypatch):
    monkeypatch.setattr(secrets,"available",lambda:True)
    monkeypatch.setattr(secrets,"_opened",{("name",str(i)):"x" for i in range(257)})
    monkeypatch.setattr(secrets,"_open",lambda *a:("fixture",False))
    blob=secrets._PREFIX+"test"
    assert secrets.reveal(blob,"name")=="fixture"
    assert len(secrets._opened)==1
