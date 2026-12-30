"""Browser sessions against an in-memory Playwright boundary, not a user browser."""
import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from actions import browser_control as b


@pytest.fixture
def session(monkeypatch):
    monkeypatch.setattr(b,"_resolve_browser",lambda _:{"engine":"chromium","exe":None,"channel":"chrome"})
    monkeypatch.setattr(b,"PlaywrightTimeout",TimeoutError,raising=False)
    async def no_sleep(_): pass
    monkeypatch.setattr(b.asyncio,"sleep",no_sleep)
    sess=b._BrowserSession("chrome")
    page=Mock()
    page.url="about:blank"
    page.is_closed.return_value=False
    def navigate(url,**kw): page.url=url
    page.goto=AsyncMock(side_effect=navigate)
    page.click=AsyncMock()
    page.inner_text=AsyncMock(return_value="fixture page")
    page.mouse.wheel=AsyncMock()
    page.keyboard.press=AsyncMock()
    page.screenshot=AsyncMock()
    page.go_back=AsyncMock()
    page.go_forward=AsyncMock()
    page.reload=AsyncMock()
    page.close=AsyncMock()
    locator=Mock()
    locator.first=locator
    locator.count=AsyncMock(return_value=1)
    locator.clear=AsyncMock()
    locator.type=AsyncMock()
    locator.click=AsyncMock()
    for method in ("locator","get_by_role","get_by_text","get_by_placeholder","get_by_label"):
        getattr(page,method).return_value=locator
    ctx=Mock()
    ctx.pages=[page]
    ctx.new_page=AsyncMock(return_value=page)
    ctx.close=AsyncMock()
    page.context=ctx
    sess._context=ctx
    sess._page=page
    return sess,page,locator,ctx


def test_navigation_reads_actual_url(session):
    s,p,_,_=session
    assert asyncio.run(s.go_to("example.org")).startswith("status=done")
    assert p.url=="https://example.org"
    p.goto.side_effect=RuntimeError("network lost")
    result=asyncio.run(s.go_to("other.example"))
    assert result.startswith("status=failed")
    assert p.url=="https://example.org"


def test_navigation_blank_retry(session):
    s,p,_,ctx=session
    p.goto.side_effect=TimeoutError("offline")
    assert asyncio.run(s.go_to("example.org")).startswith("status=failed")
    assert p.goto.await_count==2
    ctx.new_page.assert_awaited_once()


def test_separate_profile_is_disclosed(session):
    s,p,_,_=session
    s.profile_kind="separate"
    result=asyncio.run(s.go_to("example.org"))
    assert result.startswith("status=unverified") and "profile=separate" in result


def test_search_encodes_query(session):
    s,p,_,_=session
    asyncio.run(s.search("a & b + हिन्दी"))
    assert "a+%26+b+%2B+" in p.url


@pytest.mark.parametrize("selector,text",[(None,"Save"),("#send",None)])
def test_click(session,selector,text):
    s,p,loc,_=session
    assert "Clicked" in asyncio.run(s.click(selector,text))
    if text: loc.click.assert_awaited_once()
    else: p.click.assert_awaited_once_with("#send",timeout=8000)


def test_click_and_type_errors(session):
    s,p,loc,_=session
    assert asyncio.run(s.click()).startswith("status=failed")
    p.click.side_effect=TimeoutError("missing")
    assert asyncio.run(s.click("#missing")).startswith("status=failed")
    loc.type.side_effect=RuntimeError("disabled")
    assert "Type error" in asyncio.run(s.type_text("#missing","x"))


def test_form_and_typing(session):
    s,p,loc,_=session
    assert asyncio.run(s.type_text("#search","fixture")).startswith("status=done")
    loc.clear.assert_awaited_once()
    loc.type.assert_awaited_with("fixture",delay=50)
    assert asyncio.run(s.fill_form({"#age":22,"#name":"Test"}))=="Form filled: ✓ #age, ✓ #name"
    loc.type.side_effect=RuntimeError("blocked")
    assert "✗ #age" in asyncio.run(s.fill_form({"#age":22}))


def test_semantic_locator_fallback(session):
    s,p,loc,_=session
    assert "button" in asyncio.run(s.smart_click("Save"))
    assert "placeholder" in asyncio.run(s.smart_type("Name","Fixture"))
    loc.count.return_value=0
    loc.click.side_effect=RuntimeError("not found")
    assert "Could not find element" in asyncio.run(s.smart_click("absent"))
    assert "Could not find input" in asyncio.run(s.smart_type("absent","x"))


