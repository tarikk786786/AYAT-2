"""Cloud persistence and model-dispatch contracts; no external services."""
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest

from core import cloud, security_hub
from memory import config_manager


@pytest.fixture
def state(tmp_path):
    return cloud.CloudState(tmp_path)


@pytest.fixture(autouse=True)
def isolated_gate(monkeypatch):
    monkeypatch.setattr(security_hub, "tool_execution_blocked", lambda: False)


def test_document_atomic_cache_and_aliases(tmp_path, monkeypatch):
    doc = cloud._Doc(tmp_path / "state.json", {"items": []})
    supplied = {"note": ["original"]}
    doc.update(lambda d: d["items"].append(supplied))
    supplied["note"].append("mutated")
    data = doc.read()
    data["items"].clear()
    assert doc.read() == {"items": [{"note": ["original"]}]}
    original = doc.path.read_bytes()
    monkeypatch.setattr(cloud.os, "replace", Mock(side_effect=OSError("disk full")))
    with pytest.raises(OSError):
        doc.update(lambda d: d["items"].clear())
    assert doc.path.read_bytes() == original
    assert doc.read()["items"]
    assert not doc.path.with_suffix(".tmp").exists()


def test_doc_corrupt_read_defaults_are_not_shared(tmp_path):
    path = tmp_path / "invalid.json"
    path.write_text("broken", encoding="utf-8")
    initial = {"values": []}
    doc = cloud._Doc(path, initial)
    doc.update(lambda data: data["values"].append("fixture"))
    assert initial == {"values": []}
    assert cloud._Doc(path, initial).read() == {"values": ["fixture"]}


