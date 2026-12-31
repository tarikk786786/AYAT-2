"""Control only test-owned window identities; Win32/COM failures are explicit."""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import sys
from types import SimpleNamespace as NS
from unittest.mock import Mock

import pytest

from actions import window_control as w
from core import appidentity, screenview


@pytest.fixture
def windows(monkeypatch):
    monkeypatch.setattr(w,"_OS","Windows")
    monkeypatch.setattr(w.time,"sleep",lambda _:None)
    u=Mock()
    monkeypatch.setattr(w,"_user32",u,raising=False)
    monkeypatch.setattr(w,"ctypes",ctypes,raising=False)
    monkeypatch.setattr(w,"wintypes",wintypes,raising=False)
    for name,val in (("_SW_MINIMIZE",6),("_SW_MAXIMIZE",3),("_SW_RESTORE",9),("_SWP_NOZORDER",4),("_SWP_NOACTIVATE",16)):
        monkeypatch.setattr(w,name,val,raising=False)
    return u


@pytest.fixture
def rows(monkeypatch,windows):
    records=[{"pid":1,"hwnd":101,"product":"AYAT","process":"AYAT.exe","title":"AYAT"},
             {"pid":2,"hwnd":102,"product":"Microsoft Windows Operating System","process":"notepad.exe","title":"Notes"},
             {"pid":2,"hwnd":103,"product":"Microsoft Windows Operating System","process":"notepad.EXE","title":"More","minimized":True},
             {"pid":3,"hwnd":104,"product":"Music Player","process":"music.exe","title":"Song"}]
    monkeypatch.setattr(screenview,"taskbar_windows",lambda:records)
    monkeypatch.setattr(appidentity,"own_pids",lambda:{1})
    monkeypatch.setattr(appidentity,"running",lambda name:[NS(pid=2,is_self=False),NS(pid=1,is_self=True)] if name=="Notepad" else [])
    return records


def test_windows_of_never_touches_self_and_matches_title(rows):
    assert w._windows_of("")==rows[1:2]
    assert w._windows_of("Notepad")==rows[1:3]
    assert w._windows_of("Song")==rows[3:]
    assert w._windows_of("Music Player")==rows[3:]
    assert w._windows_of("music.exe")==rows[3:]
    assert w._windows_of("AYAT")==[]
    assert w._windows_of("???")==[]
    assert w._label(rows[1])=="notepad"
    assert w._label(rows[2])=="notepad"
    assert w._label(rows[3])=="Music Player"
    assert w._label({})=="the window"


def test_dispatch_requires_readback_for_all_target_windows(rows,monkeypatch):
    call=Mock(return_value=(True,"minimized"));monkeypatch.setattr(w,"_win_do",call)
    res=w.window_control({"action":"minimize","app":"Notepad"})
    assert res.startswith("status=done") and "windows=2" in res
    assert [c.args[1] for c in call.call_args_list]==[102,103]
    call.reset_mock();call.side_effect=[(True,"maximized"),(False,"maximized")]
    assert w.window_control({"action":"maximize","app":"Notepad"}).startswith("status=unverified")
    call.side_effect=None;call.return_value=(False,"on the left half")
    assert w.window_control({"action":"snap_left","app":"Notepad"}).startswith("status=failed")
    call.return_value=(False,"only one monitor")
    assert "only one monitor" in w.window_control({"action":"move_to_monitor","app":"Notepad"})
    call.side_effect=OSError("window vanished")
    assert "window vanished" in w.window_control({"action":"focus","app":"Notepad"})
    assert w.window_control({"action":"focus","app":"Unknown"}).startswith("status=failed")
    assert w.window_control({"action":"bogus"}).startswith("status=failed")
    assert "notepad (minimized)" in w.window_control({"action":"list"})


@pytest.mark.parametrize("action,iconic,zoomed,foreground,expected",[
    ("minimize",True,False,0,True),("minimize",False,False,0,False),
    ("maximize",False,True,0,True),("maximize",False,False,0,False),
    ("restore",False,False,0,True),("restore",True,False,0,False),("restore",False,True,0,False),
    ("focus",False,False,102,True),("focus",False,False,103,False)])
