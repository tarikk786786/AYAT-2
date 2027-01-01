"""Real main.py runtime regressions; no owner settings, devices or providers."""
import asyncio
import hashlib
import importlib.util
import io
import os
from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock, patch

import numpy as np
import pytest

from core import paths, security_hub
from memory import config_manager as cm


def load_runtime_module():
    # Import the real source including the class, not AST snippets. Contain
    # startup's process-global TLS/Popen/console/env setup and legacy migration.
    import truststore
    source = Path(__file__).resolve().parents[1] / "main.py"
    spec = importlib.util.spec_from_file_location("_ayat_rev40_main", source)
    module = importlib.util.module_from_spec(spec)
    with (patch.dict(os.environ), patch.object(subprocess, "Popen", subprocess.Popen),
          patch.object(paths, "migrate_legacy_runtime"),
          patch.object(truststore, "inject_into_ssl"),
          patch.object(sys, "stdout", io.StringIO()), patch.object(sys, "stderr", io.StringIO())):
        spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def runtime_module():
    return load_runtime_module()


@pytest.fixture
def live(runtime_module, monkeypatch):
    m = runtime_module
    from core.tasks import desktop as tasks
    from core.routines import desktop as routines
    action = Mock()
    action.names.return_value = {"fixture_action"}
    action.has.return_value = False
    action.get_tool_declarations.return_value = []
    action.scheduling.return_value = None
    plugin = Mock()
    plugin.has.return_value = False
    plugin.get_tool_declarations.return_value = []
    plugin.scheduling.return_value = None
    ui = Mock(muted=False, current_file=None)
    for name, value in {"SystemMonitor": Mock(), "ProactiveEngine": Mock(),
                        "discover_actions": Mock(return_value=action),
                        "discover_plugins": Mock(return_value=plugin),
                        "get_wake_word_enabled": lambda: False,
                        "get_push_to_talk_enabled": lambda: False}.items():
        monkeypatch.setattr(m, name, value)
    monkeypatch.setattr(tasks, "attach", Mock())
    monkeypatch.setattr(routines, "attach", Mock(return_value=Mock()))
    monkeypatch.setattr(m.inputlock, "attach", Mock())
    monkeypatch.setattr(m.inputlock, "on_release", Mock())
    monkeypatch.setattr(m.inputlock, "held", lambda: False)
    monkeypatch.setattr(security_hub, "tool_execution_blocked", lambda: False)
    monkeypatch.setattr(security_hub, "is_permitted", lambda key: True)
    instance = m.JarvisLive(ui)
    return instance


def fc(name, **args):
    return NS(name=name, id="call-1", args=args)


def test_runtime_constructor_wires_one_controller(runtime_module, live):
    m = runtime_module
    assert live._awake and not live._wake_enabled
    assert live.session is None and live._engine is None
    assert live.ui.on_text_command == live._on_text_command
    assert live.ui.on_interrupt == live.interrupt
    assert live.ui.run_tool == live._run_tool_for_plugin
    assert live.ui.wake_get_state == live._wake_state
    reserved = m.discover_actions.call_args.kwargs["reserved_names"]
    assert {"screen_process", "save_memory"} <= reserved
    assert reserved | {"fixture_action"} == m.discover_plugins.call_args.kwargs["core_tool_names"]


@pytest.mark.parametrize("samples,expected", [(None,0), ([],0), ([0,0],0), ([32767,-32767],1), (["bad"],0)])
def test_pcm_invalid_silence_and_saturation(runtime_module, samples, expected):
    val = runtime_module._pcm_level(samples)
    # None converts to a NaN numpy scalar; user-controlled invalid input must
    # still render a silent HUD rather than full scale or NaN.
    assert val == expected


def test_viseme_block_frames_and_bounds(runtime_module):
    m = runtime_module
    samples = np.concatenate((np.zeros(480),
        np.sin(np.arange(2400)*2*np.pi*800/24000)*12000)).astype(np.int16)
    frames = m._pcm_visemes(samples)
    assert len(frames) == 6 and frames[0] == (0,0,0)
    assert all(0 <= a <= 1 and 0 <= b <= 1 and -1 <= c <= 1 for a,b,c in frames)
    assert any(a > 0 and b > 0 for a,b,c in frames[1:])
    assert m._pcm_visemes([1,2]) == []
    assert m._pcm_visemes(["bad"]*1024) == []


def test_prompt_description_and_transcript(runtime_module):
    m = runtime_module
    declarations = [{"name":"first", "description":"x\n y"}, NS(name="second",description="z"*200), {}, NS(name="third")]
    assert m._describe_tools(declarations).splitlines() == ["- first: x y", "- second: " + "z"*150, "- third"]
    assert m._render_prompt("{a} {stray}", {"a":12}) == "12 {stray}"
    assert m._clean_transcript("\x00 नमस्ते <CTRL12> سلام\x1f ") == "नमस्ते  سلام"
    assert m._is_repeat_chunk("longword", ["longword"])
    assert not m._is_repeat_chunk("yes", ["yes"])
    long = "a complete and sufficiently long response"
    assert m._is_repeat_chunk(long, ["prefix",long])
    assert not m._is_repeat_chunk(long, ["different"])


