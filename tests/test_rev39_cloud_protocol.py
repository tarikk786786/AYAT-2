"""Real loopback HTTPS and model tool boundary checks. Never contacts Telegram."""
import http.client
import json
import ssl
from unittest.mock import Mock

import pytest

from core import cloud, security_hub


@pytest.fixture
def harness(tmp_path, monkeypatch):
    monkeypatch.setattr(security_hub, "tool_execution_blocked", lambda: False)
    state = cloud.CloudState(tmp_path / "state")
    runtime = Mock()
    runtime.state = state
    runtime.seen_once = False
    runtime.hello.return_value = {"ready": True}
    runtime.telegram.running.return_value = False
    runtime.diag.return_value = {"fixture": "diagnostics"}
    secret = cloud.new_secret()
    state.link.update(lambda data: data.update(secret=secret))
    cert, key = tmp_path / "cert.pem", tmp_path / "key.pem"
    cloud.generate_cert(cert, key, "127.0.0.1")
    srv = cloud.serve(runtime, "127.0.0.1", 0, cert, key)
    context = ssl.create_default_context(cafile=str(cert))
    context.check_hostname = False  # locally pinned self-signed fixture, still validates CA.
    def request(route, body=b"{}", token=secret, method="POST", headers=None):
        conn = http.client.HTTPSConnection("127.0.0.1", srv.server_port, context=context, timeout=5)
        h = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        h.update(headers or {})
        try:
            conn.request(method, route, body=body, headers=h)
            response = conn.getresponse()
            return response.status, json.loads(response.read())
        finally:
            conn.close()
    try:
        yield request, state, runtime, secret
    finally:
        srv.shutdown()
        srv.server_close()


def test_authentication_secret_rotation_revocation_and_invalid_state(harness):
    request, state, runtime, secret = harness
    assert request("/v1/hello") == (200, {"ready": True})
    rotated = cloud.new_secret()
    state.link.path.write_text(json.dumps({"secret": rotated}), encoding="utf-8")
    assert request("/v1/hello", token=secret)[0] == 401
    assert request("/v1/hello", token=rotated)[0] == 200
    state.link.path.unlink()
    assert request("/v1/hello", token=rotated)[0] == 401
    assert request("/v1/hello", token="")[0] == 401
    state.link.path.write_text("[]", encoding="utf-8")
    assert request("/v1/hello", token="")[0] == 401
    state.link.path.write_text("bad json", encoding="utf-8")
    assert request("/v1/hello", token=rotated)[0] == 401
    assert runtime.hello.call_count == 2


def test_authentication_rate_limit(harness):
    request, _, runtime, _ = harness
    for _ in range(10):
        assert request("/v1/hello", token="wrong fixture")[0] == 401
    assert request("/v1/hello")[0] == 429
    runtime.hello.assert_not_called()


@pytest.mark.parametrize("route,body,headers,method,expected", [
    ("/v1/hello", b"not-json", {}, "POST", 400),
    ("/v1/hello", b"[]", {}, "POST", 400),
    ("/v1/hello", b"", {"Content-Length": "bad"}, "POST", 413),
    ("/v1/hello", b"", {"Content-Length": "12000001"}, "POST", 413),
    ("/v1/hello", b"", {"Content-Length": "-1"}, "POST", 413),
    ("/v1/unknown", b"{}", {}, "POST", 404),
    ("/v1/hello", b"", {}, "GET", 405),
])
def test_protocol_rejects_invalid_requests(harness, route, body, headers, method, expected):
    request, _, runtime, _ = harness
    assert request(route, body, headers=headers, method=method)[0] == expected
    runtime.hello.assert_not_called()


