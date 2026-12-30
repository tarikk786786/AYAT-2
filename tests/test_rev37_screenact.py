"""Actuate an artificial desktop, verifying no input crosses refused targets."""
from unittest.mock import Mock

import pytest

from core import screenact as s, screenview as v


@pytest.fixture
def surface(monkeypatch):
    gui=Mock()
    gui.size.return_value=(1000,800)
    gui.FAILSAFE_POINTS=[(0,0)]
    pos=[0,0]
    gui.moveTo.side_effect=lambda x,y,**kw:pos.__setitem__(slice(None),[x,y])
    gui.position.side_effect=lambda:tuple(pos)
    monkeypatch.setattr(s,"pyautogui",gui)
    monkeypatch.setattr(s,"_HAS_PYAUTOGUI",True)
    monkeypatch.setattr(s,"_support",False)
    monkeypatch.setattr(s,"_OS","linux")
    monkeypatch.setattr(s.time,"sleep",lambda _:None)
    monkeypatch.setattr(v,"virtual_rect",lambda:{"left":-1000,"top":0,"width":2000,"height":800})
    monkeypatch.setattr(v,"ensure_per_monitor_dpi",lambda:None)
    monkeypatch.setattr(v,"window_pid_at",lambda *_:123)
    monkeypatch.setattr(v,"foreground_pid",lambda:123)
    monkeypatch.setattr(v,"is_own_pid",lambda pid:pid==999)
    monkeypatch.setattr(s,"_occluding_process",lambda _:"editor.exe")
    return gui


def element(**kw):
    params=dict(eid=1,role=v.ROLE_EDIT,name="Fixture",value="",left=20,top=30,width=80,height=40)
    return v.Element(**dict(params,**kw))


@pytest.mark.parametrize("target",[
    s.Point(1000,100),element(width=0),element(enabled=False),element(left=1100)])
def test_invalid_targets_never_click(surface,target):
    assert not s.click(target)
    surface.click.assert_not_called()


def test_secondary_monitor_and_held_modifiers(surface):
    act=s.click(s.Point(-500,100),hold=("ctrl","shift","invalid"),expect_process="editor")
    assert act.ok and act.point==(-500,100)
    surface.keyDown.assert_any_call("ctrl")
    surface.keyDown.assert_any_call("shift")
    assert surface.keyUp.call_args_list[0].args==("shift",)
    assert surface.keyUp.call_args_list[1].args==("ctrl",)
    surface.click.assert_called_once()


def test_refuse_occluding_process(surface):
    result=s.click(element(),expect_process="browser.exe")
    assert not result.ok and "something may be covering" in result.error
    surface.click.assert_not_called()


def test_click_partial_modifier_failure_never_leaves_key_down(surface):
    surface.keyDown.side_effect=[None,RuntimeError("input blocked")]
    assert not s.click(element(),hold=("ctrl","shift"))
    surface.keyUp.assert_called_once_with("ctrl")
    surface.click.assert_not_called()


def test_release_modifiers_on_click_failure(surface):
    surface.click.side_effect=RuntimeError("blocked")
    assert not s.double_click(element(),hold=("ctrl",))
    surface.keyUp.assert_called_once_with("ctrl")


def test_misplaced_cursor_never_clicks(surface):
    surface.position.side_effect=None
    surface.position.return_value=(0,0)
    assert not s.click(element())
    surface.click.assert_not_called()


def test_accessibility_self_protection(surface,monkeypatch):
    monkeypatch.setattr(v,"window_pid_at",lambda *_:999)
    assert not s.click(element())
    assert not s.set_value(element(),50)
    assert not s.drag(s.Point(20,20),s.Point(30,30))
    assert not s.scroll(target=element())
    surface.click.assert_not_called()
    surface.mouseDown.assert_not_called()
    surface.scroll.assert_not_called()


def test_drag_release_even_on_driver_failure(surface):
    # Bypass cursor placement to isolate the driver error during dragging.
    surface.moveTo.side_effect=RuntimeError("drag error")
    with pytest.MonkeyPatch.context() as m:
        m.setattr(s,"_place",lambda *_:None)
        assert not s.drag(s.Point(10,10),s.Point(30,30))
    surface.mouseDown.assert_called_once_with(button="left")
    surface.mouseUp.assert_called_once_with(button="left")


def test_successful_drag_and_hover(surface):
    assert s.hover(element()).ok
    result=s.drag(s.Point(10,10),s.Point(40,40),duration=.1)
    assert result.ok and result.point==(40,40)
    assert surface.position()==(40,40)
    surface.mouseUp.assert_called_once_with(button="left")


