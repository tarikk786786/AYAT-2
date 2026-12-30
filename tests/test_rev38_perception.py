"""Accessibility adapter and fallback tests on synthetic desktop controls."""
from types import SimpleNamespace as NS
from unittest.mock import Mock
from dataclasses import replace

import pytest
from core import screenview as v


def element(eid=1,**kw):
    defaults=dict(role=v.ROLE_BUTTON,name="Fixture",value="",left=5,top=5,width=100,height=35)
    return v.Element(eid,**dict(defaults,**kw))


@pytest.fixture
def reading(monkeypatch):
    monkeypatch.setattr(v,"_OS","windows")
    monkeypatch.setattr(v,"_HAS_PYWINAUTO",True)
    monkeypatch.setattr(v,"_HAS_OCR",True)
    monkeypatch.setattr(v,"ensure_per_monitor_dpi",lambda:None)
    monkeypatch.setattr(v,"_physical_to_logical",lambda:1)
    monkeypatch.setattr(v,"_logical_screen",lambda:(0,0,1000,800))
    monkeypatch.setattr(v,"_foreground",lambda:("Fixture Editor","Document",123,1))
    monkeypatch.setattr(v,"all_windows",lambda:[("Fixture Editor","Document")])
    monkeypatch.setattr(v,"_foreground_rect",lambda *_:(0,0,1000,800))
    monkeypatch.setattr(v,"_is_own_window",lambda _:False)
    monkeypatch.setattr(v,"_is_slow",lambda _:False)
    monkeypatch.setattr(v,"_mark_slow",Mock())
    monkeypatch.setattr(v,"monitor_rect",lambda _:{"left":0,"top":0,"width":1000,"height":800})
    monkeypatch.setattr(v,"_digest_pixels",lambda:"pixel-fixture")
    scan=Mock(return_value=[element(i,name=f"Button {i}") for i in range(v.THIN_INTERACTABLE+1)])
    ocr=Mock(return_value=[element(role=v.ROLE_TEXT,name="recognized text")])
    monkeypatch.setattr(v,"_scan_windows",scan)
    monkeypatch.setattr(v,"_scan_ocr",ocr)
    return scan,ocr


def test_read_tree_preferred_over_ocr(reading):
    scan,ocr=reading
    view=v.look()
    assert view.source=="uia" and not view.degraded
    assert len(view.elements)==v.THIN_INTERACTABLE+1
    assert view.digest and view.stable_digest and view.windows
    ocr.assert_not_called()


def test_self_window_never_scanned(reading,monkeypatch):
    monkeypatch.setattr(v,"_is_own_window",lambda _:True)
    view=v.look()
    assert view.source=="self" and view.degraded
    reading[0].assert_not_called();reading[1].assert_not_called()


@pytest.mark.parametrize("error,reason",[(TimeoutError(),"budget"),(PermissionError("permission denied"),"permission denied"),(RuntimeError("driver unavailable"),"driver unavailable")])
def test_ocr_fallback_on_accessibility_error(reading,error,reason):
    scan,ocr=reading
    scan.side_effect=error
    view=v.look()
    assert view.source=="ocr" and view.degraded and reason in view.reason
    assert view.elements[0].name=="recognized text"
    ocr.assert_called_once()
    if isinstance(error,TimeoutError): v._mark_slow.assert_called_once()


def test_partial_tree_kept(reading):
    scan,ocr=reading
    scan.side_effect=v.PartialScan(scan.return_value)
    view=v.look()
    assert view.source=="uia" and not view.degraded and "part way" in view.reason
    ocr.assert_not_called()


def test_salvage_and_no_ocr(reading):
    scan,ocr=reading
    scan.return_value=[element(role=v.ROLE_TEXT,name="thin tree")]
    view=v.look(allow_ocr=False)
    assert view.degraded and view.source=="uia" and view.elements==scan.return_value
    ocr.assert_not_called()
    scan.return_value=[]
    view=v.look(allow_ocr=False)
    assert view.source=="none" and view.digest=="pixel-fixture"


def test_slow_window_skips_repeating_native_call(reading,monkeypatch):
    monkeypatch.setattr(v,"_is_slow",lambda _:True)
    view=v.look()
    assert view.source=="ocr" and "too slow" in view.reason
    reading[0].assert_not_called()


def test_ocr_failure_returns_degraded_view(reading):
    reading[0].return_value=[]
    reading[1].side_effect=RuntimeError("OCR failed")
    view=v.look()
    assert view.source=="none" and view.degraded and "OCR also failed" in view.reason


