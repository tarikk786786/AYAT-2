"""In-process HTTP security and file-sharing tests (no real network or phone)."""
import time
from unittest.mock import Mock

import pytest

from fastapi.testclient import TestClient
from dashboard import server


@pytest.fixture
def dash(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "_local_ip", lambda: "127.0.0.1")
    srv = server.DashboardServer()
    srv._uploads_dir = tmp_path / "uploads"
    srv._uploads_dir.mkdir()
    with TestClient(srv.app) as client:
        yield srv, client


def login(srv, client):
    key = srv.new_key()
    response = client.post("/login", json={"pin":key})
    assert response.status_code == 200
    return response.json()["token"], key


def headers(token):
    return {"Authorization":f"Bearer {token}"}


@pytest.mark.parametrize("method,path", [
    ("GET","/api/call/state"), ("GET","/api/call/history"), ("GET","/api/call/policy"),
    ("GET","/api/call/adapters"), ("GET","/api/files"), ("GET","/api/device/sessions"),
    ("POST","/api/command"), ("POST","/api/wake"), ("POST","/api/controller/stop"),
    ("POST","/api/revoke-devices"), ("POST","/api/device/pair"), ("POST","/api/call/start"),
    ("POST","/api/call/policy"), ("POST","/api/call/livekit/pair"), ("POST","/api/call/livekit/token"),
])
def test_dashboard_rejects_unauthenticated_endpoints(dash, method, path):
    _, client = dash
    assert client.request(method, path).status_code == 401


def test_login_replay_expiry_throttle_and_device_revocation(dash):
    srv, client = dash
    token, key = login(srv, client)
    assert client.post("/login", json={"pin":key}).status_code == 401
    second, _ = login(srv, client)
    qr = srv.new_key()
    assert client.get("/auto-login", params={"key":qr}).status_code == 200
    dev = next(iter(srv._device_sessions))
    res = client.post("/api/device-login", json={"device_token":dev})
    assert res.status_code == 200
    other = res.json()["token"]
    assert client.get("/api/files", headers=headers(other)).status_code == 200
    assert client.post("/api/revoke-devices", headers=headers(token)).json()["revoked"] == 1
    for invalidated in (second, other):
        assert client.get("/api/files", headers=headers(invalidated)).status_code == 401
    assert client.post("/api/device-login", json={"device_token":dev}).status_code == 401
    assert client.get("/api/files", headers=headers(token)).status_code == 200
    srv._tokens[token] = time.time() - server._TOKEN_TTL_SECONDS - 1
    assert client.get("/api/files", headers=headers(token)).status_code == 401
    for _ in range(server._LOGIN_MAX_TRIES):
        assert client.post("/login", json={"pin":"bad"}).status_code == 401
    assert client.post("/login", json={"pin":srv.new_key()}).status_code == 429


@pytest.mark.parametrize("path", ["/login","/api/device-login","/api/command","/api/call/start",
                                  "/api/call/policy","/api/call/livekit/pair","/api/call/livekit/token",
                                  "/api/call/livekit/command"])
def test_json_routes_validate_shape_and_size(dash, path):
    srv, client = dash
    token, _ = login(srv, client)
    auth = {**headers(token), "content-type":"application/json"}
    for invalid in (b"not json", b"[]", b"null"):
        assert client.post(path, headers=auth, content=invalid).status_code == 400
    assert client.post(path, headers=auth, content=b"x"*70_000).status_code == 413


def test_chunked_ingress_and_command_types(dash):
    srv, client = dash
    token, _ = login(srv, client)
    auth = {**headers(token), "content-type":"application/json"}
    def chunks():
        for _ in range(20):
            yield b"x"*4096
    assert client.post("/api/command", headers=auth, content=chunks()).status_code == 413
    assert client.post("/api/command", headers=auth, json={"text":["bad"]}).status_code == 400
    assert client.post("/api/command", headers=auth, json={"enc":"wrong"}).status_code == 400
    wake = Mock()
    srv.set_wake_callback(wake)
    assert client.post("/api/command", headers=auth, json={"text":" test command "}).json()["ok"]
    assert srv._command_queue.get_nowait() == "test command"
    wake.assert_called_once()


def test_upload_reference_download_and_no_overwrite(dash, monkeypatch):
    srv, client = dash
    assert server._UPLOAD_OK, "install python-multipart in test environment"
    token, _ = login(srv, client)
    auth = headers(token)
    upload = {"file":("example.txt", b"first", "text/plain")}
    assert client.post("/api/upload", files=upload).status_code == 401
    first = client.post("/api/upload", files=upload, headers=auth).json()
    second = client.post("/api/upload", files={"file":("example.txt", b"second")}, headers=auth).json()
    assert first["name"] == "example.txt" and second["name"] != first["name"]
    assert client.get("/uploads/example.txt").status_code == 401
    assert client.get("/uploads/example.txt", params={"token":token}).content == b"first"
    assert len(client.get("/api/files", headers=auth).json()["files"]) == 2
    monkeypatch.setattr(server, "MAX_UPLOAD_MB", 0)
    assert client.post("/api/upload", files={"file":("too-big.txt", b"x")}, headers=auth).status_code == 413
    assert not (srv._uploads_dir / "too-big.txt").exists()


def test_upload_and_download_do_not_follow_symlinks(dash):
    srv, client = dash
    token, _ = login(srv, client)
    outside = srv._uploads_dir.parent / "private.txt"
    outside.write_text("private")
    link = srv._uploads_dir / "link.txt"
    try:
        link.symlink_to(outside)
    except OSError:
        pytest.skip("OS account cannot create symbolic links")
    assert client.get("/uploads/link.txt", params={"token":token}).status_code == 404
    assert client.get("/api/files", headers=headers(token)).json()["files"] == []
    response = client.post("/api/upload", headers=headers(token), files={"file":("link.txt", b"new")})
    assert response.status_code == 200 and response.json()["name"] != "link.txt"
    assert outside.read_text() == "private"