def test_news_local_then_cache_then_fallback(runtime_module, monkeypatch):
    from core import nearby_alerts as n
    monkeypatch.setattr(n,"get_alerts_config",lambda:{"city":"Balasore"})
    monkeypatch.setattr("core.security_hub.is_emergency_stopped",lambda:False)
    monkeypatch.setattr("core.security_hub.is_permitted",lambda key:True)
    fetch = Mock(return_value={"ok":True,"digest":"Local report","headlines":[1]})
    cache = Mock(return_value=[{"title":"Cached report","source":"Fixture","fetched_at":100}])
    fallback = Mock(return_value="Fallback")
    monkeypatch.setattr(n,"fetch_nearby_news_and_alerts",fetch)
    monkeypatch.setattr(n,"list_awareness_items",cache)
    monkeypatch.setattr(runtime_module,"_web_news_fallback",fallback)
    assert runtime_module._fetch_news_sync() == "Local report"
    cache.assert_not_called()
    fetch.return_value={"ok":True,"digest":"empty source"}
    assert "Cached report" in runtime_module._fetch_news_sync()
    cache.return_value=[]
    assert runtime_module._fetch_news_sync("weather") == "Fallback"
    fallback.assert_called_once_with("weather")
    fetch.side_effect=RuntimeError("offline")
    assert runtime_module._fetch_news_sync() == "Fallback"
    fallback.assert_called_with("Balasore local news today")


@pytest.mark.parametrize("config,attested,usable", [
    ({}, False, False), ({"gemini_api_key": "  "}, False, False),
    ({"gemini_api_key": "test"}, False, False),
    ({"gemini_api_key": "test"}, True, True),
    ({"gemini_api_key": "other"}, True, False),
    ({"gemini_api_key": "test", "local_only": True}, True, False),
])
def test_live_usable(runtime_module,monkeypatch,config,attested,usable):
    monkeypatch.delenv("AYAT_GEMINI_FREE_KEY_SHA256", raising=False)
    if attested:
        monkeypatch.setenv("AYAT_GEMINI_FREE_KEY_SHA256", hashlib.sha256(b"test").hexdigest())
    monkeypatch.setattr(cm,"load_api_keys",lambda:config)
    assert runtime_module._gemini_usable() is usable


def test_prompt_load_missing_and_present(runtime_module,monkeypatch,tmp_path):
    p=tmp_path/"prompt.txt"
    monkeypatch.setattr(runtime_module,"PROMPT_PATH",p)
    assert "AYAT" in runtime_module._load_system_prompt()
    p.write_text("fixture prompt",encoding="utf-8")
    assert runtime_module._load_system_prompt()=="fixture prompt"
    monkeypatch.setattr(cm,"load_api_keys",Mock(side_effect=OSError("unavailable")))
    assert not runtime_module._gemini_usable()


def test_wake_state_manual_and_disabled(runtime_module,live,monkeypatch):
    monkeypatch.setattr(runtime_module,"wake_is_ready",lambda:False)
    saved=Mock(); monkeypatch.setattr(runtime_module,"save_wake_word_enabled",saved)
    assert live._ui_wake_toggle(True)=="need_download"
    saved.assert_not_called()
    live._ui_wake_manual(); assert live._awake
    monkeypatch.setattr(runtime_module,"wake_is_ready",lambda:True)
    detector=Mock(ready=True)
    live._wake_detector=detector
    assert live._ui_wake_toggle(True)=="enabled" and not live._awake
    detector.reset.assert_called_once();live.ui.set_state.assert_called_with("SLEEPING")
    assert live._wake_state()=={"enabled":True,"awake":False,"ready":True}
    live._on_wake_detected(); assert live._awake
    live.ui.set_state.assert_called_with("LISTENING")
    live._ui_wake_manual();assert not live._awake
    assert live._ui_wake_toggle(False)=="disabled" and live._awake
    saved.assert_called_with(False)


def test_detector_failure_requires_manual_wake(runtime_module,live,monkeypatch):
    monkeypatch.setattr(runtime_module,"wake_is_ready",lambda:True)
    monkeypatch.setattr(runtime_module,"save_wake_word_enabled",Mock())
    detector=Mock(ready=False);detector.start.return_value=False
    monkeypatch.setattr(runtime_module,"WakeWordDetector",Mock(return_value=detector))
    assert live._ui_wake_toggle(True)=="enabled" and not live._awake
    live.ui.set_state.assert_called_with("SLEEPING")
    detector.start.assert_called_once()
    assert any("could not start" in c.args[0] for c in live.ui.write_log.call_args_list)
    live._ui_wake_manual()
    assert live._awake