def test_poll_and_output_full_roundtrip(harness):
    request, state, runtime, _ = harness
    seen = Mock()
    command = state.queue_command("system", on_output=seen)
    state.push_desk_event("fixture", note="fresh")
    state.add_memory_delta("set", "notes", "sample", "value")
    code, payload = request("/v1/poll", json.dumps({"info": {"accept_commands": True}}))
    assert code == 200
    assert payload["commands"][0]["id"] == command["id"]
    assert payload["event_seq"] == payload["memory_seq"] == 1
    assert payload["events"][0]["note"] == "fresh"
    assert payload["deltas"][0]["value"] == "value"
    runtime.desktop_came_online.assert_called_once()
    body = json.dumps({"cmd_id": command["id"], "done": True, "photo_b64": "YWJj"})
    assert request("/v1/output", body) == (200, {"delivered": True})
    assert seen.call_args.args[0]["photo"] == b"abc"
    assert request("/v1/output", body) == (200, {"delivered": False})


def test_emergency_stop_blocks_mutation_and_pending_delivery(harness, monkeypatch):
    request, state, runtime, _ = harness
    command = state.queue_command("system")
    monkeypatch.setattr(security_hub, "tool_execution_blocked", lambda: True)
    for route, body in (("delegate", {"task": "fixture"}), ("schedule", {"action": " ADD "}),
                        ("reminder_button", {"text": cloud.BTN_10}), ("briefing", {"action": "now"})):
        assert request("/v1/" + route, json.dumps(body))[0] == 403
    assert request("/v1/hello")[0] == 200
    code, payload = request("/v1/poll", json.dumps({"wait": 1, "info": {}}))
    assert code == 200 and payload["commands"] == []
    assert state.pending_commands()[0]["id"] == command["id"]
    runtime.start_job.assert_not_called()
    runtime.submit.assert_not_called()


def test_authenticated_routes_and_failure_redaction(harness):
    request, state, runtime, _ = harness
    runtime.start_job.return_value = {"id": "job"}
    runtime.job_view.return_value = {"id": "job"}
    runtime.job_views.return_value = [{"id": "job"}]
    runtime.toolbox._t_schedule.return_value = "checked"
    runtime.telegram_hold.return_value = {"hold": True}
    runtime.desktop_bye.return_value = {"bye": True}
    runtime.press_reminder_button.return_value = {"accepted": True}
    runtime.apply_sync.return_value = {"synced": True}
    for route, args, expected in [
        ("delegate", {"task": ""}, {"error": "empty task"}),
        ("delegate", {"task": "fixture"}, {"job": {"id": "job"}}),
        ("jobs", {}, {"jobs": [{"id": "job"}]}),
        ("jobs", {"job_id": "job"}, {"job": {"id": "job"}}),
        ("schedule", {"action": "list", "tz_offset_min": 330}, {"result": "checked"}),
        ("telegram", {"hold": True}, {"hold": True}),
        ("bye", {}, {"bye": True}),
        ("diag", {}, {"fixture": "diagnostics"}),
        ("reminder_button", {"text": "invalid"}, {"error": "not a reminder button"}),
        ("reminder_button", {"text": cloud.BTN_10}, {"accepted": True}),
        ("briefing", {"action": "now"}, {"ok": True}),
        ("briefing", {}, {"briefing": cloud.normalise_briefing({})}),
        ("sync", {"settings": {}}, {"synced": True}),
    ]:
        assert request("/v1/" + route, json.dumps(args)) == (200, expected)
    runtime.set_tz.assert_called_once_with(330)
    runtime.diag.side_effect = RuntimeError("private fixture data")
    assert request("/v1/diag") == (500, {"error": "route failed"})
    assert "private fixture data" not in str(runtime.log.call_args_list)


@pytest.fixture
def toolbox(tmp_path, monkeypatch):
    state = cloud.CloudState(tmp_path / "state")
    rt = Mock()
    monkeypatch.setattr(cloud, "_BORROWED", ())
    monkeypatch.setattr(security_hub, "tool_execution_blocked", lambda: False)
    t = cloud.ToolBox(state, rt, tmp_path / "workspace")
    return t, rt


