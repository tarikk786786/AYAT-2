"""Restart safety for task-local effects using synthetic tools and real task storage."""
from unittest.mock import Mock


from core.tasks.brain import NoModel
from core.tasks.engine import TaskEngine


def call(ident="one", name="notes", args=None):
    return {"id": ident, "name": name, "args": args or {"action": "add", "text": "fixture"}}


def reply(*calls):
    return {"text": "", "calls": list(calls)}


class FixtureTools:
    has_web = False

    def __init__(self, output, after=None):
        self.output, self.after = output, after

    def declarations(self):
        return [{"name": "notes", "description": "fixture", "parameters": {}}]

    def execute(self, name, args):
        with self.output.open("a", encoding="utf-8") as f:
            f.write("effect\n")
        if self.after:
            self.after()
        return "fixture effect recorded"


def engine_at(root, ask, tools, clock):
    return TaskEngine(root / "tasks", root / "reports", [], autostart=False,
                      ask_fn=ask, tools_factory=lambda *_: tools, clock=lambda: clock[0],
                      context_fn=lambda: {"assistant_name": "AYAT"})


def run(engine, tid):
    engine._dispatch()
    engine._workers[tid].join(5)
    assert not engine._workers[tid].is_alive()
    return engine.get(tid)


def test_checkpointed_effect_is_not_repeated_after_restart(tmp_path):
    clock = [1000.]
    output = tmp_path / "effects.txt"
    first = engine_at(tmp_path, Mock(side_effect=[reply(call()), NoModel("quota", True)]),
                      FixtureTools(output), clock)
    tid = first.start("fixture")["id"]
    waiting = run(first, tid)
    assert waiting["status"] == "waiting_quota"
    first.shutdown()
    clock[0] = waiting["quota_until"] + 1
    ask = Mock(side_effect=[reply(call("new-provider-id")), {"text": "complete", "calls": []}])
    second = engine_at(tmp_path, ask, FixtureTools(output), clock)
    assert run(second, tid)["status"] == "done"
    assert output.read_text().splitlines() == ["effect"]
    assert "fixture effect recorded" in str(ask.call_args_list)
    second.shutdown()


def test_interrupted_effect_blocks_restart_before_another_tool(tmp_path):
    clock = [1000.]
    output = tmp_path / "effects.txt"
    tools = FixtureTools(output)
    first = engine_at(tmp_path, Mock(return_value=reply(call(), call("two", args={
        "action": "add", "text": "different"}))), tools, clock)
    tid = first.start("fixture")["id"]
    tools.after = lambda: first._flags[tid].update(halt=True)
    assert run(first, tid)["status"] == "running"
    first.shutdown()
    ask = Mock(side_effect=[reply(call("retry")), {"text": "complete", "calls": []}])
    second = engine_at(tmp_path, ask, FixtureTools(output), clock)
    task = run(second, tid)
    assert task["status"] == "failed"
    assert "uncheckpointed" in task["error"].lower()
    assert not ask.called
    assert output.read_text().splitlines() == ["effect"]
    second.shutdown()


def test_process_exit_leaves_durable_claim_and_no_raw_arguments(tmp_path):
    import subprocess
    import sys
    from core.tasks.effects import EffectLedger, EffectReplayBlocked

    db = tmp_path / "ledger.sqlite3"
    code = ("from pathlib import Path; import os,sys; "
            "from core.tasks.effects import EffectLedger; "
            "EffectLedger(Path(sys.argv[1])).claim('main','notes',"
            "{'action':'add','text':'private-fixture-text'}); os._exit(0)")
    result = subprocess.run([sys.executable, "-c", code, str(db)], timeout=10)
    assert result.returncode == 0
    assert b"private-fixture-text" not in db.read_bytes()
    try:
        EffectLedger(db).assert_clean()
    except EffectReplayBlocked:
        pass
    else:
        raise AssertionError("interrupted process claim was lost")


