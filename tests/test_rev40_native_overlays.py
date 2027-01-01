"""Offscreen native UI journeys using actual Qt controls and local fixtures."""
import time
from unittest.mock import Mock
import pytest
from PyQt6.QtCore import QCoreApplication,QEvent,Qt,QPoint
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication,QLabel,QLineEdit,QProgressBar,QPushButton,QWidget
from gui import overlays as o
from memory import config_manager as cm


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def make(app):
    widgets=[]
    def create(cls,*a,**kw):
        w=cls(*a,**kw);widgets.append(w);w.show();app.processEvents();return w
    yield create
    # Drain deferred rebuilds while widgets and temporary fixture settings live.
    app.processEvents()
    for w in reversed(widgets):w.close();w.deleteLater()
    QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)


def button(widget,text):
    return next(b for b in widget.findChildren(QPushButton) if text in b.text())


@pytest.mark.parametrize("os_name,expected",[("Windows","windows"),("Darwin","mac"),("Linux","linux"),("Unknown","linux")])
def test_setup_roundtrip(make,monkeypatch,os_name,expected):
    monkeypatch.setattr(o,"_OS",os_name)
    w=make(o.SetupOverlay);done=Mock();w.done.connect(done)
    assert w._sel_os==expected and w._key_input.echoMode()==QLineEdit.EchoMode.Password
    button(w,"SAVE GEMINI KEY").click();done.assert_not_called()
    w._os_btns["windows"].click();w._key_input.setText("  fixture  ")
    button(w,"SAVE GEMINI KEY").click();done.assert_called_once_with("fixture","windows")
    done.reset_mock();button(w,"NO KEY").click();done.assert_called_once_with("","windows")


def test_customize_save_cancel_and_color_preview(make):
    w=make(o.CustomizeOverlay,"AYAT","Fixture","#00aaff","not-supported")
    preview=Mock();saved=Mock();w.on_preview=preview;w.saved.connect(saved)
    assert w._sel_voice in w._voice_btns
    name=list(w._voice_btns)[-1];w._voice_btns[name].click()
    assert w._sel_voice==name and w._voice_btns[name].isChecked()
    w._on_hex_edited("#zzzzzz");preview.assert_not_called()
    w._on_hex_edited("#12ab34");preview.assert_called_once_with("#12ab34")
    w._on_wheel_pick("#ff0000");assert w._hex_input.text()=="#ff0000"
    w._on_wheel_commit("#ff0000");preview.assert_called_with("#ff0000")
    w._cancel();preview.assert_called_with("#00aaff");assert w.isHidden()
    w._name_input.setText(" ");w._user_input.setText(" User ");w._save()
    saved.assert_called_once_with("AYAT","User","#ff0000",name)


def test_hue_wheel_render_and_drag(make):
    w=make(o.HueWheel,"#ff0000");pick=Mock();commit=Mock();w.hue_picked.connect(pick);w.hue_committed.connect(commit)
    assert w.color()=="#ff0000";w.set_color("invalid");assert w.color()=="#ff0000"
    assert not w.grab().isNull()
    QTest.mousePress(w,Qt.MouseButton.LeftButton,pos=QPoint(130,74));QTest.mouseMove(w,QPoint(74,15))
    QTest.mouseRelease(w,Qt.MouseButton.LeftButton,pos=QPoint(74,15))
    assert pick.call_count>=1 and commit.call_count==1 and not w._drag
    assert commit.call_args.args[0]==w.color()


def test_plugin_manager_builtin_broken_and_toggle(make,monkeypatch):
    cfg={"enabled":False};monkeypatch.setattr(cm,"get_plugin_enabled",lambda _:cfg["enabled"])
    monkeypatch.setattr(cm,"save_plugin_enabled",lambda name,val:cfg.update(enabled=val))
    entries=[{"name":"built","file":"x","description":"fixture","error":"","valid":True,"builtin":True,"enabled":True},
             {"name":"broken","file":"bad.py","description":"","error":"fixture error","valid":False,"enabled":False},
             {"name":"toggle","file":"toggle.py","description":"fixture","error":"","valid":True,"enabled":False}]
    w=make(o.PluginManagerOverlay,entries)
    assert not button(w,"BUILT IN").isEnabled() and not button(w,"BROKEN").isEnabled()
    b=button(w,"OFF");b.click();assert cfg["enabled"] and b.text()=="ON"
    b.click();assert not cfg["enabled"] and b.text()=="OFF"
    assert w.sizeHint().height()>0
    empty=make(o.PluginManagerOverlay,[])
    assert any("No plugins" in l.text() for l in empty.findChildren(QLabel))


def test_confirm_default_cancel_and_real_button_signals(make):
    parent=make(QWidget);w=make(o.ConfirmBanner,"Delete fixture","Action details",parent)
    answered=Mock();w.answered.connect(answered)
    assert button(w,"CANCEL").isDefault()
    button(w,"CANCEL").click();button(w,"CONFIRM").click()
    assert [c.args for c in answered.call_args_list]==[(False,),(True,)]
    w.hide();w.show();w.close()