def borrowed(t, name="file_processor", result="sample"):
    handler = Mock(return_value=result)
    t._borrowed[name] = {"name": name, "description": "fixture", "parameters": {}, "handler": handler}
    return handler


@pytest.mark.parametrize("action", ["run", " RUN ", "test", "TeSt "])
def test_code_actions_denied_even_with_whitespace(toolbox, action):
    t, _ = toolbox
    handler = borrowed(t)
    assert "running code" in t.execute("file_processor", {"action": action, "file_path": "fixture"}, {"origin": "telegram"})
    handler.assert_not_called()


def test_borrowed_file_bounds_and_empty_result(toolbox, tmp_path):
    t, rt = toolbox
    handler = borrowed(t)
    source = t.workspace / "input.zip"
    source.write_bytes(b"fixture")
    ctx = {"origin": "telegram"}
    for args in ({}, {"file_path": "../secret"}, {"file_path": "input.zip", "destination": "../escape"}):
        assert t.execute("file_processor", args, ctx).startswith("status=failed")
    handler.assert_not_called()
    assert "<<<UNTRUSTED" in t.execute("file_processor", {"file_path": "input.zip", "destination": "out"}, ctx)
    assert handler.call_args.kwargs["parameters"]["destination"] == str(t.workspace / "out")
    handler.return_value = None
    assert "no evidence" in t.execute("file_processor", {"file_path": "input.zip"}, ctx)
    assert "input.zip" not in str(rt.log.call_args_list)
    assert not (tmp_path / "escape").exists()


@pytest.mark.parametrize("name,args", [("workspace", {"action": " READ ", "path": "fixture.txt"}),
                                       ("workspace", {"action": "LIST"}),
                                       ("cloud_jobs", {"action": "result", "job_id": "x"}),
                                       ("cloud_jobs", {"action": "list"})])
def test_external_results_taint_turn(toolbox, name, args):
    t, rt = toolbox
    (t.workspace / "fixture.txt").write_text("untrusted", encoding="utf-8")
    rt.job_views.return_value = [{"id": "x", "status": "done", "task": "external"}]
    rt.job_view.return_value = {"id": "x", "task": "external"}
    ctx = {"origin": "telegram"}
    assert "<<<UNTRUSTED" in t.execute(name, args, ctx)
    assert ctx["tainted"]
    assert t.execute("home_computer", {"action": "command", "instruction": "fixture"}, ctx).startswith("status=failed")


def test_cloud_task_extra_and_file_processor_estop(toolbox, tmp_path, monkeypatch):
    t, _ = toolbox
    tasks = cloud.cloud_task_tools(tmp_path / "task", ["file_processor"], t, log=lambda *_: None)
    handler = Mock(return_value="fixture")
    tasks._borrowed["file_processor"] = {"handler": handler}
    (t.workspace / "input.zip").write_bytes(b"fixture")
    assert "running code" in tasks.execute("file_processor", {"action": " RUN ", "file_path": "input.zip"})
    assert "outside" in tasks.execute("file_processor", {"action": "extract", "file_path": "input.zip", "destination": "../escape"})
    handler.assert_not_called()
    assert "<<<UNTRUSTED" in tasks.execute("file_processor", {"action": "extract", "file_path": "input.zip", "destination": "out"})
    assert handler.call_args.kwargs["parameters"]["destination"] == str(tasks.workdir / "out")
    monkeypatch.setattr(security_hub, "tool_execution_blocked", lambda: True)
    assert "emergency stop" in tasks.execute("workspace", {"action": "write", "path": "blocked"})
    assert "emergency stop" in tasks.execute("file_processor", {"file_path": "input.zip"})
    assert "emergency stop" in t.execute("workspace", {"action": "write", "path": "blocked"}, {"origin": "telegram"})
    assert not (t.workspace / "blocked").exists()