def test_ledger_disallows_duplicate_claim_without_checkpoint_cache(tmp_path):
    from core.tasks.effects import EffectLedger, EffectReplayBlocked
    ledger = EffectLedger(tmp_path / "ledger.sqlite3")
    assert ledger.claim("main", "search_web", {"query":"fixture"}) is None
    assert not ledger.path.exists()
    a = ledger.claim("main", "write_file", {"path":"a", "content":"fixture"})
    ledger.checkpoint([a])
    ledger.assert_clean()
    try:
        ledger.claim("main", "write_file", {"content":"fixture", "path":"a"})
    except EffectReplayBlocked:
        pass
    else:
        raise AssertionError("same effect was re-claimed")
    b = ledger.claim("sq1", "write_file", {"path":"a", "content":"fixture"})
    assert a != b
    ledger.checkpoint([b])
    ledger.assert_clean()


def test_corrupt_ledger_fails_before_model_or_tool(tmp_path):
    clock = [1000.]
    output = tmp_path / "effects.txt"
    ask = Mock(return_value=reply(call()))
    engine = engine_at(tmp_path, ask, FixtureTools(output), clock)
    tid = engine.start("fixture")["id"]
    engine.store.effect_ledger(tid).path.write_bytes(b"not a database")
    assert run(engine, tid)["status"] == "failed"
    assert not ask.called
    assert not output.exists()
    engine.shutdown()


def test_checkpoint_save_failure_keeps_pending_claim(tmp_path):
    from unittest.mock import patch
    clock = [1000.]
    output = tmp_path / "effects.txt"
    engine = engine_at(tmp_path, Mock(return_value=reply(call())), FixtureTools(output), clock)
    tid = engine.start("fixture")["id"]
    original = engine.store.save_turns

    def save(tid, turns, key=""):
        if turns and turns[-1]["role"] == "tool":
            raise OSError("injected checkpoint write failure")
        return original(tid, turns, key)

    with patch.object(engine.store, "save_turns", side_effect=save):
        assert run(engine, tid)["status"] == "failed"
    assert output.read_text().splitlines() == ["effect"]
    from core.tasks.effects import EffectReplayBlocked
    try:
        engine.store.effect_ledger(tid).assert_clean()
    except EffectReplayBlocked:
        pass
    else:
        raise AssertionError("failed checkpoint incorrectly released claim")
    engine.shutdown()


def test_real_notes_tool_restart_deduplication(tmp_path):
    from unittest.mock import patch
    from core.tasks.tools import TaskTools
    clock = [1000.]
    workdir = tmp_path / "local-tools"
    tools = TaskTools(workdir, ["notes"])
    ask = Mock(side_effect=[reply(call()), NoModel("quota", True)])
    first = engine_at(tmp_path, ask, tools, clock)
    tid = first.start("fixture")["id"]
    with patch("core.security_hub.tool_execution_blocked", return_value=False):
        waiting = run(first, tid)
    assert waiting["status"] == "waiting_quota"
    first.shutdown()
    clock[0] = waiting["quota_until"] + 1
    second = engine_at(tmp_path, Mock(side_effect=[reply(call("new-id")),
                        {"text":"complete", "calls":[]}]), TaskTools(workdir, ["notes"]), clock)
    with patch("core.security_hub.tool_execution_blocked", return_value=False):
        assert run(second, tid)["status"] == "done"
    assert (workdir / "notes.md").read_text(encoding="utf-8").count("fixture") == 1
    second.shutdown()