@pytest.mark.parametrize("attribute,value",[("session",None),("_loop",None),("_awake",False),("_rx_deadline",42),("_receiving_turn",True),("_is_speaking",True)])
def test_routine_readiness_suppresses_while_busy(live,attribute,value):
    live.session=object();live._loop=object()
    assert live._routine_ready()
    setattr(live,attribute,value)
    assert not live._routine_ready()


def test_routine_lock_and_unlock(live,runtime_module,monkeypatch):
    live.session=object();live._loop=object()
    monkeypatch.setattr(runtime_module.inputlock,"held",lambda:True)
    assert not live._routine_ready()
    live._last_user_speech=0;live._after_unlock()
    assert live._last_user_speech>0
    live._routines.poke.assert_called_once()
    live._routines.poke.side_effect=RuntimeError("stopped")
    live._after_unlock()


def test_tool_catalog_combines_and_failure(live):
    live._action_registry.get_tool_declarations.return_value=[{"name":"a"}]
    live._plugin_registry.get_tool_declarations.return_value=[{"name":"b"}]
    assert live._tool_catalog()==[{"name":"a"},{"name":"b"}]
    live._plugin_registry.get_tool_declarations.side_effect=RuntimeError("broken")
    assert live._tool_catalog()==[]


def test_plugin_dispatch_uses_registry_and_failure(live):
    live._action_registry.has.return_value=True
    live._action_registry.run.return_value="action result"
    assert live._run_tool_for_plugin("fixture",None)=="action result"
    live._action_registry.run.assert_called_with("fixture",{}, {"player":live.ui})
    live._action_registry.has.return_value=False
    live._plugin_registry.has.return_value=True
    live._plugin_registry.run.return_value="plugin result"
    assert live._run_tool_for_plugin("fixture",{"x":1})=="plugin result"
    live._plugin_registry.run.side_effect=RuntimeError("fixture error")
    assert "fixture error" in live._run_tool_for_plugin("fixture",{})
    live._plugin_registry.has.return_value=False
    assert "no tool" in live._run_tool_for_plugin("fixture",{})


def test_speaking_tail_and_muted_ui(live):
    live.set_speaking(True);live.ui.set_state.assert_called_with("SPEAKING")
    assert live._is_speaking and not live._tail_active()
    live.ui.set_state.reset_mock();live.set_speaking(True);live.ui.set_state.assert_not_called()
    live._out_level=1;live.set_speaking(False)
    assert not live._is_speaking and live._out_level==0 and live._tail_active()
    live.ui.set_state.assert_called_once_with("LISTENING")
    live.set_speaking(True);live.ui.muted=True;live.ui.set_state.reset_mock()
    live.set_speaking(False);live.ui.set_state.assert_not_called()


def test_ptt_scope_and_permission(live,monkeypatch):
    from core import hotkey
    stub=Mock(label="Ctrl+Space");stub.start.return_value="window"
    monkeypatch.setattr(hotkey,"PushToTalk",Mock(return_value=stub))
    assert live.set_push_to_talk(True)=="window" and live._ptt_enabled
    assert "focused" in live.ui.write_log.call_args.args[0]
    live._wake_enabled=True;live._awake=False
    monkeypatch.setattr(security_hub,"is_permitted",lambda _:False)
    live._on_ptt(True);assert not live._awake
    monkeypatch.setattr(security_hub,"is_permitted",lambda _:True)
    live._on_ptt(True);assert live._awake
    live._on_ptt(False);live.ui.set_state.assert_called_with("LISTENING")
    assert live.set_push_to_talk(False)=="off"
    stub.stop.assert_called_once()


def test_reconnect_group_and_reason(runtime_module,live):
    m=runtime_module
    group=ExceptionGroup("nested",[ValueError("other"),ExceptionGroup("inner",[m._ReconnectSignal(False)])])
    assert m._is_reconnect_signal(group) and not m._keep_context_of(group)
    assert not m._is_reconnect_signal(RuntimeError()) and m._keep_context_of(RuntimeError())
    live._on_voice_change();assert not live._reconnect_keep and live._reconnect_reason=="new voice"
    live._on_audio_device_change();assert live._reconnect_keep and live._reconnect_reason=="audio device"


@pytest.mark.asyncio
async def test_reconnect_watcher(live,runtime_module):
    live._loop=asyncio.get_running_loop();live._reconnect_event=asyncio.Event()
    live.request_reconnect(False,"fixture")
    with pytest.raises(runtime_module._ReconnectSignal) as exc:
        await asyncio.wait_for(live._watch_reconnect(),1)
    assert not exc.value.keep_context and not live._reconnect_event.is_set()


