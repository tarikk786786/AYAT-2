"""Hermetic task lifecycle, storage, scheduler and cloud protocol regressions."""
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock

import pytest

from core.tasks import agents, store
from core.tasks.engine import TaskEngine, trim_turns
from core.tasks.brain import NoModel
from core.tasks.tools import TaskTools
from core.routines.engine import RoutineEngine


@pytest.fixture(autouse=True)
def isolated_tool_gate(monkeypatch):
    from core import security_hub
    monkeypatch.setattr(security_hub, "tool_execution_blocked", lambda: False)


def test_task_store_roundtrip_atomic_failure_and_invalid_ids(tmp_path, monkeypatch):
    root = tmp_path / "tasks"
    db = store.TaskStore(root)
    original = {"id": "first", "created": 1, "status": "queued", "events": []}
    db.create(original)
    original["status"] = "bad"
    assert db.get("first")["status"] == "queued"
    db.save_turns("first", [{"role": "user", "text": "hello"}], "sq1")
    assert store.TaskStore(root).load_turns("first", "sq1")[0]["text"] == "hello"
    for bad in ("../escape", "a/b", "..", "C:\\bad", "x" * 81):
        with pytest.raises(ValueError):
            db.workdir(bad)
        with pytest.raises(ValueError):
            db.save_turns("first", [], bad)
        with pytest.raises(ValueError):
            db.create({"id": bad})
    (root / "wrong.json").write_text('{"id":"../escape"}', encoding="utf-8")
    assert len(store.TaskStore(root).all()) == 1
    monkeypatch.setattr(store, "write_json", Mock(side_effect=OSError("disk full")))
    with pytest.raises(OSError):
        db.update("first", status="done")
    assert db.get("first")["status"] == "queued"
    with pytest.raises(OSError):
        db.create({"id": "second"})
    assert db.get("second") is None


def test_store_prunes_finished_only(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "_KEEP_FINISHED", 1)
    db = store.TaskStore(tmp_path)
    db.create({"id":"old", "status":"done", "created":1})
    db.save_turns("old", [{"role":"user"}])
    db.workdir("old").mkdir()
    db.create({"id":"active", "status":"running", "created":2})
    db.create({"id":"new", "status":"done", "created":3})
    assert db.get("old") is None
    assert not db.workdir("old").exists()
    assert db.load_turns("old") == []
    assert [x["id"] for x in db.all()] == ["active", "new"]
    db.update("new", events=list(range(250)))
    assert db.get("new")["events"] == list(range(50, 250))


def profile(name="general", mode="agent", tools="notes, write_file", minutes="10"):
    return f"---\nname: {name}\nmode: {mode}\ntools: {tools}\nminutes: {minutes}\nrounds: 9000\n---\nDo the work."


@pytest.mark.parametrize("document", ["missing", profile(name="../bad"), profile(mode="unknown"),
                                     profile(tools=""), profile(minutes="lots"), profile()[:-12]])
def test_invalid_profile(document):
    with pytest.raises(ValueError):
        agents.parse(document)


