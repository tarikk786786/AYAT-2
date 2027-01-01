"""Transport-policy, certificate and QR hygiene regressions; no real LAN or provider."""
import asyncio
import json
import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from dashboard import server


class TransportSecurity(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.cert_paths = (self.root / "certs" / "key.pem", self.root / "certs" / "cert.pem")
        self.settings = self.root / "settings.json"
        for p in (
            patch.object(server, "_local_ip", return_value="192.168.77.5"),
            patch.object(server, "_cert_paths", return_value=self.cert_paths),
            patch("core.paths.api_keys_file", return_value=self.settings),
        ):
            p.start()
            self.addCleanup(p.stop)
        self.srv = server.DashboardServer()

    def test_defaults_tls_and_invalid_settings_do_not_downgrade(self):
        for value in (None, "{invalid", "[]", "{}", '{"dashboard_https": "false"}'):
            with self.subTest(value=value):
                if value is None:
                    self.settings.unlink(missing_ok=True)
                else:
                    self.settings.write_text(value)
                self.assertTrue(self.srv._ssl_requested())
        self.settings.write_text(json.dumps({"dashboard_https": False}))
        self.assertFalse(self.srv._ssl_requested())

    def test_disabled_or_failed_tls_only_advertises_loopback(self):
        for disabled in (False, True):
            self.settings.write_text(json.dumps({"dashboard_https": not disabled}))
            with patch.object(server, "_ensure_certs", return_value=False) as make:
                self.assertFalse(self.srv._configure_transport())
                if disabled:
                    make.assert_not_called()
                self.assertEqual(self.srv.get_url(), f"http://127.0.0.1:{server.PORT}")
                self.assertIn("Local PC access only", self.srv._bind_error)
                self.assertEqual(self.srv.get_manual_url(), self.srv.get_url())

    def test_certificate_created_reused_and_rotated_when_ip_changes(self):
        self.assertTrue(self.srv._configure_transport())
        self.assertEqual(self.srv.get_url(), f"https://192.168.77.5:{server.SECURE_PORT}")
        key, cert = self.cert_paths
        original = cert.read_bytes()
        self.assertTrue(server._usable_certs(key, cert, "192.168.77.5"))
        self.assertTrue(server._ensure_certs("192.168.77.5"))
        self.assertEqual(cert.read_bytes(), original)
        self.assertFalse(server._usable_certs(key, cert, "192.168.77.6"))
        self.assertTrue(server._ensure_certs("192.168.77.6"))
        self.assertNotEqual(cert.read_bytes(), original)
        self.assertTrue(server._usable_certs(key, cert, "192.168.77.6"))
        key.write_bytes(b"invalid")
        self.assertFalse(server._usable_certs(key, cert, "192.168.77.6"))
        self.assertTrue(server._ensure_certs("192.168.77.6"))
        self.assertEqual(list(key.parent.glob(".ayat-tls-*")), [])

    def test_redirect_only_safe_navigation_no_query_or_auth_forwarding(self):
        with TestClient(self.srv._redirect_app()) as client:
            for path in ("/", "/login"):
                r = client.get(path, follow_redirects=False)
                self.assertEqual(r.status_code, 307)
                self.assertEqual(r.headers["location"], f"https://192.168.77.5:{server.SECURE_PORT}{path}")
            self.assertEqual(client.get("/?key=fixture", follow_redirects=False).status_code, 400)
            self.assertEqual(client.get("/auto-login?key=fixture", follow_redirects=False).status_code, 404)
            self.assertEqual(client.post("/login", json={"pin": "fixture"}).status_code, 405)

    def test_qr_privacy_throttle_and_revocation(self):
        with TestClient(self.srv.app) as client:
            key = self.srv.new_key()
            r = client.get("/auto-login", params={"key": key})
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.headers["cache-control"], "no-store")
            self.assertEqual(r.headers["referrer-policy"], "no-referrer")
            self.assertNotIn(key, self.srv._pending_keys)
            token = next(iter(self.srv._tokens))
            self.srv.new_key()
            self.srv._aes_cache["unrelated"] = b"fixture"
            r = client.post("/api/revoke-devices", headers={"Authorization": f"Bearer {token}"})
            self.assertEqual(r.status_code, 200)
            self.assertFalse(self.srv._pending_keys)
            self.assertNotIn("unrelated", self.srv._aes_cache)
            for _ in range(server._LOGIN_MAX_TRIES):
                client.get("/auto-login", params={"key": "bad"})
            self.assertEqual(client.get("/auto-login", params={"key": self.srv.new_key()}).status_code, 429)

    def test_tls_listener_and_redirect_have_separate_security_configs(self):
        async def scenario():
            configs = []
            socket_type = socket.socket
            class FakeServer:
                def __init__(self, cfg):
                    configs.append(cfg)
                async def serve(self):
                    await asyncio.sleep(0.01)
            with patch.object(server.uvicorn, "Server", FakeServer), \
                 patch.object(server, "report_network_access"), \
                 patch("core.call_manager.CALL_MANAGER.on_state_change"), \
                 patch("memory.config_manager.load_api_keys", return_value={}), \
                 patch.object(server, "_port_probe_socket") as sock:
                # The probe fixture must never replace the standard socket class:
                # Windows Proactor checks it with isinstance() when waking from
                # worker threads. Exercise a real executor wakeup as well.
                self.assertIs(socket.socket, socket_type)
                await self.srv.serve()
                self.assertEqual(await asyncio.to_thread(lambda: "awake"), "awake")
                sock.return_value.bind.assert_called_once_with(("0.0.0.0", server.SECURE_PORT))
                sock.return_value.close.assert_called_once()
            tls = next(c for c in configs if c.port == server.SECURE_PORT)
            redirect = next(c for c in configs if c.port == server.PORT)
            self.assertEqual(tls.ssl_keyfile, str(self.cert_paths[0]))
            self.assertEqual(tls.ssl_certfile, str(self.cert_paths[1]))
            self.assertFalse(redirect.is_ssl)
            self.assertTrue(tls.is_ssl)
            for cfg in configs:
                self.assertFalse(cfg.access_log)
                self.assertFalse(cfg.proxy_headers)
        asyncio.run(asyncio.wait_for(scenario(), timeout=10))

    def test_actual_serve_config_never_binds_plain_http_to_lan(self):
        async def scenario():
            configs = []
            socket_type = socket.socket
            class FakeServer:
                def __init__(self, cfg):
                    configs.append(cfg)
                async def serve(self):
                    await asyncio.sleep(0)
            self.settings.write_text('{"dashboard_https": false}')
            with patch.object(server.uvicorn, "Server", FakeServer), \
                 patch.object(server, "report_network_access"), \
                 patch("core.call_manager.CALL_MANAGER.on_state_change"), \
                 patch("memory.config_manager.load_api_keys", return_value={}), \
                 patch.object(server, "_port_probe_socket") as sock:
                # The probe fixture must never replace the standard socket class:
                # Windows Proactor checks it with isinstance() when waking from
                # worker threads. Exercise a real executor wakeup as well.
                self.assertIs(socket.socket, socket_type)
                await self.srv.serve()
                self.assertEqual(await asyncio.to_thread(lambda: "awake"), "awake")
                sock.return_value.bind.assert_called_once_with(("127.0.0.1", server.PORT))
                sock.return_value.close.assert_called_once()
            self.assertEqual(len(configs), 1)
            self.assertEqual(configs[0].host, "127.0.0.1")
            self.assertFalse(configs[0].access_log)
            self.assertFalse(configs[0].proxy_headers)
        asyncio.run(asyncio.wait_for(scenario(), timeout=10))

    def test_port_busy_stops_before_starting_any_listener(self):
        async def scenario():
            self.settings.write_text('{"dashboard_https": false}')
            with patch.object(server.uvicorn, "Server") as launch, \
                 patch.object(server, "report_network_access"), \
                 patch("core.call_manager.CALL_MANAGER.on_state_change"), \
                 patch("memory.config_manager.load_api_keys", return_value={}), \
                 patch.object(server, "_port_probe_socket") as probe:
                probe.return_value.bind.side_effect = OSError("occupied")
                await self.srv.serve()
                probe.return_value.bind.assert_called_once_with(("127.0.0.1", server.PORT))
                probe.return_value.close.assert_called_once()
                launch.assert_not_called()
            self.assertIn("already in use", self.srv._bind_error)
        asyncio.run(asyncio.wait_for(scenario(), timeout=10))

    def test_tls_redirect_is_cancelled_when_main_listener_exits(self):
        async def scenario():
            started = asyncio.Event()
            stopped = asyncio.Event()

            class FakeServer:
                def __init__(self, cfg):
                    self.port = cfg.port

                async def serve(self):
                    if self.port == server.PORT:
                        started.set()
                        try:
                            await asyncio.Future()
                        finally:
                            stopped.set()
                    else:
                        await started.wait()

            with patch.object(server.uvicorn, "Server", FakeServer), \
                 patch.object(server, "report_network_access"), \
                 patch("core.call_manager.CALL_MANAGER.on_state_change"), \
                 patch("memory.config_manager.load_api_keys", return_value={}), \
                 patch.object(server, "_port_probe_socket"):
                await self.srv.serve()
                self.assertTrue(stopped.is_set())
                self.assertFalse([task for task in asyncio.all_tasks()
                                  if task is not asyncio.current_task()
                                  and "_serve_redirector" in task.get_coro().__qualname__])
        asyncio.run(asyncio.wait_for(scenario(), timeout=10))


if __name__ == "__main__":
    unittest.main()