def test_macos_and_linux_tree_dispatch(reading,monkeypatch):
    scan,ocr=reading
    native=Mock(return_value=(scan.return_value,"Title"))
    monkeypatch.setattr(v,"_OS","mac")
    monkeypatch.setattr(v,"_HAS_PYOBJC",True)
    monkeypatch.setattr(v,"_scan_mac",native)
    assert v.look().source=="ax"
    monkeypatch.setattr(v,"_OS","linux")
    monkeypatch.setattr(v,"_HAS_ATSPI",True)
    monkeypatch.setattr(v,"_scan_linux",Mock(return_value=scan.return_value))
    assert v.look().source=="atspi"
    ocr.assert_not_called()


def uia(**kw):
    defaults=dict(rectangle=NS(left=10,top=20,right=110,bottom=50),visible=True,name="Fixture input",
                  control_type="Edit",enabled=True,element=NS(CurrentIsPassword=False),rich_text="fixture value")
    return NS(**dict(defaults,**kw))


def test_uia_geometry_and_value():
    el=v._element_from_uia(uia(),3,2,.5)
    assert el.rect==(5,10,50,15) and el.value=="fixture value" and el.role==v.ROLE_EDIT


@pytest.mark.parametrize("info",[
    uia(rectangle=None),uia(rectangle=NS(left=0,top=0,right=1,bottom=1)),
    uia(visible=False),uia(control_type="Pane",name="",rich_text="")])
def test_uia_ignores_unusable_controls(info):
    assert v._element_from_uia(info,1,2,1) is None


def test_uia_password_guard_before_value_read(monkeypatch):
    value=Mock(return_value="private fixture")
    monkeypatch.setattr(v,"_uia_value",value)
    el=v._element_from_uia(uia(element=NS(CurrentIsPassword=True)),1,0,1)
    assert el.protected and el.value==""
    value.assert_not_called()
    class Unreadable:
        @property
        def CurrentIsPassword(self): raise RuntimeError("COM interrupted")
    el=v._element_from_uia(uia(element=Unreadable()),1,0,1)
    assert el.protected and el.value==""
    value.assert_not_called()


def ax_fixture(monkeypatch,**kw):
    fields=dict(AXRole="AXTextField",AXTitle="Fixture",AXPosition=NS(x=10,y=20),
                AXSize=NS(width=100,height=30),AXValue="fixture text",AXEnabled=True,AXFocused=True)
    fields.update(kw)
    asked=Mock(side_effect=lambda AS,node,name:fields.get(name))
    monkeypatch.setattr(v,"_ax_attr",asked)
    api=NS(AXValueGetValue=lambda value,kind,result:(True,value),
           kAXValueCGPointType=1,kAXValueCGSizeType=2)
    return api,asked


def test_ax_secure_field_does_not_query_secret(monkeypatch):
    api,asked=ax_fixture(monkeypatch,AXSubrole="AXSecureTextField")
    el,_=v._element_from_ax(api,object(),1,0)
    assert el.protected and not el.value
    assert all(c.args[2]!="AXValue" for c in asked.call_args_list)


@pytest.mark.parametrize("value,checked",[(0,False),(1,True),(True,True)])
def test_ax_checkbox_state(monkeypatch,value,checked):
    api,_=ax_fixture(monkeypatch,AXRole="AXCheckBox",AXValue=value)
    el,_=v._element_from_ax(api,object(),1,0)
    assert el.checked is checked


def test_atspi_values_and_states():
    api=NS(DESKTOP_COORDS=0,STATE_ENABLED=1,STATE_SENSITIVE=2,STATE_FOCUSED=3,STATE_SHOWING=4)
    node=Mock()
    node.getRoleName.return_value="text"
    node.name=""
    node.description="Fixture input"
    node.queryComponent.return_value.getExtents.return_value=NS(x=4,y=5,width=100,height=30)
    node.queryText.return_value.getText.return_value="fixture content"
    node.getState.return_value.contains.side_effect=lambda state:state in (1,3,4)
    el=v._element_from_atspi(api,node,1,0)
    assert el.name=="Fixture input" and el.value=="fixture content" and el.focused and el.enabled
    node.getRoleName.return_value="password text"
    node.queryText.reset_mock()
    el=v._element_from_atspi(api,node,1,0)
    assert el.protected and not el.value
    node.queryText.assert_not_called()
    node.getState.return_value.contains.side_effect=lambda state:False
    assert v._element_from_atspi(api,node,1,0) is None


def test_digest_observes_checkbox_and_selection_without_coordinates():
    el=element(checked=False,selected=False)
    key=v._digest_elements("Editor","Doc",[el])
    assert key!=v._digest_elements("Editor","Doc",[replace(el,checked=True)])
    assert key!=v._digest_elements("Editor","Doc",[replace(el,selected=True)])
    assert key==v._digest_elements("Editor","Doc",[replace(el,left=555)])