def test_native_state_readback(windows,monkeypatch,action,iconic,zoomed,foreground,expected):
    u=windows
    u.IsIconic.return_value=iconic
    u.IsZoomed.return_value=zoomed
    u.GetForegroundWindow.return_value=foreground
    raise_window=Mock();monkeypatch.setattr(appidentity,"raise_hwnd",raise_window)
    assert w._win_do(action,102)[0] is expected
    if action=="focus":
        raise_window.assert_called_once_with(102)
    else:
        u.ShowWindow.assert_called_once()


@pytest.mark.parametrize("action,area", [("snap_left",(0,0,500,700)),("snap_right",(500,0,1000,700))])
def test_snap_uses_visible_frame_and_detects_failed_placement(windows,monkeypatch,action,area):
    monkeypatch.setattr(w,"_work_area",lambda _:(0,0,1000,700))
    monkeypatch.setattr(w,"_frame_margins",lambda _:(7,2,7,7))
    place=Mock();monkeypatch.setattr(w,"_place",place)
    l,t,r,b=area
    monkeypatch.setattr(w,"_rect",lambda _:(l-7,t-2,r+7,b+7))
    assert w._win_do(action,102)[0]
    place.assert_called_once_with(102,area)
    monkeypatch.setattr(w,"_rect",lambda _:(0,0,50,50))
    assert not w._win_do(action,102)[0]


@pytest.mark.parametrize("zoomed,iconic",[(True,False),(False,True),(False,False)])
def test_place_restores_and_accounts_for_margins(windows,monkeypatch,zoomed,iconic):
    windows.IsZoomed.return_value=zoomed
    windows.IsIconic.return_value=iconic
    monkeypatch.setattr(w,"_frame_margins",lambda _:(7,2,7,7))
    w._place(102,(0,0,500,700))
    assert windows.ShowWindow.call_count==int(zoomed or iconic)
    assert windows.SetWindowPos.call_count==2
    assert windows.SetWindowPos.call_args.args==(102,None,-7,-2,514,709,20)


@pytest.mark.parametrize("monitor,target", [("next",2),("other",2),("second",2),("previous",2),("1",1),("2",2),("",2)])
def test_move_monitor_uses_relative_geometry(windows,monkeypatch,monitor,target):
    areas=[(0,0,1000,700),(1000,0,1800,600)]
    monkeypatch.setattr(w,"_monitors",lambda:areas)
    monkeypatch.setattr(w,"_rect",lambda _:(100,100,600,500))
    reads=iter([0,target-1]);monkeypatch.setattr(w,"_monitor_index",lambda *_:next(reads))
    windows.IsZoomed.return_value=True
    ok,msg=w._win_do("move_to_monitor",102,monitor)
    assert ok and str(target) in msg
    if target==1:
        windows.SetWindowPos.assert_not_called()
    else:
        assert windows.SetWindowPos.call_args.args[:6]==(102,None,1080,85,500,400)
        assert windows.ShowWindow.call_count==2


def test_monitor_lookup_bounds_and_unsupported(windows,monkeypatch):
    monkeypatch.setattr(w,"_rect",lambda _:(1010,0,1200,200))
    areas=[(0,0,1000,700),(1000,0,1800,600)]
    assert w._monitor_index(102,areas)==1
    assert w._monitor_index(102,[(0,0,100,100)])==0
    monkeypatch.setattr(w,"_monitors",lambda:areas)
    assert not w._win_do("move_to_monitor",102,"9")[0]
    monkeypatch.setattr(w,"_monitors",lambda:areas[:1])
    assert not w._win_do("move_to_monitor",102,"next")[0]
    assert not w._win_do("bogus",102)[0]


def test_rect_and_margins_use_win32_readback(windows,monkeypatch):
    def rect(h,ptr):
        r=ptr._obj
        r.left,r.top,r.right,r.bottom=0,10,100,200
        return 1
    windows.GetWindowRect.side_effect=rect
    assert w._rect(102)==(0,10,100,200)
    monkeypatch.setattr(w,"_dwm",None,raising=False)
    assert w._frame_margins(102)==(0,0,0,0)
    def frame(h,mode,ptr,size):
        r=ptr._obj;r.left,r.top,r.right,r.bottom=7,12,93,193
        return 0
    dwm=Mock();dwm.DwmGetWindowAttribute.side_effect=frame
    monkeypatch.setattr(w,"_dwm",dwm)
    assert w._frame_margins(102)==(7,2,7,7)
    dwm.DwmGetWindowAttribute.side_effect=None;dwm.DwmGetWindowAttribute.return_value=1
    assert w._frame_margins(102)==(0,0,0,0)
    windows.GetWindowRect.side_effect=None;windows.GetWindowRect.return_value=0
    with pytest.raises(OSError,match="geometry"):
        w._rect(102)