def test_read_scroll_press_history(session):
    s,p,_,_=session
    assert asyncio.run(s.get_text())=="fixture page"
    assert asyncio.run(s.get_url())=="about:blank"
    assert "Scrolled up" in asyncio.run(s.scroll("up",123))
    p.mouse.wheel.assert_awaited_once_with(0,-123)
    assert asyncio.run(s.press("Enter"))=="Pressed: Enter"
    p.keyboard.press.assert_awaited_once_with("Enter")
    assert "Navigated back" in asyncio.run(s.back())
    assert "Navigated forward" in asyncio.run(s.forward())
    assert "Page reloaded" in asyncio.run(s.reload())
    p.inner_text.return_value="a"*5000
    assert len(asyncio.run(s.get_text()))==4000


def test_tabs_and_close(session):
    s,p,_,ctx=session
    assert asyncio.run(s.new_tab())=="New tab opened."
    assert asyncio.run(s.close_tab())=="Tab closed."
    p.close.assert_awaited_once()
    ctx.pages=[]
    assert asyncio.run(s.close_tab())=="Tab closed."
    assert asyncio.run(s.close_tab())=="No active tab to close."
    assert asyncio.run(s.close_browser())=="chrome closed."
    assert s._context is None and s._page is None


def test_screenshot_confined(session,tmp_path,monkeypatch):
    s,p,_,_=session
    home=tmp_path/"home";home.mkdir()
    monkeypatch.setattr(Path,"home",lambda:home)
    target=home/"Desktop"/"shot.png"
    assert "Screenshot saved" in asyncio.run(s.screenshot(str(target)))
    p.screenshot.assert_awaited_once_with(path=str(target),full_page=False)
    result=asyncio.run(s.screenshot(str(tmp_path/"out.png")))
    assert result.startswith("status=failed")
    assert p.screenshot.await_count==1


@pytest.mark.parametrize("running,fail_first,kind",[(False,False,"real"),(True,False,"separate"),(False,True,"separate")])
def test_chromium_profile_choice(session,tmp_path,monkeypatch,running,fail_first,kind):
    s,p,_,ctx=session
    s._context=None
    monkeypatch.setattr(Path,"home",lambda:tmp_path)
    monkeypatch.setattr(b,"_real_profile_dir",lambda _:str(tmp_path/"real"))
    monkeypatch.setattr(b.appidentity,"running",lambda _:[1] if running else [])
    launch=AsyncMock(return_value=ctx)
    if fail_first: launch.side_effect=[RuntimeError("locked"),ctx]
    s._pw=SimpleNamespace(chromium=SimpleNamespace(launch_persistent_context=launch))
    asyncio.run(s._launch())
    assert s.profile_kind==kind
    assert s._page is p
    expected=tmp_path/("real" if kind=="real" else ".jarvis_profiles/chrome")
    assert launch.await_args.args[0]==str(expected)


def test_native_browser_launch_is_unverified(monkeypatch):
    monkeypatch.setattr(b,"_OS","Linux")
    popen=Mock()
    monkeypatch.setattr(b.subprocess,"Popen",popen)
    assert b._open_native("example.org",None).startswith("status=unverified")
    assert popen.call_args.args[0]==["xdg-open","https://example.org"]
    popen.side_effect=OSError("no xdg")
    monkeypatch.setattr(b.webbrowser,"open",lambda _:False)
    assert b._open_native("example.org",None).startswith("status=failed")


def test_registry_alias_lifecycle(monkeypatch):
    fake=Mock()
    monkeypatch.setattr(b,"_BrowserSession",lambda _:fake)
    r=b._SessionRegistry()
    assert not r.has()
    assert r.get("google chrome") is fake
    assert r.has("google-chrome")
    assert r.switch("chrome")=="Active browser → chrome"
    fake.start.assert_called_once()
    assert "active" in r.list_sessions()
    r.note_native_url("https://example.org")
    assert r.pop_native_url()=="https://example.org" and r.pop_native_url()==""
    assert r.close_one("google chrome")=="chrome closed."
    fake.close.assert_called_once()
    assert not r.has()
    assert "No active" in r.list_sessions()


def test_dispatch_native_and_unknown(monkeypatch):
    registry=b._SessionRegistry()
    monkeypatch.setattr(b,"_registry",registry)
    native=Mock(return_value="status=unverified url=fixture")
    monkeypatch.setattr(b,"_open_native",native)
    monkeypatch.setattr(registry,"get",Mock(side_effect=AssertionError("unexpected browser launch")))
    assert b.browser_control({"action":"invalid"}).startswith("status=failed")
    assert b.browser_control({"action":"search","query":"a & b"}).startswith("status=unverified")
    assert "a+%26+b" in native.call_args.args[0]
    assert "a+%26+b" in registry.pop_native_url()
    assert b.browser_control({"action":"close","browser":"chrome"}).startswith("status=failed")