def test_stall_deadline_stable_until_progress(live):
    live._arm_stall();first=live._rx_deadline
    live._arm_stall();assert live._rx_deadline==first
    live._response_progress(NS(data=b"audio",server_content=None,tool_call=None))
    assert live._rx_deadline>=first
    live._response_progress(NS(tool_call=object(),server_content=None))
    assert live._rx_deadline is None
    live._engine=object();live._arm_stall();assert live._rx_deadline-time.monotonic()>40
    live._response_progress(NS(tool_call=None,server_content=NS(turn_complete=True)))
    assert live._rx_deadline is None


@pytest.mark.asyncio
async def test_interrupt_clears_old_audio(live):
    live._loop=asyncio.get_running_loop();live.audio_in_queue=asyncio.Queue()
    live.audio_in_queue.put_nowait(b"old");live._turn_done_event=asyncio.Event();live._turn_done_event.set()
    live._receiving_turn=True;live._engine=Mock();live._engine.interrupt.return_value=True
    live.set_speaking(True);live.interrupt()
    assert live.audio_in_queue.empty() and not live._is_speaking
    assert live._playback_epoch==1 and live._interrupted and not live._turn_done_event.is_set()
    live._engine.interrupt.side_effect=RuntimeError("stopped")
    live.interrupt();assert not live._interrupted


@pytest.mark.asyncio
async def test_tool_speech_only_and_estop(live,monkeypatch):
    live.session=object();live._life_advisory_session=live.session
    res=await live._execute_tool(fc("fixture"));assert "speech-only" in res.response["result"]
    live._life_advisory_session=None
    monkeypatch.setattr(security_hub,"tool_execution_blocked",lambda:True)
    res=await live._execute_tool(fc("fixture"));assert "emergency stop" in res.response["result"]
    live._action_registry.run.assert_not_called();live._plugin_registry.run.assert_not_called()


@pytest.mark.asyncio
async def test_inline_memory_and_status(live,runtime_module,monkeypatch):
    m=runtime_module
    upd=Mock();monkeypatch.setattr(m,"update_memory",upd)
    monkeypatch.setattr(m,"search_memory",lambda query,limit:f"found {query}/{limit}")
    monkeypatch.setattr(m,"get_system_status",lambda:{"cpu":10})
    res=await live._execute_tool(fc("save_memory",category="notes",key="x",value="y"))
    upd.assert_called_once_with({"notes":{"x":{"value":"y"}}})
    assert res.response["silent"] is True
    res=await live._execute_tool(fc("recall_memory",query="x"));assert res.response["result"]=="found x/8"
    res=await live._execute_tool(fc("system_status"));assert "10" in res.response["result"]


@pytest.mark.asyncio
@pytest.mark.parametrize("action,topic,expected",[("add","rain","added rain"),("remove","rain","removed rain"),("list","","Monitoring: rain"),("unknown","","Specify action")])
async def test_inline_monitor(live,runtime_module,monkeypatch,action,topic,expected):
    m=runtime_module
    monkeypatch.setattr(m,"add_monitor",lambda t:f"added {t}")
    monkeypatch.setattr(m,"remove_monitor",lambda t:f"removed {t}")
    monkeypatch.setattr(m,"list_monitors",lambda:["rain"])
    assert expected in (await live._execute_tool(fc("manage_monitor",action=action,topic=topic))).response["result"]


@pytest.mark.asyncio
async def test_action_and_plugin_dispatch(live,tmp_path):
    live._action_registry.has.return_value=True;live._action_registry.run.return_value="result"
    live.ui.current_file=str(tmp_path)
    res=await live._execute_tool(fc("dev_agent",mode="build",task="fixture"))
    assert res.response["result"]=="result"
    args=live._action_registry.run.call_args.args[1]
    assert args["mode"]=="improve" and args["folder"]==str(tmp_path)
    live._action_registry.run.return_value="Fixture result"
    res=await live._execute_tool(fc("web_search",query="fixture"))
    live.ui.show_content.assert_called_with("SEARCH — fixture","Fixture result")
    live._action_registry.has.return_value=False;live._plugin_registry.has.return_value=True
    live._plugin_registry.run.return_value="plugin"
    assert (await live._execute_tool(fc("plugin"))).response["result"]=="plugin"
    live._plugin_registry.has.return_value=False
    assert "Unknown tool" in (await live._execute_tool(fc("unknown"))).response["result"]


@pytest.mark.asyncio
async def test_tool_error_honest_result(live):
    live._action_registry.has.return_value=True
    live._action_registry.run.side_effect=OSError("fixture failure")
    res=await live._execute_tool(fc("fixture"))
    assert "failed" in res.response["result"] and "fixture failure" in res.response["result"]
    assert any("ERR: fixture" in str(c) for c in live.ui.write_log.call_args_list)