def test_clipboard_truncates_and_emits_only_explicit_action(make):
    w=make(o.ClipboardPanel);actions=Mock();w.action_requested.connect(actions)
    w._trigger("Explain {text}");actions.assert_not_called()
    text="first\n"+"x"*900;w.show_clipboard(text)
    assert w._dismiss_timer.isActive() and "…" in w._preview.text() and "\n" not in w._preview.text()
    button(w,"SUMMARISE").click();actions.assert_called_once_with("Summarise this: "+text[:800])
    assert w.isHidden();w._dismiss_timer.stop()


def test_audio_device_selection_and_volume(make,monkeypatch):
    from core import audio_devices as a
    monkeypatch.setattr(a,"list_devices",lambda kind:["Fixture mic" if kind=="input" else "Fixture speaker"])
    monkeypatch.setattr(a,"get_output_volume",lambda name:42)
    monkeypatch.setattr(cm,"get_input_device",lambda:"Missing mic")
    monkeypatch.setattr(cm,"get_output_device",lambda:"")
    save_in=Mock();save_out=Mock();monkeypatch.setattr(cm,"save_input_device",save_in);monkeypatch.setattr(cm,"save_output_device",save_out)
    w=make(o.AudioDeviceOverlay);picked=Mock();w.picked.connect(picked)
    assert w._in_box.currentData()=="Missing mic" and "not connected" in w._in_box.currentText()
    assert w._vol.value()==42
    w._apply();picked.assert_not_called();save_in.assert_called_with("Missing mic")
    w._in_box.setCurrentIndex(w._in_box.findData("Fixture mic"));w._out_box.setCurrentIndex(w._out_box.findData("Fixture speaker"))
    w._apply();picked.assert_called_once();save_in.assert_called_with("Fixture mic");save_out.assert_called_with("Fixture speaker")


@pytest.mark.parametrize("kind,good",[("input",True),("output",True),("output",False)])
def test_audio_test_worker_signal(make,monkeypatch,kind,good):
    from core import audio_devices as a
    monkeypatch.setattr(a,"list_devices",lambda _:[]);monkeypatch.setattr(a,"get_output_volume",lambda _:None)
    monkeypatch.setattr(cm,"get_input_device",lambda:"");monkeypatch.setattr(cm,"get_output_device",lambda:"")
    def measure(name,on_level):on_level(.72);return {"peak":.72,"verdict":"fixture heard","ok":True}
    monkeypatch.setattr(a,"measure_input",measure)
    monkeypatch.setattr(a,"play_tone",Mock(return_value={"verdict":"fixture sound","ok":True}) if good else Mock(side_effect=OSError("no device")))
    w=make(o.AudioDeviceOverlay);b=QPushButton("Fixture",w);label=QLabel(w);meter=QProgressBar(w)
    w._run_test(kind,w._in_box if kind=="input" else w._out_box,b,label,meter)
    deadline=time.monotonic()+2
    while w._active is not None and time.monotonic()<deadline: QApplication.processEvents();QTest.qWait(5)
    assert w._active is None and b.isEnabled() and meter.isHidden()
    assert ("fixture" if good else "failed") in label.text()


@pytest.mark.parametrize("result",[(True,"fixture connected"),False,RuntimeError("fixture error")])
def test_plugin_settings_persistence_and_worker(make,monkeypatch,result):
    save=Mock();monkeypatch.setattr(cm,"save_plugin_config",save)
    run=Mock(side_effect=result) if isinstance(result,Exception) else Mock(return_value=result)
    fields=[{"key":"secret","type":"password","placeholder":"secret"},{"key":"mode","type":"choice","options":["a","b"]},{"key":"enabled","type":"toggle"},{"key":"name"},{}]
    w=make(o.PluginSettingsOverlay,[{"namespace":"fixture","fields":fields,"values":{"mode":"b","enabled":True,"name":" old "},"action":{"run":run}}])
    assert w._widgets[("fixture","secret")].echoMode()==QLineEdit.EchoMode.Password
    w._widgets[("fixture","name")].setText(" new ")
    w._widgets[("fixture","enabled")].click()
    expected={"secret":"","mode":"b","enabled":False,"name":"new"}
    assert w._gather("fixture")==expected
    w._save_all();save.assert_called_with("fixture",expected)
    w._run_action("missing");run.assert_not_called();w._run_action("fixture")
    deadline=time.monotonic()+2
    while w._status_labels["fixture"].text()=="Testing…" and time.monotonic()<deadline: QApplication.processEvents();QTest.qWait(5)
    run.assert_called_once_with(expected)
    assert w._status_labels["fixture"].text()==(str(result) if not isinstance(result,tuple) else result[1])