def test_research_finding_uses_persisted_guard(tmp_path):
    from core.tasks.agents import FALLBACK
    from core.tasks.research import ResearchRunner

    class OfflineTools:
        names = []
        def declarations(self):
            return []

    finding = {"claim":"Fixture claim", "source_url":"https://fixture.invalid/", "quote":"fixture"}
    ask = Mock(side_effect=[
        reply(call("f1", "record_finding", finding), call("f2", "record_finding", finding)),
        {"text":"completed question", "calls":[]},
    ])
    engine = engine_at(tmp_path, ask, FixtureTools(tmp_path / "unused.txt"), [1000.])
    tid = engine.start("fixture")["id"]
    runner = ResearchRunner(engine, tid, {"halt":False, "cancel":False, "finish":False},
                            ask, OfflineTools(), FALLBACK)
    runner._set_state(phase="investigate", plan={"goal":"Fixture", "language":"English",
                      "complete":"", "subqs":[{"id":1,"q":"Fixture?", "queries":[],
                      "status":"pending", "rounds":0, "summary":"", "confidence":"",
                      "nudged":False, "gap":False}]})
    runner._subquestion(1)
    assert len(runner._findings()) == 1
    engine.store.effect_ledger(tid).assert_clean()
    assert runner._subq(1)["status"] == "done"
    engine.shutdown()


def test_atomic_checkpoint_failure_keeps_previous_and_cleans_temporary(tmp_path):
    from unittest.mock import patch
    from core.tasks.store import write_json
    target = tmp_path / "task.json"
    write_json(target, {"old": True})
    original = target.read_bytes()
    with patch("core.tasks.store.os.replace", side_effect=OSError("fixture")):
        try:
            write_json(target, {"new": True})
        except OSError:
            pass
        else:
            raise AssertionError("injected replace failure did not propagate")
    assert target.read_bytes() == original
    assert list(tmp_path.iterdir()) == [target]


def test_simultaneous_claims_allow_only_one(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from core.tasks.effects import EffectLedger, EffectReplayBlocked
    path = tmp_path / "ledger.sqlite3"
    gate = Barrier(2)

    def claim():
        gate.wait(timeout=5)
        try:
            return EffectLedger(path).claim("main", "notes", {"action":"add", "text":"same"})
        except EffectReplayBlocked:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = list(pool.map(lambda _: claim(), range(2)))
    assert bool(a) != bool(b)


def test_real_task_file_write_failure_preserves_existing_output(tmp_path):
    from unittest.mock import patch
    from core.tasks.tools import TaskTools
    tools = TaskTools(tmp_path, ["write_file"])
    args = {"path":"output.txt", "content":"previous"}
    with patch("core.security_hub.tool_execution_blocked", return_value=False):
        assert "saved" in tools.execute("write_file", args)
        output = tmp_path / "files" / "output.txt"
        with patch("core.tasks.store.os.replace", side_effect=OSError("fixture")):
            result = tools.execute("write_file", {**args, "content":"replacement"})
        assert "fixture" in result
        assert output.read_text() == "previous"
        assert list(output.parent.iterdir()) == [output]


def test_ambiguous_checkpoint_ids_are_not_reused():
    from core.tasks.effects import checkpoint_cache, signature
    first, second = call(), call("one", args={"action":"add", "text":"different"})
    result = {"id":"one", "name":"notes", "result":"prior"}
    model = {"role":"model", "calls":[first, second]}
    tools = {"role":"tool", "results":[result]}
    assert checkpoint_cache([model, tools]) == {}
    assert checkpoint_cache([{"role":"model", "calls":[first]},
                             {"role":"tool", "results":[result, result]}]) == {}
    assert checkpoint_cache([{"role":"model", "calls":[first]}, tools]) == {
        signature(first["name"], first["args"]): "prior"}


def test_finished_task_pruning_removes_ledger(tmp_path):
    from unittest.mock import patch
    from core.tasks import store
    db = store.TaskStore(tmp_path)
    with patch.object(store, "_KEEP_FINISHED", 1):
        db.create({"id":"old", "status":"done", "created":1})
        ledger = db.effect_ledger("old")
        ledger.checkpoint([ledger.claim("main", "notes", {"action":"add"})])
        assert ledger.path.is_file()
        db.create({"id":"new", "status":"done", "created":2})
        assert not ledger.path.exists()