@pytest.mark.asyncio
@pytest.mark.parametrize("angle",["screen","camera"])
async def test_capture_and_flush_uses_real_protocol(live,runtime_module,monkeypatch,angle):
    m=runtime_module;cap=Mock(return_value=(b"image fixture","image/jpeg"))
    monkeypatch.setattr(m,"_capture_"+angle,cap)
    live.session=NS(send_client_content=AsyncMock())
    result=await live._execute_tool(fc("screen_process",angle=angle,text="question"))
    assert "VISION_ACTIVE" in result.response["result"] and live._vision_busy
    duplicate=await live._execute_tool(fc("screen_process",angle=angle))
    assert "still processing" in duplicate.response["result"]
    cap.assert_called_once()
    assert await live._flush_pending_vision()
    parts=live.session.send_client_content.call_args.kwargs["turns"]["parts"]
    assert parts[0]["inline_data"]["data"]=="aW1hZ2UgZml4dHVyZQ=="
    assert "question" in parts[1]["text"]
    assert live._vision_busy is (angle=="camera")
    assert live._vision_close_pending is (angle=="camera")
    assert not await live._flush_pending_vision()


@pytest.mark.asyncio
async def test_failed_capture_releases_busy(live,runtime_module,monkeypatch):
    cap=Mock(side_effect=[PermissionError("denied"),(b"retry","image/png")])
    monkeypatch.setattr(runtime_module,"_capture_screen",cap)
    res=await live._execute_tool(fc("screen_process")); assert "failed" in res.response["result"]
    assert not live._vision_busy and live._pending_vision is None
    assert "VISION_ACTIVE" in (await live._execute_tool(fc("screen_process"))).response["result"]


@pytest.mark.asyncio
@pytest.mark.parametrize("angle",["screen","camera"])
async def test_revoked_permission_prevents_pending_image_transmission(live,runtime_module,monkeypatch,angle):
    monkeypatch.setattr(runtime_module,"_capture_"+angle,lambda:(b"private fixture","image/jpeg"))
    live.session=NS(send_client_content=AsyncMock())
    await live._execute_tool(fc("screen_process",angle=angle))
    monkeypatch.setattr(security_hub,"is_permitted",lambda _:False)
    assert not await live._flush_pending_vision()
    live.session.send_client_content.assert_not_awaited()
    assert not live._vision_busy and live._pending_vision is None
    if angle=="camera":live.ui.stop_camera_stream.assert_called_once()


@pytest.mark.asyncio
async def test_session_summary_uses_language_and_bounded_turns(live,runtime_module,monkeypatch):
    m=runtime_module
    monkeypatch.setattr(m,"load_memory",lambda:{"identity":{"language":{"value":"Urdu"}}})
    save=Mock();monkeypatch.setattr(m,"save_session_summary",save)
    summarize=Mock(return_value="Summary");monkeypatch.setattr(m._gemini,"text",summarize)
    live._session_log=["too short"];await live._save_session_summary();summarize.assert_not_called()
    live._session_log=[f"turn-{i:02}" for i in range(45)]
    await live._save_session_summary();save.assert_called_once_with("Summary","Urdu")
    prompt=summarize.call_args.args[0]
    assert "Urdu" in prompt and "turn-00" not in prompt and "turn-44" in prompt and not live._session_log


@pytest.mark.asyncio
@pytest.mark.parametrize("failure",["missing_session","send_error","permission_error","close_camera"])
async def test_camera_pending_cleanup_paths(live,runtime_module,monkeypatch,failure):
    monkeypatch.setattr(runtime_module,"_capture_camera",lambda:(b"fixture","image/jpeg"))
    live.session=NS(send_client_content=AsyncMock())
    await live._execute_tool(fc("screen_process",angle="camera"))
    assert live._vision_busy
    if failure=="missing_session":
        live.session=None
        assert not await live._flush_pending_vision()
    elif failure=="send_error":
        live.session.send_client_content.side_effect=ConnectionError("offline")
        with pytest.raises(ConnectionError): await live._flush_pending_vision()
    elif failure=="permission_error":
        monkeypatch.setattr(security_hub,"is_permitted",Mock(side_effect=OSError("settings unavailable")))
        assert not await live._flush_pending_vision()
        live.session.send_client_content.assert_not_awaited()
    else:
        await live._execute_tool(fc("close_camera"))
        assert not await live._flush_pending_vision()
        live.session.send_client_content.assert_not_awaited()
    assert live._pending_vision is None and not live._vision_busy
    assert not live._vision_cam_active and not live._vision_close_pending
    live.ui.stop_camera_stream.assert_called_once()


