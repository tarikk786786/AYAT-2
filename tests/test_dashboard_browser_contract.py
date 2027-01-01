"""Keep the real HTML pairing form consistent with the server contract."""
from html.parser import HTMLParser

from fastapi.testclient import TestClient

from dashboard import server


class LoginForm(HTMLParser):
    def __init__(self):
        super().__init__()
        self.key_attrs = {}

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        if tag == "input" and attr.get("id") == "key":
            self.key_attrs = attr


def test_pairing_input_accepts_the_actual_server_key(monkeypatch):
    monkeypatch.setattr(server, "_local_ip", lambda: "127.0.0.1")
    srv = server.DashboardServer()
    with TestClient(srv.app) as client:
        page = client.get("/login")
        form = LoginForm()
        form.feed(page.text)
        key = srv.new_key()
        assert len(key) == int(form.key_attrs["maxlength"])
        assert "inp.value.length === inp.maxLength" in page.text
        assert "key.length !== inp.maxLength" in page.text
        assert "storage" not in page.headers["Clear-Site-Data"]
        assert client.post("/login", json={"pin": key}).status_code == 200
        assert client.post("/login", json={"pin": key}).status_code == 401


def test_dashboard_never_advises_disabling_secure_origin_checks(monkeypatch):
    monkeypatch.setattr(server, "_local_ip", lambda: "127.0.0.1")
    srv = server.DashboardServer()
    with TestClient(srv.app) as client:
        for route in ("/login", "/"):
            body = client.get(route).text.lower()
            assert "chrome://flags" not in body
            assert "insecure origins treated as secure" not in body
            assert "https" in body


def test_actual_login_script_with_simulated_dom():
    from pathlib import Path
    import shutil
    import subprocess

    import pytest

    node = shutil.which("node")
    if not node:
        pytest.skip("Node not installed; standalone JS regression requires Node")
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run([node, str(root / "tests/dashboard_login_js.cjs"),
                             str(root / "dashboard/static/login.html"),
                             str(server.PAIRING_KEY_LENGTH)],
                            capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "PASS:" in result.stdout