@pytest.mark.parametrize("direction,amount,method,units",[("up",30,"scroll",20),("down",3,"scroll",-3),("left",5,"hscroll",-5),("right",1,"hscroll",1)])
def test_scroll_clamps_wheel(surface,direction,amount,method,units):
    assert s.scroll(direction,amount,target=element()).ok
    getattr(surface,method).assert_called_once_with(units)


@pytest.mark.parametrize("osname,raw,expected",[("mac","ctrl","command"),("mac","win","command"),("linux","cmd","ctrl"),("windows","return","enter"),("mac","macctrl","ctrl"),("linux","pgdn","pagedown")])
def test_key_aliases(surface,monkeypatch,osname,raw,expected):
    monkeypatch.setattr(s,"_OS",osname)
    assert s.normalise_key(raw)==expected


def test_press_chord_and_keyboard_guard(surface,monkeypatch):
    assert s.press("control + shift + s",presses=2).ok
    assert surface.hotkey.call_count==2
    surface.hotkey.assert_called_with("ctrl","shift","s",interval=s.CHORD_GAP_S)
    assert s.press("return").ok
    surface.press.assert_called_once_with("enter")
    assert not s.press("")
    monkeypatch.setattr(v,"foreground_pid",lambda:999)
    assert not s.press("ctrl+a")
    assert surface.hotkey.call_count==2


def test_protected_field_and_focus_after_click(surface,monkeypatch):
    delivery=Mock(return_value=("unicode",""))
    monkeypatch.setattr(s,"_deliver_text",delivery)
    assert not s.type_text("secret",target=element(protected=True))
    surface.click.assert_not_called()
    monkeypatch.setattr(v,"foreground_pid",lambda:999)
    assert not s.type_text("fixture",target=element())
    delivery.assert_not_called()


def test_typing_without_target_never_clears(surface,monkeypatch):
    monkeypatch.setattr(s,"_deliver_text",lambda _:("unicode",""))
    result=s.type_text("नमस्ते",clear_first=True)
    assert result.ok and result.warnings
    surface.hotkey.assert_not_called()
    surface.press.assert_not_called()


def test_clear_requires_success_before_typing(surface,monkeypatch):
    delivery=Mock(return_value=("unicode",""))
    monkeypatch.setattr(s,"_deliver_text",delivery)
    monkeypatch.setattr(s,"press",lambda _:s.Act(False,"press",error="blocked"))
    assert not s.type_text("fixture",target=element(),clear_first=True)
    delivery.assert_not_called()


def test_explicit_field_clear_and_type(surface,monkeypatch):
    monkeypatch.setattr(s,"_deliver_text",lambda _:("unicode",""))
    assert s.type_text("fixture",target=element(),clear_first=True).ok
    surface.hotkey.assert_called_with("ctrl","a",interval=s.CHORD_GAP_S)
    surface.press.assert_called_with("delete")


def test_unicode_delivery_fallback(surface,monkeypatch):
    monkeypatch.setattr(s,"_type_linux",lambda _:"xdotool missing")
    monkeypatch.setattr(s,"_paste",lambda _:"clipboard missing")
    assert s._deliver_text("hello")[0].startswith("key presses")
    assert s._deliver_text("नमस्ते")==("","xdotool missing; clipboard missing")
    monkeypatch.setattr(s,"_paste",lambda _:None)
    assert s._deliver_text("नमस्ते")==("clipboard","")
    monkeypatch.setattr(s,"_type_linux",lambda _:None)
    assert s._deliver_text("नमस्ते")==("unicode input","")


def test_support_not_available(surface,monkeypatch):
    monkeypatch.setattr(s,"_support",Mock(can_control_input=False,notes=["restricted session"]))
    assert not s.click(element())
    assert not s.press("enter")
    assert not s.type_text("test")
    surface.click.assert_not_called()
    monkeypatch.setattr(s,"_HAS_PYAUTOGUI",False)
    assert "not installed" in s.available()[1]


def test_text_landed_and_matching():
    assert s.text_landed(" Hello  WORLD ","search hello world results")
    assert not s.text_landed("","anything")
    assert s._holds_words(["opera","gx"],["opera","gx"])
    assert s._holds_words(["operagx"],["opera","gx"])
    assert not s._holds_words(["operating"],["opera"])
    assert s._differs("editor.exe","browser.exe")
    assert not s._differs("editor.exe","Editor")