@pytest.mark.asyncio
@pytest.mark.parametrize("scenario",["revoked","empty","preview_error","cancelled"])
async def test_camera_capture_validation_and_cancellation(live,runtime_module,monkeypatch,scenario):
    m=runtime_module
    if scenario=="revoked":
        monkeypatch.setattr(security_hub,"is_permitted",lambda _:False)
    if scenario=="preview_error":
        live.ui.start_camera_stream.side_effect=RuntimeError("preview failed")
    if scenario=="cancelled":
        started=asyncio.Event()
        release=asyncio.Event()
        class FixtureLoop:
            async def run_in_executor(self,*_):
                started.set();await release.wait()
        # Limit this patch to the runtime's lookup, without touching stdlib's
        # global asyncio object used to schedule/cancel the task.
        mock_asyncio=NS(get_event_loop=lambda:FixtureLoop())
        monkeypatch.setattr(m,"asyncio",mock_asyncio)
        task=asyncio.create_task(live._execute_tool(fc("screen_process",angle="camera")))
        await asyncio.wait_for(started.wait(),1);task.cancel()
        with pytest.raises(asyncio.CancelledError): await task
    else:
        monkeypatch.setattr(m,"_capture_camera",lambda:(b"" if scenario=="empty" else b"fixture","image/jpeg"))
        res=await live._execute_tool(fc("screen_process",angle="camera"));assert "failed" in res.response["result"]
    assert not live._vision_busy and live._pending_vision is None
    if scenario=="preview_error":live.ui.stop_camera_stream.assert_called_once()
    else:live.ui.start_camera_stream.assert_not_called()


@pytest.mark.parametrize("caps,vision,tools",[(None,True,True),({"vision":False,"tools":True},False,True),({"vision":True,"tools":False},False,False)])
def test_build_real_live_config(live,runtime_module,monkeypatch,caps,vision,tools):
    m=runtime_module
    from core import voice_guard, platform_support
    monkeypatch.setattr(cm,"load_api_keys",lambda:{"assistant_name":"AYAT","user_name":"Fixture"})
    monkeypatch.setattr(m,"load_memory",lambda:{})
    monkeypatch.setattr(m,"format_memory_for_prompt",lambda _:"Memory fixture")
    monkeypatch.setattr(m,"_load_system_prompt",lambda:"{assistant_name} {capabilities} {limits}")
    monkeypatch.setattr(voice_guard,"build_personality_context",lambda:"Hindustani fixture")
    monkeypatch.setattr(platform_support,"detect",lambda:{})
    monkeypatch.setattr(platform_support,"describe_for_model",lambda _:[])
    monkeypatch.setattr(m,"get_voice",lambda:"Aoede")
    monkeypatch.setattr(m,"get_proactive_audio_enabled",lambda:True)
    monkeypatch.setattr(m,"get_turn_tuning",lambda:{"enabled":True,"silence_ms":600,"prefix_ms":120,"start_sensitivity":"high","end_sensitivity":"low"})
    monkeypatch.setattr(m,"get_media_resolution",lambda:"medium")
    monkeypatch.setattr(m,"get_thinking_enabled",lambda:True)
    live._engine_caps=caps;live._resume_handle="fixture-handle"
    cfg=live._build_config()
    names={d.name for tool in cfg.tools for d in tool.function_declarations or []}
    assert ("screen_process" in names) is vision
    assert bool(names) is tools
    assert cfg.session_resumption.handle=="fixture-handle"
    assert cfg.speech_config.voice_config.prebuilt_voice_config.voice_name=="Aoede"
    assert cfg.realtime_input_config.automatic_activity_detection.silence_duration_ms==600
    assert cfg.thinking_config.thinking_budget==-1
    assert "Fixture" in str(cfg.system_instruction) and "Memory fixture" in str(cfg.system_instruction)
    assert ("Your sight is not continuous" in str(cfg.system_instruction)) is vision


@pytest.mark.parametrize("sensitivity",["high","low","default"])
def test_tuning_options(live,runtime_module,monkeypatch,sensitivity):
    m=runtime_module
    monkeypatch.setattr(m,"get_turn_tuning",lambda:{"enabled":True,"silence_ms":500,"prefix_ms":100,"start_sensitivity":sensitivity,"end_sensitivity":sensitivity})
    monkeypatch.setattr(m,"get_media_resolution",lambda:"default")
    monkeypatch.setattr(m,"get_thinking_enabled",lambda:False)
    cfg=live._tuning_config();detect=cfg["realtime_input_config"].automatic_activity_detection
    assert detect.silence_duration_ms==500 and "thinking_config" not in cfg and "media_resolution" not in cfg
    if sensitivity=="default":assert detect.start_of_speech_sensitivity is None and detect.end_of_speech_sensitivity is None
    else:assert sensitivity.upper() in str(detect.start_of_speech_sensitivity) and sensitivity.upper() in str(detect.end_of_speech_sensitivity)
    monkeypatch.setattr(m,"get_turn_tuning",lambda:{"enabled":False})
    assert live._tuning_config()=={}