class Volume:
    def __init__(self, *, accept=True):
        self.muted=False;self.level=.5;self.accept=accept
    def SetMute(self,value,_):
        if self.accept:self.muted=bool(value)
    def SetMasterVolume(self,value,_):
        if self.accept:self.level=value
    def GetMute(self):return self.muted
    def GetMasterVolume(self):return self.level


@pytest.fixture
def sessions(monkeypatch,windows):
    a,b,own=Volume(),Volume(),Volume()
    def session(pid,volume,name="music.exe"):
        return NS(Process=NS(pid=pid,name=lambda:name),SimpleAudioVolume=volume)
    provider=NS(GetAllSessions=lambda:[session(1,own),session(2,a),session(3,b),NS(Process=None)])
    monkeypatch.setitem(sys.modules,"pycaw.pycaw",NS(AudioUtilities=provider))
    monkeypatch.setitem(sys.modules,"pycaw",NS(pycaw=NS(AudioUtilities=provider)))
    monkeypatch.setattr(appidentity,"running",lambda _:[])
    monkeypatch.setattr(appidentity,"own_pids",lambda:{1})
    return a,b,own


def test_app_volume_validates_every_session_and_excludes_self(sessions):
    a,b,own=sessions
    assert w._app_volume("music","80%").startswith("status=done")
    assert a.level==b.level==.8 and own.level==.5
    assert w._app_volume("music","mute").startswith("status=done")
    assert a.muted and b.muted and not own.muted
    assert w._app_volume("music","unmute").startswith("status=done")
    assert not a.muted and not b.muted
    b.accept=False
    assert w._app_volume("music","20").startswith("status=unverified")
    assert a.level==.2 and b.level==.8
    for invalid in ("","bad","inf","nan"):
        assert w._app_volume("music",invalid).startswith("status=ask")
    assert w._app_volume("???","20").startswith("status=ask")
    assert w._app_volume("unknown","20").startswith("status=failed")


def test_bulk_close_requires_confirmation_no_self_or_kept_apps(rows,monkeypatch):
    from core import confirm
    from actions import computer_control
    consent=Mock(return_value="pending");monkeypatch.setattr(confirm,"request",consent)
    close=Mock(return_value="closed");monkeypatch.setattr(computer_control,"_close_app",close)
    assert w.window_control({"action":"close_others","keep":"Music Player"})=="pending"
    close.assert_not_called()
    req=consent.call_args.kwargs
    assert req["title"]=="Close 1 apps" and "notepad" in req["detail"] and "AYAT" not in req["detail"]
    req["run"]()
    close.assert_called_once_with("notepad")
    assert w._close_others(["notepad","Music Player"]).startswith("status=done")


@pytest.mark.skipif(sys.platform!="win32",reason="Actual Win32 API, requires Windows runner")
def test_real_windows_monitor_and_geometry():
    # Use a hidden test-owned Win32 window, never manipulate an owner app.
    u=ctypes.WinDLL("user32",use_last_error=True)
    u.CreateWindowExW.argtypes=[wintypes.DWORD,wintypes.LPCWSTR,wintypes.LPCWSTR,wintypes.DWORD,
        ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,wintypes.HWND,wintypes.HMENU,wintypes.HINSTANCE,wintypes.LPVOID]
    u.CreateWindowExW.restype=wintypes.HWND
    u.DestroyWindow.argtypes=[wintypes.HWND]
    hwnd=u.CreateWindowExW(0,"STATIC","AYAT QA hidden window",0x80000000,20,20,160,100,None,None,None,None)
    assert hwnd
    try:
        l,t,r,b=w._rect(hwnd)
        assert r-l==160 and b-t==100
        assert w._monitors()
        l,t,r,b=w._work_area(hwnd)
        assert r>l and b>t
        assert len(w._frame_margins(hwnd))==4
    finally:
        assert u.DestroyWindow(hwnd)
