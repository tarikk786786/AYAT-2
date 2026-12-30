"""Audio/camera behavior using deterministic synthetic signals, never hardware."""
import platform
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest

from core import audio_devices as a, cameras as c
from memory import config_manager


@pytest.fixture
def audio(monkeypatch):
    monkeypatch.setattr(a, "_cache", None)
    monkeypatch.setattr(a, "_probe_results", {})
    monkeypatch.setattr(a, "_chosen_api", {"input": None, "output": None})
    monkeypatch.setattr(a, "_RATES", {"input": 16000, "output": 24000})
    monkeypatch.setattr(a.time, "sleep", lambda _: None)
    sd = Mock()
    monkeypatch.setitem(sys.modules, "sounddevice", sd)
    return sd


def device(name, api, mic=0, speaker=0):
    return dict(name=name, hostapi=api, max_input_channels=mic, max_output_channels=speaker)


def test_host_api_split_and_reconnect(audio, monkeypatch):
    monkeypatch.setattr(platform, "system", lambda: "Windows")
    audio.query_hostapis.return_value = [{"name": n} for n in ["DirectSound", "MME", "WASAPI"]]
    audio.query_devices.return_value = [
        device("Primary Sound Driver", 0, 1), device("Mic", 0, 1),
        device("Mic", 0, 1), device("Speakers", 0, speaker=1),
        device("Speakers", 1, speaker=1), device("", 1, speaker=1),
        device("Other", -1, speaker=1),
    ]
    monkeypatch.setattr(a, "_transport_works", lambda idx, kind, key: idx != 3)
    assert a.list_devices("input") == ["Mic"]
    assert a.list_devices("output") == ["Speakers"]
    assert a.resolve("Speakers", "output") == 4
    assert a.resolve("Mic", "input") == 1
    assert a.resolve("Missing", "input") is None
    assert a.resolve(a.DEFAULT_LABEL, "output") is None
    assert a._chosen_api == {"input": "directsound", "output": "mme"}
    previous = a.list_devices("input")
    previous.append("fake")
    assert a.list_devices("input") == ["Mic"]
    a._probe_results[("mme", "output")] = True
    a.configure(48000, 44100)
    assert a._probe_results == {} and a._cache is None


def test_missing_names_never_match_arbitrary_microphone(audio, monkeypatch):
    monkeypatch.setattr(platform, "system", lambda: "Other")
    audio.query_hostapis.side_effect = OSError("driver")
    audio.query_devices.return_value = [device("", 0, mic=1), device("Microphone", 0, mic=1)]
    monkeypatch.setattr(a, "_transport_works", lambda *_: True)
    assert a.resolve("Mic", "input") is None
    assert a.resolve("No longer connected", "input") is None


def test_truncated_real_device_name(audio, monkeypatch):
    monkeypatch.setattr(platform, "system", lambda: "Windows")
    short = "Realtek external audio endpoint"
    full = short + " (USB)"
    audio.query_hostapis.return_value = [{"name": "MME"}, {"name": "WASAPI"}]
    audio.query_devices.return_value = [device(short, 0, speaker=1), device(full, 1, speaker=1)]
    monkeypatch.setattr(a, "_transport_works", lambda *_: True)
    assert a.list_devices("output") == [full]
    assert a.resolve(full, "output") == 0


def test_enumeration_failure(audio):
    audio.query_devices.side_effect = OSError("device disconnected")
    assert a.list_devices("input") == []
    assert a.resolve("Mic", "input") is None


@pytest.mark.parametrize("elapsed,expected", [(0.01,False), (0.6,True)])
def test_output_transport(audio, monkeypatch, elapsed, expected):
    ticks = iter([10, 10 + elapsed])
    monkeypatch.setattr(a.time, "monotonic", lambda: next(ticks))
    assert a._transport_works(2, "output", ("api","output")) is expected
    stream = audio.RawOutputStream.return_value
    assert len(stream.write.call_args.args[0]) == 28800
    stream.close.assert_called_once()
    assert a._transport_works(5, "output", ("api","output")) is expected
    assert audio.RawOutputStream.call_count == 1


@pytest.mark.parametrize("frames,expected", [(100,False), (5000,True)])
def test_input_transport(audio, frames, expected):
    def stream(**kw):
        st = Mock()
        st.start.side_effect = lambda: kw["callback"](None, frames)
        return st
    audio.InputStream.side_effect = stream
    assert a._transport_works(1,"input",("api","input")) is expected


def test_stream_open_failure(audio):
    audio.RawOutputStream.side_effect = OSError("unsupported rate")
    assert not a._usable(0,"output")
    assert not a._transport_works(0,"output",("api","output"))


@pytest.mark.parametrize("sample,success,peak,word", [(0,False,0,"Nothing"),(500,False,500,"quiet"),(2000,True,2000,"Working"),(-32768,True,32768,"Working")])
def test_input_meter(audio, sample, success, peak, word):
    levels = []
    def stream(**kw):
        st = audio.RawInputStream.return_value
        st.__enter__ = Mock(side_effect=lambda: kw["callback"](np.array([sample],dtype="int16").tobytes(), 1, None, None))
        st.__exit__ = Mock()
        return st
    audio.RawInputStream.side_effect = stream
    res = a.measure_input("", 0.1, levels.append)
    assert res["ok"] is success and res["peak"] == peak and word in res["verdict"]
    assert levels == [min(1, peak / 12000)]