@pytest.mark.parametrize("mode,model,missing",[("gemini","",[]),("pipeline","",[]),("pipeline","fixture",["key"]),("pipeline","fixture",[])])
def test_resolve_provider_capabilities(live,runtime_module,monkeypatch,mode,model,missing):
    from providers import registry
    monkeypatch.setattr(cm,"get_provider_mode",lambda:mode)
    monkeypatch.setattr(cm,"get_pipeline",lambda:{"llm":model,"tts":"neural"})
    monkeypatch.setattr(cm,"get_provider_config",lambda _: {})
    monkeypatch.setattr(cm,"save_provider_config",Mock())
    monkeypatch.setattr(runtime_module,"_gemini_usable",lambda:False)
    monkeypatch.setattr(registry,"missing_fields",lambda *_:missing)
    llm=NS(caps={"vision":True,"tools":True},ensure_vision_known=lambda callback:(callback({"vision":True}) or True))
    build=Mock(return_value=llm);monkeypatch.setattr(registry,"build",build)
    result=live._resolve_engine_caps()
    if mode=="pipeline" and model and not missing:
        assert result=={"vision":True,"tools":True,"audio_out":True}
        build.assert_called_once_with("fixture",{})
        cm.save_provider_config.assert_called_once_with("fixture",{"vision":True})
    else:
        assert result is None;build.assert_not_called()
        if mode=="pipeline":assert "unavailable" in live.ui.write_log.call_args.args[0]


@pytest.mark.asyncio
@pytest.mark.parametrize("local",[False,True])
async def test_session_context_closes_and_clears_engine(live,runtime_module,monkeypatch,local):
    m=runtime_module
    from contextlib import asynccontextmanager
    from providers import registry, engine_pipeline
    if local:
        live._engine_caps={"tools":True}
        monkeypatch.setattr(cm,"get_pipeline",lambda:{"llm":"fixture","stt":"","tts":""})
        monkeypatch.setattr(cm,"get_provider_config",lambda _: {})
        monkeypatch.setattr(registry,"build",lambda *_:object())
        engine=NS(close=AsyncMock(),auto_turn=False)
        monkeypatch.setattr(engine_pipeline,"PipelineEngine",Mock(return_value=engine))
        async with live._open_session("model",object()) as session:
            assert session is engine and live._engine is engine and engine.auto_turn
            gate = engine_pipeline.PipelineEngine.call_args.kwargs["mic_allowed"]
            assert gate()
            live.ui.muted = True
            assert not gate()
            live.ui.muted = False
            monkeypatch.setattr(m.inputlock, "held", lambda: True)
            assert not gate()
            monkeypatch.setattr(m.inputlock, "held", lambda: False)
            monkeypatch.setattr(security_hub, "is_permitted", lambda _: False)
            assert not gate()
        assert live._engine is None;engine.close.assert_awaited_once()
    else:
        trace=[];fixture=object()
        @asynccontextmanager
        async def connect(**kw):
            trace.append(kw);yield fixture;trace.append("closed")
        client=Mock(return_value=NS(aio=NS(live=NS(connect=connect))))
        monkeypatch.setattr(m.genai,"Client",client)
        monkeypatch.setattr(m,"_get_api_key",lambda:"fixture-key")
        monkeypatch.setattr(m,"get_voice",lambda:"Aoede")
        monkeypatch.delenv("AYAT_GEMINI_FREE_KEY_SHA256", raising=False)
        with pytest.raises(RuntimeError, match="billing unverified"):
            async with live._open_session("fixture-model", "cfg"):
                pytest.fail("unattested session opened")
        client.assert_not_called()
        monkeypatch.setenv("AYAT_GEMINI_FREE_KEY_SHA256", hashlib.sha256(b"fixture-key").hexdigest())
        async with live._open_session("fixture-model","cfg") as session:assert session is fixture
        assert trace==[{"model":"fixture-model","config":"cfg"},"closed"]
        client.assert_called_once_with(api_key="fixture-key",http_options={"api_version":"v1alpha"})


@pytest.mark.asyncio
@pytest.mark.parametrize("stop_check,expected", [(1, False), (2, False), (3, False), (None, True)])
async def test_remote_dashboard_rechecks_stop_before_dispatch(live, monkeypatch, stop_check, expected):
    # A real relay coroutine consuming a disposable command, not a real device.
    drained = asyncio.Event()
    reads = 0
    checks = 0

    async def get():
        nonlocal reads
        reads += 1
        if reads == 1:
            return "fixture command"
        drained.set()
        await asyncio.Event().wait()

    def blocked():
        nonlocal checks
        checks += 1
        return stop_check is not None and checks >= stop_check

    live._dashboard = NS(_command_queue=NS(get=get), remote_command_allowed=lambda _command: True)
    live.session = NS(send_client_content=AsyncMock())
    monkeypatch.setattr(security_hub, "tool_execution_blocked", blocked)
    task = asyncio.create_task(live._process_dashboard_commands())
    try:
        await asyncio.wait_for(drained.wait(), 2)
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    if expected:
        live.session.send_client_content.assert_awaited_once_with(
            turns={"role": "user", "parts": [{"text": "fixture command"}]}, turn_complete=True)
    else:
        live.session.send_client_content.assert_not_awaited()


