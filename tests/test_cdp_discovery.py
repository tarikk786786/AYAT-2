"""Explicit bounded local DevTools discovery and response event limits."""
import json
import unittest
from unittest.mock import patch

import httpx

from core.cdp_preview import browser_config, browser_tabs, list_browser_tabs_sync, capture_browser_sync


class LocalBrowserDiscoveryTests(unittest.TestCase):
    def test_only_page_ids_and_plain_titles(self):
        payload = [
            {"type": "page", "id": "tab-1", "title": "Research\u202e \nPage", "url": "https://secret.test",
             "webSocketDebuggerUrl": "ws://evil.test/"},
            {"type": "worker", "id": "worker"},
            {"type": "page", "id": "tab-1", "title": "duplicate"},
            {"type": "page", "id": "bad\n", "title": "invalid"},
            {"type": "page", "id": "tab-2"},
        ]
        self.assertEqual(browser_tabs(payload), (("tab-1", "Research Page"), ("tab-2", "Untitled tab")))
        self.assertEqual(len(browser_tabs([{"type": "page", "id": f"tab{i}"} for i in range(90)])), 32)
        with self.assertRaises(ValueError):
            browser_tabs({})
        with self.assertRaises(ValueError):
            browser_config(9222, "tab\n")

    def test_loopback_only_no_redirect_or_proxy(self):
        seen = []
        def handler(request):
            seen.append(str(request.url))
            self.assertEqual(request.method, "GET")
            self.assertNotIn("cookie", request.headers)
            return httpx.Response(200, stream=httpx.ByteStream(json.dumps([
                {"type": "page", "id": "a", "title": "Local tab"}
            ]).encode()))
        def factory(**kwargs):
            self.assertFalse(kwargs["trust_env"])
            self.assertFalse(kwargs["follow_redirects"])
            return httpx.Client(transport=httpx.MockTransport(handler), **kwargs)
        self.assertEqual(list_browser_tabs_sync(9222, client_factory=factory), (("a", "Local tab"),))
        self.assertEqual(seen, ["http://127.0.0.1:9222/json/list"])
        with self.assertRaises(ValueError):
            list_browser_tabs_sync(80, client_factory=factory)

    def test_reject_redirect_compression_oversize_and_event_flood(self):
        for response in [
            httpx.Response(302, headers={"location": "https://example.com"}),
            httpx.Response(200, headers={"content-encoding": "gzip"}, stream=httpx.ByteStream(b"z")),
            httpx.Response(200, stream=httpx.ByteStream(b"x" * (128 * 1024 + 1))),
        ]:
            factory = lambda **kw: httpx.Client(transport=httpx.MockTransport(lambda _: response), **kw)
            with self.assertRaises(ValueError):
                list_browser_tabs_sync(9222, client_factory=factory)

        class Flood:
            receives = 0
            def __enter__(self): return self
            def __exit__(self, *_): pass
            def send(self, _): pass
            def recv(self, timeout):
                self.receives += 1
                return '{"method":"Page.frameStartedLoading"}'
        ws = Flood()
        with patch("websockets.sync.client.connect", return_value=ws):
            with self.assertRaisesRegex(ValueError, "event limit"):
                capture_browser_sync(browser_config(9222, "fixture"))
        self.assertEqual(ws.receives, 64)
