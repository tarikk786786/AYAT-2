"""Real browser + loopback ASGI pairing QA; use a disposable, credential-free source snapshot.

Requires installed Playwright and Chromium. No provider, account, mic or real user data.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import socket
import sys
import threading
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def run(browser_executable: str | None) -> dict:
    from playwright.sync_api import sync_playwright
    import uvicorn
    from dashboard import server
    from core.cdp_preview import browser_config, capture_browser_sync, list_browser_tabs_sync

    result = {"scope": "local real Chromium UI/JS and loopback HTTP; no LAN TLS or live accounts",
              "checks": []}
    with patch.object(server, "_local_ip", return_value="127.0.0.1"):
        srv = server.DashboardServer()
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    port = listener.getsockname()[1]
    origin = f"http://127.0.0.1:{port}"
    uv = uvicorn.Server(uvicorn.Config(srv.app, log_level="error", access_log=False))
    worker = threading.Thread(target=uv.run, kwargs={"sockets": [listener]}, daemon=True)
    worker.start()
    try:
        deadline = time.monotonic() + 10
        while not uv.started and worker.is_alive() and time.monotonic() < deadline:
            time.sleep(0.02)
        if not uv.started:
            raise RuntimeError("Loopback test server did not start")
        # Playwright supplies a disposable data directory. Bind DevTools only
        # to the local test host, never the owner's browser profile.
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1", 0))
            cdp_port = reservation.getsockname()[1]
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True, executable_path=browser_executable,
                                                 args=["--disable-background-networking",
                                                       "--remote-debugging-address=127.0.0.1",
                                                       f"--remote-debugging-port={cdp_port}"])
            try:
                ctx = browser.new_context(viewport={"width": 390, "height": 844}, service_workers="block")
                ctx.route("**/*", lambda route: route.continue_() if route.request.url.startswith(origin + "/")
                          else route.abort())
                page = ctx.new_page()
                page.goto(origin + "/login")
                key = srv.new_key()
                # Actual keyboard entry, not a direct API submission: catches maxlength and
                # auto-submit drift. Neither key nor bearer is included in evidence.
                page.locator("#key").press_sequentially(key[:-1], delay=25)
                assert page.locator("#key").input_value() == key[:-1]
                assert page.url.endswith("/login")
                with page.expect_response(lambda r: r.url.endswith("/login") and r.request.method == "POST") as res:
                    page.locator("#key").press_sequentially(key[-1])
                assert res.value.status == 200
                page.wait_for_url(origin + "/")
                assert page.evaluate("Boolean(sessionStorage.getItem('jarvis_token'))")
                result["checks"].append("manual eight-character pairing")
                assert ctx.request.post(origin + "/login", data={"pin": key}).status == 401
                result["checks"].append("one-time key replay rejected")
                # QR login then clear only the session bearer, retaining the paired device.
                qr_key = srv.new_key()
                page.goto(origin + "/auto-login?key=" + qr_key)
                page.wait_for_url(origin + "/")
                assert page.evaluate("Boolean(localStorage.getItem('jarvis_device_token'))")
                page.evaluate("sessionStorage.clear()")
                with page.expect_response(lambda r: r.url.endswith("/api/device-login")) as res:
                    page.goto(origin + "/login")
                assert res.value.status == 200
                page.wait_for_url(origin + "/")
                assert page.evaluate("Boolean(sessionStorage.getItem('jarvis_token'))")
                result["checks"].append("paired device reconnect")
                # Navigate away from pairing before testing the exact native
                # preview transport on the synthetic, public fixture page.
                page.goto("about:blank")
                page.set_content("<title>AYAT CDP fixture</title><h1>Public local preview test</h1>")
                tabs = list_browser_tabs_sync(cdp_port)
                target = next(tid for tid, title in tabs if title == "AYAT CDP fixture")
                frame = capture_browser_sync(browser_config(cdp_port, target))
                assert frame["bytes"] and frame["width"] > 0 and frame["height"] > 0
                result["checks"].append("explicit loopback tab discovery and actual JPEG viewport")
                ctx.close()
            finally:
                browser.close()
        result["ok"] = True
        return result
    finally:
        uv.should_exit = True
        worker.join(timeout=8)
        listener.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--browser-executable")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    try:
        result = run(args.browser_executable)
    except Exception as exc:
        # No test credentials or full browser exception payload in evidence.
        result = {"ok": False, "status": "FAILED_OR_BLOCKED", "error_type": type(exc).__name__,
                  "scope": "real Chromium loopback browser acceptance"}
        args.out.write_text(json.dumps(result, indent=2), encoding="utf-8")
        raise
    args.out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