@pytest.mark.asyncio
async def test_mic_sender_drops_stale_frames_and_sends_real_blob(live,monkeypatch):
    live.out_queue=asyncio.Queue();done=asyncio.Event()
    async def send(**kwargs):
        assert kwargs["audio"].data==b"fresh";done.set()
    live.session=NS(send_realtime_input=AsyncMock(side_effect=send))
    live.out_queue.put_nowait({"data":b"old","captured_at":time.monotonic()-3})
    live.out_queue.put_nowait({"data":b"fresh","mime_type":"audio/pcm"})
    t=asyncio.create_task(live._send_realtime())
    try:await asyncio.wait_for(done.wait(),1)
    finally:
        t.cancel();await asyncio.gather(t,return_exceptions=True)
    live.session.send_realtime_input.assert_awaited_once()


@pytest.mark.asyncio
async def test_mic_sender_discards_buffer_when_permission_revoked(live, monkeypatch):
    live.out_queue = asyncio.Queue()
    discarded = asyncio.Event()
    live._engine = NS(discard_microphone=Mock(side_effect=discarded.set))
    live.session = NS(send_realtime_input=AsyncMock())
    monkeypatch.setattr(security_hub, "is_permitted", lambda _: False)
    live.out_queue.put_nowait({"data": b"fixture"})
    task = asyncio.create_task(live._send_realtime())
    try:
        await asyncio.wait_for(discarded.wait(), 1)
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    live._engine.discard_microphone.assert_called_once()
    live.session.send_realtime_input.assert_not_awaited()


@pytest.mark.asyncio
async def test_receive_real_provider_event_sequence(live,runtime_module):
    from providers.base import Msg, FunctionCall
    live.audio_in_queue=asyncio.Queue();live._turn_done_event=asyncio.Event()
    live._asst_name="AYAT";live._dashboard=NS(broadcast=AsyncMock())
    live._action_registry.has.return_value=True;live._action_registry.run.return_value="fixture tool response"
    events=[Msg(session_resumption_update=NS(resumable=True,new_handle="resume-fixture")),
            Msg.heard("सलाम"),Msg.said("A sufficiently long answer"),Msg.said("A sufficiently long answer"),
            Msg.audio(b"a"*5000),Msg.calls([FunctionCall(name="fixture",args={},id="1")]),Msg.turn_end()]
    async def receive():
        for item in events:yield item
        raise ConnectionError("fixture stream ended")
    live.session=NS(receive=receive,send_tool_response=AsyncMock())
    with pytest.raises(ConnectionError,match="fixture stream ended"):
        await live._receive_audio()
    await asyncio.sleep(0)
    assert live._resume_handle=="resume-fixture"
    assert live._session_log==["User: सलाम","AYAT: A sufficiently long answer"]
    assert [len(live.audio_in_queue.get_nowait()) for _ in range(3)]==[2400,2400,200]
    assert live._turn_done_event.is_set()
    result=live.session.send_tool_response.call_args.kwargs["function_responses"][0]
    assert result.response["result"]=="fixture tool response"
    assert live._dashboard.broadcast.await_count==2


@pytest.mark.asyncio
async def test_startup_briefing_greeting_only(live,runtime_module,monkeypatch):
    m=runtime_module
    monkeypatch.setattr(m,"get_brief_enabled",lambda:True)
    monkeypatch.setattr(m,"load_memory",lambda:{"identity":{"name":{"value":"Fixture"},"language":"Urdu"}})
    news=Mock(side_effect=AssertionError("news explicitly disabled"));monkeypatch.setattr(m,"_fetch_news_sync",news)
    monkeypatch.setattr(m,"pop_last_session",lambda:None)
    live.session=NS(send_client_content=AsyncMock())
    await live._send_startup_briefing({"news":False,"speak_news":False})
    text=live.session.send_client_content.call_args.kwargs["turns"]["parts"][0]["text"]
    assert "Greet the user once" in text and "Fixture" in text and "Urdu" in text
    news.assert_not_called()


@pytest.mark.parametrize("exception",[ImportError("missing sounddevice"), OSError("library unavailable"), RuntimeError("PortAudio host API unavailable")])
@pytest.mark.asyncio
async def test_runtime_import_survives_optional_audio_backend_errors(monkeypatch,exception):
    import builtins
    original=builtins.__import__
    def failing_import(name,*args,**kwargs):
        if name=="sounddevice":raise exception
        return original(name,*args,**kwargs)
    with monkeypatch.context() as m:
        m.setattr(builtins,"__import__",failing_import)
        module=load_runtime_module()
    assert module.sd is None
    fixture=module.JarvisLive.__new__(module.JarvisLive);fixture.ui=Mock()
    await fixture._listen_audio()
    assert "microphone unavailable" in fixture.ui.write_log.call_args.args[0]
    assert "text and phone remain available" in fixture.ui.write_log.call_args.args[0]