def test_presence_stale_reconnect_and_reopen(state, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(cloud.time, "time", lambda: clock[0])
    monkeypatch.setattr(cloud.time, "monotonic", lambda: clock[0])
    assert state.desktop_info() == {"online": False, "seconds_since_seen": None}
    assert state.desktop_seen({"version": "fixture"}) is None
    assert state.desktop_info()["version"] == "fixture"
    clock[0] += 31
    assert state.desktop_seen({}) is None
    assert state._meta.read()["desk_last_seen"] == 1031.0
    clock[0] += cloud.DESKTOP_STALE
    assert not state.desktop_online()
    assert state.desktop_seen({"ready": True}) == 1031.0
    assert cloud.CloudState(state.dir).desktop_online() is False
    state.desktop_gone()
    assert state.desktop_info()["seconds_since_seen"] is None


def test_listener_registered_before_notification(state, monkeypatch):
    seen = Mock()
    def immediate_poll():
        cmd, = state.take_commands()
        assert state.command_output(cmd["id"], {"done": True, "text": "result"})
    monkeypatch.setattr(state, "_notify", immediate_poll)
    state.queue_command("system", on_output=seen)
    seen.assert_called_once_with({"done": True, "text": "result"})


def test_failed_queue_cleans_listener(state, monkeypatch):
    monkeypatch.setattr(cloud.os, "replace", Mock(side_effect=OSError("disk error")))
    with pytest.raises(OSError):
        state.queue_command("system", on_output=Mock())
    assert state._listeners == {} and state.pending_commands() == []


def test_expiry_releases_listener_and_reports_once(state, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(cloud.time, "time", lambda: clock[0])
    callback = Mock()
    cmd = state.queue_command("system", on_output=callback)
    clock[0] += cloud.COMMAND_TTL + 1
    assert state.take_commands() == []
    expired, = state.expired_commands()
    assert expired["id"] == cmd["id"] and expired["status"] == "expired"
    assert state.expired_commands() == []
    assert not state.command_output(cmd["id"], {"done": True})
    callback.assert_not_called()


def test_concurrent_delivery_is_exactly_once_for_all_commands(state):
    callbacks = [Mock() for _ in range(105)]
    with ThreadPoolExecutor(8) as pool:
        cmds = list(pool.map(lambda cb: state.queue_command("system", on_output=cb), callbacks))
        batches = list(pool.map(lambda _: state.take_commands(), range(4)))
    delivered = [c["id"] for batch in batches for c in batch]
    assert len(delivered) == len(set(delivered)) == len(cmds)
    assert set(delivered) == {c["id"] for c in cmds}
    for c, callback in zip(cmds, callbacks):
        assert state.command_output(c["id"], {"done": True})
        callback.assert_called_once()


def test_callback_failure_is_logged_and_not_replayed(state, monkeypatch):
    say = Mock()
    monkeypatch.setattr(cloud, "_say", say)
    cmd = state.queue_command("system", on_output=Mock(side_effect=RuntimeError("fixture")))
    state.take_commands()
    assert state.command_output(cmd["id"], {"done": False})
    assert state.command_output(cmd["id"], {"done": True})
    assert not state.command_output(cmd["id"], {"done": True})
    assert say.call_count == 2


def test_event_delta_retention_and_restart(state):
    for n in range(205):
        state.push_desk_event("fixture", index=n)
    for n in range(505):
        state.add_memory_delta("set", "notes", str(n), "value")
    reopened = cloud.CloudState(state.dir)
    events, seq = reopened.desk_events_after(0)
    deltas, mseq = reopened.memory_deltas_after(0)
    assert (len(events), seq, events[0]["seq"]) == (200, 205, 6)
    assert (len(deltas), mseq, deltas[0]["seq"]) == (500, 505, 6)
    assert reopened.desk_events_after(205) == ([], 205)
    assert reopened.memory_deltas_after(504)[0][0]["key"] == "504"


def test_legacy_job_history_and_activity(state, monkeypatch):
    assert state.close_interrupted_jobs() == []
    state._jobs.update(lambda jobs: jobs.update({
        "first": {"id": "first", "created": 1, "status": "queued"},
        "second": {"id": "second", "created": 2, "status": "running", "result": "partial"},
        "third": {"id": "third", "created": 3, "status": "done"}}))
    closed = state.close_interrupted_jobs()
    assert {j["id"] for j in closed} == {"first", "second"}
    assert state.job("second")["result"] == "partial"
    assert state.job("third")["status"] == "done"
    assert state.close_interrupted_jobs() == []
    assert [j["id"] for j in state.jobs()] == ["third", "second", "first"]
    monkeypatch.setattr(cloud.time, "time", lambda: 100.0)
    state.add_activity("job", "x" * 2000)
    assert len(state.activity_since(99)[0]["text"]) == 1500
    assert state.activity_since(100) == []
    assert state.last_brief_ts() == 0
    state.set_last_brief_ts()
    assert cloud.CloudState(state.dir).last_brief_ts() == 100
    state.set_last_reminder(1, "one")
    state.set_last_reminder(2, "two")
    assert state.last_reminder(None)["text"] == "two"
    assert state.last_reminder(1)["text"] == "one"


def test_history_trim_keeps_a_complete_user_turn(state):
    turns = [{"role": "user", "text": "x" * 500},
             {"role": "model", "calls": []}, {"role": "tool", "results": []},
             {"role": "user", "text": "recent"}, {"role": "model", "text": "answer"}]
    state.save_history("a", turns, keep_chars=100)
    assert state.history("a") == turns[-2:]
    assert state.history("b") == []


@pytest.mark.parametrize("offset,minutes", [(330, 330), ("-480", -480), (1440, 0), ("bad", 0), (None, 0)])
def test_timezone_invalid_offset_does_not_crash(monkeypatch, offset, minutes):
    monkeypatch.setattr(config_manager, "load_api_keys", lambda: {"user_tz_offset_min": offset})
    assert cloud.user_tz().utcoffset(None) == timedelta(minutes=minutes)
    assert cloud.user_now().utcoffset() == timedelta(minutes=minutes)


@pytest.mark.parametrize("rule,seconds", [({"type": "once"}, 21600), ({"type": "weekly"}, 7200),
                                            ({"type": "monthly"}, 21600), ({"type": "interval", "minutes": 7}, 420),
                                            ({}, 300)])
def test_routine_grace(rule, seconds):
    assert cloud.routine_grace({"trigger": {"rule": rule}}) == seconds
    assert cloud.routine_grace({"builtin": "briefing"}) == 2700


def test_legacy_schedule_and_fallback_brief():
    now = datetime(2030, 1, 1, 7, tzinfo=timezone.utc)
    assert cloud.normalise_entry({}, now) is None
    single = {"at_ts": (now + timedelta(hours=1)).timestamp()}
    assert cloud.normalise_entry(single, now)["next_ts"] == single["at_ts"]
    daily = cloud.normalise_entry({"daily": "08:30"}, now)
    assert daily["rule"]["type"] == "weekly" and daily["next_ts"] > now.timestamp()
    facts = {"weather": {"place": "Fixture", "now_c": 20, "min_c": 18, "max_c": 22, "rain_chance_pct": 10},
             "today": [{"time": "08:30", "text": "reminder"}], "tasks": [{"task": "report"}]}
    result = cloud.brief_fallback(now, facts, {"test": [{"title": "one"}, {"title": "two"}, {"title": "three"}]})
    assert all(x in result for x in ("Fixture", "08:30", "reminder", "report", "one", "two"))
    assert "three" not in result
    assert cloud.reminder_keyboard()["keyboard"][0] == [cloud.BTN_DONE]


@pytest.fixture
def brain(monkeypatch):
    toolbox = Mock()
    toolbox.declarations.return_value = [{"name": "allowed", "description": "fixture"}]
    toolbox.execute.return_value = "verified result"
    monkeypatch.setattr(cloud, "build_system_prompt", lambda decls: str(decls))
    return cloud.Brain(toolbox, Mock()), toolbox


def call(name="allowed", cid="a", **args):
    return {"id": cid, "name": name, "args": args}


def test_disabled_tools_cannot_execute(brain):
    runner, toolbox = brain
    runner._ask = Mock(return_value={"text": "false claim", "calls": [call()]})
    spoken = Mock()
    result, turns = runner.run([], "question", ctx={}, tools=False, on_text=spoken)
    assert "disabled" in result and "status=failed" in turns[-1]["results"][0]["result"]
    toolbox.execute.assert_not_called()
    toolbox.declarations.assert_not_called()
    assert runner._ask.call_args.args[2] is None
    spoken.assert_called_once_with(result, True)


def test_final_round_denies_extra_call(brain, monkeypatch):
    runner, toolbox = brain
    monkeypatch.setattr(cloud, "CHAT_ROUNDS", 1)
    runner._ask = Mock(side_effect=[{"text": "working", "calls": [call(x=1)]},
                                   {"text": "false claim", "calls": [call(x=2)]}])
    final, turns = runner.run([], "question", ctx={})
    assert "limit" in final and "status=failed" in turns[-1]["results"][0]["result"]
    toolbox.execute.assert_called_once_with("allowed", {"x": 1}, {})
    assert runner._ask.call_args.args[2] is None


def test_offered_tool_dedupe_and_unoffered_denial(brain):
    runner, toolbox = brain
    runner._ask = Mock(side_effect=[
        {"text": "working", "calls": [call(x=1), call("hidden", "b"), call(cid="c", x=1)]},
        {"text": "answer", "calls": []}])
    spoken = Mock()
    history = [{"role": "user", "text": "old"}]
    final, turns = runner.run(history, "new", ctx={}, on_text=spoken)
    assert final == "answer" and history == [{"role": "user", "text": "old"}]
    assert turns[-2]["results"][1]["result"].startswith("status=failed")
    toolbox.execute.assert_called_once_with("allowed", {"x": 1}, {})
    assert [x.args for x in spoken.call_args_list] == [("working", False), ("answer", True)]


def test_tee_retains_logs_even_when_stream_fails():
    stream = Mock()
    stream.write.side_effect = OSError("closed")
    stream.flush.side_effect = OSError("closed")
    sink = deque(maxlen=2)
    tee = cloud._Tee(stream, sink)
    assert tee.write("[12:00:00] fixture\n\nraw\n") == len("[12:00:00] fixture\n\nraw\n")
    assert sink[0] == "[12:00:00] fixture" and sink[1].endswith("raw")
    tee.flush()
    assert tee.isatty is stream.isatty


def test_deploy_preflight_fails_before_shell_or_network(tmp_path, monkeypatch):
    monkeypatch.setattr(cloud, "BASE_DIR", tmp_path)
    monkeypatch.setattr(cloud, "MANIFEST", ("core/cloud.py", "plugins/telegram_remote.py"))
    shell = Mock()
    monkeypatch.setattr(cloud, "_sh", shell)
    with pytest.raises(SystemExit, match="plugins/telegram_remote.py"):
        cloud.deploy("example.invalid", 7443, "", 22)
    shell.assert_not_called()
    for rel in cloud.MANIFEST:
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("fixture", encoding="utf-8")
    cloud._require_manifest()