def test_profiles_override_and_fallback(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir(); b.mkdir()
    (a / "first.md").write_text(profile(minutes="1"), encoding="utf-8")
    (b / "second.md").write_text(profile(minutes="2000"), encoding="utf-8")
    (b / "broken.md").write_text("invalid", encoding="utf-8")
    log = Mock()
    result = agents.load([a, b], log)
    assert result["general"].minutes == 720 and result["general"].rounds == 1000
    assert result["general"].file == "second.md"
    assert log.called
    assert agents.load([tmp_path / "absent"])["general"] == agents.FALLBACK


def test_task_tools_deny_unsafe_actions_and_dedicate_file_scope(tmp_path, monkeypatch):
    from core import security_hub
    tools = TaskTools(tmp_path / "task", ["notes", "write_file", "search_web", "recall_memory", "shell", "file_processor"])
    assert tools.has_web and "recall_memory" not in tools.names and "shell" not in tools.names
    assert "No notes" in tools.execute("notes", {"action":"read"})
    assert "added" in tools.execute("notes", {"action":"add", "text":"an actual finding"})
    assert "actual finding" in tools.execute("notes", {})
    assert "saved" in tools.execute("write_file", {"path":"nested/output.txt", "content":"actual output"})
    assert (tools.workdir / "files/nested/output.txt").read_text() == "actual output"
    assert "outside" in tools.execute("write_file", {"path":"../../escape", "content":"bad"})
    assert "not available" in tools.execute("shell", {})
    assert "running code is not available" in tools.execute("file_processor", {"action":" run ", "file_path":"x.py"})
    assert "outside" in tools.execute("file_processor", {"action":"extract", "file_path":"input.zip", "destination":"../escape"})
    assert "larger than" in tools.execute("write_file", {"content":"x" * 2_000_001})
    monkeypatch.setattr(security_hub, "tool_execution_blocked", lambda: True)
    assert "emergency stop" in tools.execute("write_file", {"path":"blocked.txt", "content":"bad"})
    assert not (tools.workdir / "files/blocked.txt").exists()


def make_engine(tmp_path, ask, clock, notify=None):
    return TaskEngine(tmp_path / "tasks", tmp_path / "reports", [], autostart=False,
                      ask_fn=ask, clock=lambda: clock[0], notify=notify,
                      context_fn=lambda: {"assistant_name":"AYAT", "user_name":"QA", "language":"Hindi"})


def run_task(engine, tid):
    engine._dispatch()
    engine._workers[tid].join(5)
    assert not engine._workers[tid].is_alive()
    return engine.get(tid)


def test_task_lifecycle_attachment_dedup_and_report(tmp_path):
    clock = [1000.0]
    calls = [{"id": "a", "name":"notes", "args":{"action":"add","text":"one finding"}},
             {"id": "b", "name":"notes", "args":{"action":"add","text":"one finding"}}]
    ask = Mock(side_effect=[{"text":"working", "calls":calls}, {"text":"final verified result", "calls":[]}])
    notify = Mock()
    engine = make_engine(tmp_path, ask, clock, notify)
    attachment = tmp_path / "notes.txt"
    attachment.write_text("input")
    with pytest.raises(ValueError):
        engine.start(" ")
    task = engine.start("Write report", files=[str(attachment)], extra={"status":"bad", "tag":"qa"})
    tid = task["id"]
    assert task["status"] == "queued" and task["tag"] == "qa"
    assert engine.steer(tid, "include findings")
    result = run_task(engine, tid)
    assert result["status"] == "done" and result["result"] == "final verified result"
    assert "final verified result" in Path(result["report"]).read_text(encoding="utf-8")
    assert (engine.store.workdir(tid) / "notes.md").read_text().count("one finding") == 1
    assert (engine.store.workdir(tid) / "inputs/notes.txt").read_text() == "input"
    assert "include findings" in str(ask.call_args_list)
    assert notify.call_count >= 3
    assert not engine.cancel(tid)
    engine.shutdown(1)


def test_task_schedule_quota_resume_and_cancel(tmp_path):
    clock = [500.0]
    ask = Mock(side_effect=[NoModel("quota", True), {"text":"recovered"}, NoModel("not configured", False)])
    engine = make_engine(tmp_path, ask, clock)
    tid = engine.start("future job", not_before=600)["id"]
    engine._dispatch()
    assert not ask.called and engine.get(tid)["status"] == "scheduled"
    clock[0] = 600
    waiting = run_task(engine, tid)
    assert waiting["status"] == "waiting_quota"
    clock[0] = waiting["quota_until"] + 1
    assert run_task(engine, tid)["status"] == "done"
    tid2 = engine.start("no model")["id"]
    assert run_task(engine, tid2)["status"] == "failed"
    tid3 = engine.start("cancel me", not_before=clock[0]+999)["id"]
    assert engine.cancel(tid3) and engine.get(tid3)["status"] == "cancelled"
    engine.shutdown()


def test_task_resume_after_restart_and_trim(tmp_path):
    clock = [1000.]
    engine = make_engine(tmp_path, Mock(), clock)
    tid = engine.start("resume me")["id"]
    engine.store.update(tid, status="running", started=1000.0)
    engine.store.save_turns(tid, [{"role":"user","text":"checkpoint"}])
    engine.shutdown()
    resumed = make_engine(tmp_path, Mock(return_value={"text":"resumed"}), clock)
    assert resumed.get(tid)["attempts"] == 1
    assert run_task(resumed, tid)["status"] == "done"
    turns = [{"role":"user", "text":"start"}] + [
        {"role":"tool", "results":[{"id":str(i),"result":"x"*3000}]} for i in range(15)]
    trimmed = trim_turns(turns, limit=1000)
    assert trimmed[0] == turns[0] and len(str(trimmed)) < len(str(turns))
    assert turns[1]["results"][0]["result"] == "x"*3000
    resumed.shutdown()


def test_routine_startup_idle_time_quiet_and_persistence(tmp_path):
    now = [datetime(2030, 1, 1, 10, tzinfo=timezone.utc).timestamp()]
    host = Mock()
    host.ready.return_value = True
    host.idle_seconds.return_value = 600
    path = tmp_path / "routines.json"
    engine = RoutineEngine(path, host, clock=lambda: now[0], mono=lambda: now[0],
                           tz_fn=lambda: timezone.utc, autostart=False)
    startup = engine.add("greeting", "say", "hello", {"type":"startup"})
    idle = engine.add("idle", "prompt", "check work", {"type":"idle","minutes":2,"cooldown":20})
    timed = engine.add("later", "task", "make report",
                       {"type":"time","rule":{"type":"once","at_ts":now[0]+60}})
    engine.session_started(True)
    engine.tick(); engine.tick()
    host.say.assert_called_once_with("hello")
    assert "check work" in host.prompt.call_args.args[0]
    assert host.prompt.call_count == 1
    now[0] += 61
    engine.tick()
    host.start_task.assert_called_once()
    assert engine.get(timed["id"]) is None
    engine.set_quiet_hours("09:00-11:00")
    now[0] += 1300
    engine.tick()
    assert host.prompt.call_count == 1
    assert engine.run_now(idle["id"]) == "ran"
    assert host.prompt.call_count == 2
    restored = RoutineEngine(path, host, autostart=False)
    assert restored.get(startup["id"])["runs"] == 1
    assert restored.quiet_hours() == "09:00-11:00"
    assert restored.remove(startup["id"])
    engine.shutdown(); restored.shutdown()


def test_cloud_pairing_wake_and_briefing_validation():
    from core import cloud
    secret = cloud.new_secret()
    fingerprint = cloud.fingerprint_der(b"fixture")
    code = cloud.make_pair_code("localhost", 8443, secret, fingerprint)
    assert cloud.parse_pair_code(code) == {"host":"localhost","port":8443,"secret":secret,"fingerprint":fingerprint}
    for bad in ("invalid", code.replace("8443","0"), code.replace("8443","99999"), code[:-64]+"z"*64):
        with pytest.raises(ValueError):
            cloud.parse_pair_code(bad)
    assert cloud.secret_matches(secret, secret) and not cloud.secret_matches(secret, secret+"x")
    assert cloud.magic_packet("01:02:03:04:05:06") == b"\xff"*6 + bytes(range(1,7))*16
    with pytest.raises(ValueError):
        cloud.normalise_mac("bad")
    assert cloud.reminder_button(cloud.BTN_10) == 10
    assert cloud.reminder_button("not a button") is None
    brief = cloud.normalise_briefing({"times":"8:00, 19:30, bad", "length":"detailed", "topics":"science, local", "updated":"bad"})
    assert brief["times"] == ["08:00","19:30"]
    assert brief["topics"] == ["science","local"] and brief["updated"] == 0


def test_cloud_state_delivery_persistence_and_chat_isolation(tmp_path, monkeypatch):
    from core import cloud
    state = cloud.CloudState(tmp_path)
    assert not state.desktop_online()
    state.desktop_seen({"version":"QA"})
    assert state.desktop_info()["online"]
    state.desktop_gone()
    assert not state.desktop_online()
    first = state.queue_command("test","example")
    assert state.pending_commands()[0]["id"] == first["id"]
    assert state.take_commands()[0]["status"] == "delivered"
    assert state.take_commands() == []
    callback = Mock()
    state.on_command_output(first["id"], callback)
    assert state.command_output(first["id"], {"done":True})
    callback.assert_called_once_with({"done":True})
    assert not state.command_output(first["id"], {"done":True})
    state.push_desk_event("status", state="ready")
    events, seq = state.desk_events_after(0)
    assert events[0]["state"] == "ready" and seq == 1
    state.add_memory_delta("add","facts","example","value")
    assert state.memory_deltas_after(0)[0][0]["value"] == "value"
    state.set_last_reminder(101, "private test reminder")
    assert state.last_reminder(202) is None
    assert state.last_reminder(101)["text"] == "private test reminder"
    state.save_history("chat", [{"role":"user","text":"example"},{"role":"model","text":"answer"}])
    reopened = cloud.CloudState(tmp_path)
    assert reopened.history("chat")[1]["text"] == "answer"
    monkeypatch.setattr(cloud.os, "replace", Mock(side_effect=OSError("disk full")))
    with pytest.raises(OSError):
        state.queue_command("fail")
    assert state.pending_commands() == []