def test_meter_and_tone_failures(audio):
    audio.RawInputStream.side_effect = RuntimeError("no mic")
    assert a.measure_input("")["ok"] is False
    assert a.play_tone("",0.01)["ok"] is True
    tone = audio.play.call_args.args[0]
    assert tone.dtype == np.int16 and 0 < np.max(tone) <= 6000
    audio.play.side_effect = RuntimeError("no speaker")
    assert a.play_tone("")["ok"] is False


def test_named_volume_and_fallback(audio,monkeypatch):
    from actions import computer_settings as settings
    endpoint = Mock()
    endpoint.GetMasterVolumeLevelScalar.return_value = .42
    monkeypatch.setattr(a,"_endpoint_for",lambda name: endpoint if name else None)
    assert a.get_output_volume("speaker") == 42
    endpoint.GetMasterVolumeLevelScalar.return_value = 1.0
    assert a.set_output_volume(125,"speaker")
    endpoint.SetMasterVolumeLevelScalar.assert_called_once_with(1.0,None)
    monkeypatch.setattr(settings,"volume_get",lambda: 25)
    setter=Mock()
    monkeypatch.setattr(settings,"volume_set",setter)
    assert a.get_output_volume() == 25
    assert a.set_output_volume(25)
    assert not a.set_output_volume(50)


def test_linux_sysfs(tmp_path):
    for name, idx, label in [("video2","0","USB"),("video3","1","metadata"),("video8",None,None),("videoBad","0","bad")]:
        node=tmp_path/name
        node.mkdir()
        if idx is not None: (node/"index").write_text(idx)
        if label is not None: (node/"name").write_text(label)
    assert c._v4l_cameras(tmp_path) == [{"index":2,"name":"USB"},{"index":8,"name":"Camera 9"}]
    assert c._v4l_cameras(tmp_path/"absent") is None


def test_camera_selection_by_name(monkeypatch):
    monkeypatch.setattr(c,"_v4l_cameras",lambda: [{"index":1,"name":"USB"},{"index":3,"name":"USB"}])
    monkeypatch.setattr(c.sys,"platform","linux")
    cams=c.list_cameras()
    assert cams[1]["name"] == "USB (2)"
    monkeypatch.setattr(config_manager,"load_api_keys",lambda: {"camera_name":"USB (2)","camera_index":99})
    assert c.chosen(cams) == 3
    assert c.chosen([]) is None
    monkeypatch.setattr(config_manager,"load_api_keys",lambda: {"camera_index":"invalid"})
    assert c.chosen(cams) is None
    monkeypatch.setattr(config_manager,"load_api_keys",lambda: {"camera_index":"4"})
    assert c.chosen(cams) == 4
    update=Mock()
    monkeypatch.setattr(config_manager,"update_config",update)
    c.save_choice(3,"USB (2)")
    update.assert_called_once_with(camera_name="USB (2)",camera_index=3)


def test_live_vs_static_camera(monkeypatch):
    monkeypatch.setattr(c.time,"sleep",lambda _:None)
    frame=np.tile(np.arange(60,dtype=np.uint8)*4,(60,1))
    sequence=iter([frame+i for i in range(16)])
    cap=Mock()
    cap.read.side_effect=lambda: (True,next(sequence))
    assert c.films(cap)
    cap.read.side_effect=None
    cap.read.return_value=True,frame
    assert not c.films(cap)
    cap.read.return_value=False,None
    assert not c.films(cap)


def test_camera_failover_and_freeze(monkeypatch):
    now=[10.]
    monkeypatch.setattr(c.time,"monotonic",lambda:now[0])
    monkeypatch.setattr(c.time,"sleep",lambda delay:now.__setitem__(0,now[0]+delay))
    monkeypatch.setattr(c,"list_cameras",lambda:[{"index":1},{"index":2}])
    cap=Mock()
    cap.read.return_value=(True,np.zeros((60,60),np.uint8))
    monkeypatch.setattr(c,"open_index",lambda i: cap if i==2 else None)
    monkeypatch.setattr(c,"films",lambda _:True)
    camera=c.Camera(1)
    assert camera.open() and camera.index==2
    assert camera.read() is not None
    now[0]+=1
    assert camera.read() is not None
    now[0]+=3
    assert camera.read() is None and camera.index is None
    cap.release.assert_called_once()
    assert camera.read() is None


def test_driver_error_releases_camera(monkeypatch):
    monkeypatch.setattr(c,"list_cameras",lambda:[{"index":0}])
    cap=Mock()
    cap.read.side_effect=RuntimeError("driver lost")
    monkeypatch.setattr(c,"open_index",lambda _:cap)
    monkeypatch.setattr(c,"films",lambda _:True)
    camera=c.Camera()
    assert camera.read() is None
    assert camera.cap is None
    cap.release.assert_called_once()


def test_camera_numbered_fallback(monkeypatch):
    cap=Mock()
    monkeypatch.setattr(c,"_v4l_cameras",lambda:None)
    monkeypatch.setattr(c.sys,"platform","linux")
    monkeypatch.setattr(c,"open_index",lambda i:cap if i==4 else None)
    assert c.list_cameras()==[{"index":4,"name":"Camera 5"}]
    cap.release.assert_called_once()


@pytest.mark.parametrize("app,name",[("Microsoft.WindowsCamera_123","WindowsCamera"),("C:#Apps#obs64.exe","obs64"),("Zoom.exe","Zoom")])
def test_friendly_camera_owner(app,name):
    assert c._friendly(app)==name
