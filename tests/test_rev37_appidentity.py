"""Process safety using synthetic process records, never closing a live process."""
from types import SimpleNamespace
from unittest.mock import Mock

import psutil
import pytest

from core import appidentity as a


@pytest.fixture
def processes(monkeypatch):
    monkeypatch.setattr(a,"_PSUTIL",True)
    monkeypatch.setattr(a,"_OS","Windows")
    monkeypatch.setattr(a,"_ancestor_pids",lambda:{12})
    monkeypatch.setattr(a,"own_pids",lambda:{12,13})
    monkeypatch.setattr(a,"self_exes",lambda:{"assistant"})
    monkeypatch.setattr(a,"own_exes",lambda:{"assistant"})
    monkeypatch.setattr(a,"_own_stem",lambda:"assistant")
    monkeypatch.setattr(a,"_windows_by_pid",lambda:{7:["Fixture document"],9:["Editor temp"],11:["Fixture private title"]})
    clock=[10.]
    monkeypatch.setattr(a.time,"monotonic",lambda:clock[0])
    monkeypatch.setattr(a.time,"sleep",lambda seconds:clock.__setitem__(0,clock[0]+seconds))
    monkeypatch.setattr(a,"_post_close_windows",lambda _:0)
    def process(pid,name,exe="external"):
        return SimpleNamespace(info={"pid":pid,"name":name,"exe":exe})
    monkeypatch.setattr(a.psutil,"process_iter",lambda _: [
        process(7,"editor.exe"),process(9,"editorPreview.exe"),
        process(11,"browser.exe"),process(12,"editor.exe"),process(13,"assistant.exe","assistant"),
        process(14,"assistant.exe",None),process(None,"unknown"),
    ])
    return clock


def test_rank_and_protect_process_matches(processes):
    matches=a.running("editor")
    assert [m.pid for m in matches]==[7,9]
    assert matches[0].score>matches[1].score
    assert matches[0].label=="editor" and "Fixture document" not in matches[0].label
    full=a.running("editor",include_self=True)
    assert any(m.pid==12 and m.is_self for m in full)
    assert a.running("assistant")==[]
    assert [m.pid for m in a.running("assistant",include_self=True)]==[13,14]
    assert a.running("wp")==[]


def test_title_match_and_enumeration_failure(processes,monkeypatch):
    assert [m.pid for m in a.running("Fixture private title")]==[11]
    monkeypatch.setattr(a.psutil,"process_iter",Mock(side_effect=OSError("denied")))
    assert a.running("editor")==[]


def test_new_launch_skips_existing_process_and_helper(processes,monkeypatch):
    old=a.Match(7,"editor.exe",100,False)
    helper=a.Match(50,"assistant.exe",100,True)
    new=a.Match(60,"editor.exe",100,False)
    monkeypatch.setattr(a,"running",Mock(side_effect=[[old,helper],[old,new]]))
    assert a.wait_for_launch("editor",{7},timeout=1,poll=.25)==new
    monkeypatch.setattr(a,"running",lambda *a,**k:[old,helper])
    assert a.wait_for_launch("editor",{7},timeout=.5,poll=.25) is None


def test_close_self_and_uninspectable_refused(processes,monkeypatch):
    target=Mock()
    factory=Mock(return_value=target)
    monkeypatch.setattr(a.psutil,"Process",factory)
    assert not a.request_close(a.Match(12,"editor.exe",100,True))[0]
    assert not a.request_close(a.Match(13,"editor.exe",100,False))[0]
    factory.assert_not_called()
    target.exe.side_effect=psutil.AccessDenied(7)
    assert not a.request_close(a.Match(70007,"editor.exe",100,False))[0]
    target.terminate.assert_not_called()


def test_close_reuses_inspected_handle_and_checks_exit(processes,monkeypatch):
    target=Mock()
    target.exe.return_value="external"
    target.is_running.side_effect=[True,True,False]
    target.status.return_value=psutil.STATUS_RUNNING
    factory=Mock(return_value=target)
    monkeypatch.setattr(a.psutil,"Process",factory)
    assert a.request_close(a.Match(70007,"editor.exe",100,False))==(True,"")
    factory.assert_called_once_with(70007)
    target.terminate.assert_called_once()


def test_inspection_failure_is_not_success(processes,monkeypatch):
    target=Mock()
    target.exe.return_value="external"
    target.is_running.return_value=True
    target.status.side_effect=psutil.AccessDenied(7)
    monkeypatch.setattr(a.psutil,"Process",lambda _:target)
    closed,detail=a.request_close(a.Match(70007,"editor.exe",100,False))
    assert not closed and "could not be inspected" in detail


def test_pid_disappeared_not_terminated(processes,monkeypatch):
    target=Mock()
    target.exe.return_value="external"
    target.is_running.return_value=False
    monkeypatch.setattr(a.psutil,"Process",lambda _:target)
    assert not a.request_close(a.Match(70007,"editor.exe",100,False))[0]
    target.terminate.assert_not_called()


def test_polite_close_timeout_no_force_kill(processes,monkeypatch):
    target=Mock()
    target.exe.return_value="external"
    target.is_running.return_value=True
    target.status.return_value=psutil.STATUS_RUNNING
    monkeypatch.setattr(a.psutil,"Process",lambda _:target)
    closed,reason=a.request_close(a.Match(70007,"editor.exe",100,False),timeout=.3)
    assert not closed and "still running" in reason
    target.terminate.assert_called_once()
    target.kill.assert_not_called()


def test_linux_focus_adapter_fallback(processes,monkeypatch):
    monkeypatch.setattr(a,"_OS","Linux")
    run=Mock(side_effect=[FileNotFoundError(),Mock(returncode=0)])
    monkeypatch.setattr(a.subprocess,"run",run)
    assert a.focus(a.Match(7,"editor.exe",100,False,["Fixture"]))
    assert run.call_args.args[0]==["wmctrl","-a","Fixture"]
    run.side_effect=FileNotFoundError()
    assert not a.focus(a.Match(7,"editor.exe",100,False,["Fixture"]))
