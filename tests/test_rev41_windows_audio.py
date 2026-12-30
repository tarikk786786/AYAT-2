"""PortAudio and Windows endpoint contracts using synthetic device fixtures."""
import sys
from types import SimpleNamespace as NS
from unittest.mock import Mock

import pytest

from core import audio_devices as a
from actions import computer_settings as settings


@pytest.fixture
def audio(monkeypatch):
    sd=Mock()
    monkeypatch.setitem(sys.modules,"sounddevice",sd)
    monkeypatch.setattr(a,"_probe_results",{})
    monkeypatch.setattr(a,"_platform_is",lambda:"Windows")
    return sd


@pytest.mark.parametrize("kind,phase",[("output","start"),("output","write"),("input","start")])
def test_failed_audio_probe_always_releases_stream(audio,kind,phase):
    st=audio.RawOutputStream.return_value if kind=="output" else audio.InputStream.return_value
    getattr(st,phase).side_effect=RuntimeError("driver disconnected")
    st.stop.side_effect=RuntimeError("stop failed")
    assert not a._transport_works(1,kind,("MME",kind))
    st.close.assert_called_once()


def test_usable_cleanup_even_if_stop_fails(audio):
    audio.InputStream.return_value.stop.side_effect=OSError("stop")
    assert a._usable(1,"input")
    audio.InputStream.return_value.close.assert_called_once()


def test_missing_windows_endpoint_does_not_touch_default(audio,monkeypatch):
    monkeypatch.setattr(a,"_endpoint_for",lambda _:None)
    read=Mock(return_value=25);write=Mock()
    monkeypatch.setattr(settings,"volume_get",read)
    monkeypatch.setattr(settings,"volume_set",write)
    assert a.get_output_volume("Missing") is None
    assert not a.set_output_volume(80,"Missing")
    read.assert_not_called();write.assert_not_called()
    assert a.get_output_volume()==25
    assert not a.set_output_volume(80)
    read.return_value=None
    assert not a.set_output_volume(80)
    read.return_value=80
    assert a.set_output_volume(80)


def test_endpoint_volume_readback_and_failure(audio,monkeypatch):
    endpoint=Mock()
    monkeypatch.setattr(a,"_endpoint_for",lambda _:endpoint)
    master=Mock()
    monkeypatch.setattr(settings,"volume_set",master)
    endpoint.GetMasterVolumeLevelScalar.return_value=.25
    assert a.get_output_volume("speaker")==25
    assert not a.set_output_volume(80,"speaker")
    endpoint.GetMasterVolumeLevelScalar.return_value=.79
    assert a.set_output_volume(80,"speaker")
    endpoint.GetMasterVolumeLevelScalar.side_effect=OSError("lost endpoint")
    assert a.get_output_volume("speaker") is None
    assert not a.set_output_volume(80,"speaker")
    endpoint.SetMasterVolumeLevelScalar.side_effect=OSError("lost endpoint")
    assert not a.set_output_volume(80,"speaker")
    master.assert_not_called()


def test_windows_volume_prefers_unique_exact_active_endpoint(audio,monkeypatch):
    utils=Mock()
    monkeypatch.setitem(sys.modules,"pycaw",NS(pycaw=NS(AudioUtilities=utils)))
    monkeypatch.setitem(sys.modules,"pycaw.pycaw",NS(AudioUtilities=utils))
    name="Speakers Realtek USB Audio Endpoint"
    def dev(label,state="AudioDeviceState.Active",ep=None):
        return NS(FriendlyName=label,state=state,EndpointVolume=ep if ep is not None else Mock())
    old=dev(name,"AudioDeviceState.NotPresent")
    prefix=dev(name+" extended")
    exact=dev(name)
    unrelated=dev("Other headphones")
    utils.GetAllDevices.return_value=[old,prefix,unrelated,exact]
    assert a._endpoint_for(name) is exact.EndpointVolume
    utils.GetAllDevices.return_value=[old,prefix,unrelated]
    assert a._endpoint_for(name) is prefix.EndpointVolume
    utils.GetAllDevices.return_value=[prefix,dev(name+" duplicate")]
    assert a._endpoint_for(name) is None
    utils.GetAllDevices.return_value=[exact,dev(name)]
    assert a._endpoint_for(name) is None
    assert a._endpoint_for("Speakers") is None
    assert a._endpoint_for("!!!") is None
    assert a._endpoint_for("") is None
    utils.GetAllDevices.side_effect=RuntimeError("COM unavailable")
    assert a._endpoint_for(name) is None


def test_endpoint_errors_ignore_unusable_devices(audio,monkeypatch):
    class Problem:
        def __init__(self, field):
            self.field=field
        def __getattribute__(self,name):
            if name not in ("field","__dict__","__class__") and name==self.field:
                raise OSError("unavailable")
            return super().__getattribute__(name)
        state="AudioDeviceState.Active"
        EndpointVolume=Mock()
        FriendlyName="other"
    devices=[Problem("state"),Problem("EndpointVolume"),Problem("FriendlyName"),
             NS(state="AudioDeviceState.Active",EndpointVolume=None),
             NS(state="AudioDeviceState.Active",EndpointVolume=Mock(),FriendlyName="")]
    utils=NS(GetAllDevices=lambda:devices)
    monkeypatch.setitem(sys.modules,"pycaw",NS(pycaw=NS(AudioUtilities=utils)))
    monkeypatch.setitem(sys.modules,"pycaw.pycaw",NS(AudioUtilities=utils))
    assert a._endpoint_for("speaker") is None
