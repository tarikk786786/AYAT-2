"""
plugins/ayat_suite.py — Voice-accessible AYAT Suite tool bridging the existing
Mark-LVIII brain to AYAT's Knowledge Library, Discovery, Nearby Alerts, Media
Concierge, Security/Backup, Diagnostics, and OODA Self-Improvement modules.
"""
from __future__ import annotations

import json

from core.security_hub import tool_execution_blocked, wrap_untrusted
from core.hub_support import redact_diagnostics

PLUGIN = {
    "name": "ayat_suite",
    "description": (
        "Unified AYAT capability tool for: "
        "'search_library' (local imported docs/books), "
        "'discover_books' (OpenLibrary & Project Gutenberg), "
        "'import_doc' (import PDF/EPUB/DOCX/TXT/MD/CSV/JSON path), "
        "'weather_alerts' (selected-city weather & alerts), "
        "'nearby_news' (show nearby weather, local news RSS, YouTube & Instagram discovery in HUD News panel), "
        "'search_movies' (movie/streaming lookup), "
        "'github_discover' (GitHub repository discovery), "
        "'diagnostics' (RAM/CPU/disk/brain integrity), "
        "'backup_now' (create verified backup), "
        "'emergency_stop' (disable mic/camera immediately), "
        "'ooda_check' (run OODA self-improvement check), "
        "'start_call' / 'hangup_call' / 'call_history' / 'notify_by_call' (two-way calling & call notifications), "
        "'social_monitor' (public Mastodon hashtag trends), "
        "'list_mcp' (registered MCP servers), "
        "'analyze_data' (numeric stats/anomalies/forecast or CSV path), "
        "'forget_memory' (selective memory deletion by key), "
        "'record_feedback' (save user feedback for adaptive learning), "
        "'discover_apis' (discover public APIs on GitHub), "
        "'search_apis' (search local FTS5 API registry), "
        "'sync_apis' (24h API Hub sync), "
        "'brain_status' (multi-provider AI Brain availability & latency), "
        "'brain_discover' (discover models for provider id), "
        "'brain_chat' (task-routed multi-provider query with fallback), "
        "'discover_upgrades' (safe open-source & model discovery sweep), "
        "'activepieces_status' / 'activepieces_discover' / 'activepieces_run' (Activepieces CE gateway), "
        "'mcp_tools' / 'mcp_call' (execute approved MCP server tools), "
        "'github_tool' / 'vercel_tool' (authorized repo/project listing)."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": (
                    "One of: search_library, discover_books, import_doc, weather_alerts, "
                    "nearby_news, search_movies, github_discover, diagnostics, backup_now, "
                    "emergency_stop, ooda_check, start_call, hangup_call, call_history, notify_by_call, "
                    "social_monitor, list_mcp, analyze_data, forget_memory, record_feedback, "
                    "discover_apis, search_apis, sync_apis, brain_status, brain_discover, "
                    "brain_chat, discover_upgrades, activepieces_status, activepieces_discover, "
                    "activepieces_run, mcp_tools, mcp_call, github_tool, vercel_tool"
                ),
            },
            "query": {
                "type": "STRING",
                "description": "Search query, city name, movie title, or file path.",
            },
        },
        "required": ["action"],
    },
}


def _external_result(source: str, result, limit: int = 1800) -> str:
    """Keep status visible and bound the preview BEFORE adding untrusted markers."""
    if tool_execution_blocked():
        return "Emergency stop active. Result withheld."
    if isinstance(result, dict):
        # Upstream adapters may include duplicate pre-wrapped content. The single
        # outer boundary is authoritative; raw error bodies can contain credentials.
        status_keys = ("ok", "partial", "status", "configured", "count")
        result = {**{k: result[k] for k in status_keys if k in result},
                  **{k: v for k, v in result.items() if k not in (*status_keys, "wrapped", "untrusted_note")}}
        if result.get("ok") is False:
            result = {"ok": False, "error": "Source failed or was unavailable.",
                      **{k: result[k] for k in ("partial", "configured", "status", "count", "duplicate")
                         if k in result}}
    text = json.dumps(redact_diagnostics(result), ensure_ascii=False)
    if len(text) > limit:
        text = text[:limit] + "\n[Preview truncated]"
    return wrap_untrusted(source, text)


def _object_args(text: str) -> dict:
    if not text.strip():
        return {}
    value = json.loads(text)
    if not isinstance(value, dict):
        raise ValueError("Arguments must be a JSON object")
    return value


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        if not isinstance(parameters, dict):
            return "Invalid AYAT Suite parameters."
        raw_action, raw_query = parameters.get("action"), parameters.get("query", "")
        if not isinstance(raw_action, str) or not isinstance(raw_query, str):
            return "Action and query must be text."
        action, query = raw_action.strip().lower(), raw_query.strip()
        if len(action) > 64 or len(query) > 8192:
            return "AYAT Suite input is too long."
        if action != "emergency_stop" and tool_execution_blocked():
            return "Emergency stop active. Nothing was done."
        if action == "search_library":
            from core.knowledge_library import search_library
            hits = search_library(query)
            if not hits:
                return "No local library matches found."
            return _external_result("local_library", hits[:5])

        if action == "discover_books":
            from core.knowledge_library import discover_books
            res = discover_books(query)
            return _external_result("book_catalogue", {**res, "results": res.get("results", [])[:5]})

        if action == "import_doc":
            from core.knowledge_library import import_document
            res = import_document(query)
            return json.dumps(res, ensure_ascii=False)

        if action == "weather_alerts":
            from core.nearby_alerts import fetch_city_weather
            res = fetch_city_weather(query or None)
            return _external_result("weather", res)

        if action == "nearby_news":
            from core.nearby_alerts import fetch_nearby_news_and_alerts
            res = fetch_nearby_news_and_alerts(query or None)
            if tool_execution_blocked():
                return "Emergency stop active. Result withheld."
            if player is not None and res.get("ok") and res.get("digest"):
                player.show_content(f"NEWS — {res.get('city', 'Nearby')} Alerts", res["digest"])
                player.write_log(f"SYS: Nearby news & alerts loaded for {res.get('city')}.")
            return _external_result("nearby_news", {"ok": res.get("ok", False), "digest": res.get("digest", "")})

        if action == "search_movies":
            from core.media_concierge import search_movies
            res = search_movies(query)
            return _external_result("movie_catalogue", res)

        if action == "github_discover":
            from core.discovery_engine import search_github_repos
            res = search_github_repos(query)
            return _external_result("github_discovery", {**res, "repos": res.get("repos", [])[:5]})

        if action == "diagnostics":
            from core.system_diagnostics import full_diagnostics
            res = full_diagnostics()
            return json.dumps({
                "resources": res["resources"],
                "brain_intact": res["brain_integrity"].get("ok"),
            }, ensure_ascii=False)

        if action == "backup_now":
            from core.backup_manager import create_backup
            res = create_backup(label="voice")
            return json.dumps(res, ensure_ascii=False)

        if action == "emergency_stop":
            from core.security_hub import trigger_emergency_stop
            trigger_emergency_stop("Voice command emergency stop")
            if player is not None:
                player.write_log("SYS: Emergency stop activated — mic & camera disabled.")
            return "Emergency stop activated. Microphone and camera access is blocked until emergency stop is reset."

        if action == "ooda_check":
            from core.ooda_improver import run_ooda_cycle
            res = run_ooda_cycle(apply_model_upgrade=True)
            return json.dumps(res, ensure_ascii=False)

        if action == "start_call":
            from core.call_manager import CALL_MANAGER
            return json.dumps(CALL_MANAGER.start_call(direction="outgoing", reason=query or "AYAT calling"), ensure_ascii=False)

        if action == "notify_by_call":
            from core.call_manager import notify_by_call
            return json.dumps(notify_by_call("verified_alerts", query or "Important AYAT notification"), ensure_ascii=False)

        if action == "hangup_call":
            from core.call_manager import CALL_MANAGER
            return json.dumps(CALL_MANAGER.hang_up(), ensure_ascii=False)

        if action == "call_history":
            from core.call_manager import list_history
            return json.dumps(list_history()[:10], ensure_ascii=False)

        if action == "social_monitor":
            from core.social_intelligence import fetch_mastodon_tag
            return _external_result("mastodon_public", fetch_mastodon_tag(query or "ai"))

        if action == "list_mcp":
            from core.mcp_registry import list_servers, sdk_available
            servers = [{k: row.get(k) for k in ("name", "transport", "approved", "enabled")}
                       for row in list_servers()]
            return _external_result("mcp_registry", {"sdk_installed": sdk_available(), "servers": servers})

        if action == "mcp_tools":
            from core.mcp_registry import list_server_tools
            return _external_result("mcp_tools", list_server_tools(query or "activepieces"))

        if action == "mcp_call":
            from core.mcp_registry import call_server_tool
            parts = (query or "").split("|", 2)
            srv, tname = (parts[0].strip(), parts[1].strip()) if len(parts) >= 2 else ("activepieces", query.strip())
            if not srv or not tname:
                return "MCP server and tool names are required."
            try:
                targs = _object_args(parts[2]) if len(parts) >= 3 else {}
            except (ValueError, TypeError):
                return "MCP arguments must be a valid JSON object."
            from core import confirm
            from core.mcp_registry import list_servers
            entry = next((dict(x) for x in list_servers() if x.get("name") == srv), None)
            if not entry or not entry.get("approved") or not entry.get("enabled"):
                return "MCP server unavailable or unapproved."
            details = json.dumps(targs, ensure_ascii=False)
            if len(details) > 2000:
                return "MCP arguments too long for safe confirmation; split the request."
            def approved_call():
                if tool_execution_blocked():
                    return "Emergency stop active. Nothing was done."
                current = next((x for x in list_servers() if x.get("name") == srv), None)
                if current != entry:
                    return "MCP configuration changed; request confirmation again."
                result = call_server_tool(srv, tname, targs)
                if player is not None:
                    player.show_content("MCP result", _external_result("mcp_result", result, 4000))
                return "MCP tool completed." if result.get("ok") else "MCP tool failed."
            return confirm.request("mcp_call", f"Run MCP tool {srv}/{tname}", details, approved_call)

        if action == "activepieces_status":
            from core.activepieces_gateway import get_gateway_status
            return _external_result("gateway_status", get_gateway_status())

        if action == "activepieces_discover":
            from core.activepieces_gateway import discover_activepieces_tools
            return _external_result("gateway_tools", discover_activepieces_tools())

        if action == "activepieces_run":
            from core.activepieces_gateway import resolve_and_execute
            parts = (query or "").split("|", 1)
            cap = parts[0].strip()
            if not cap or len(cap) > 128 or any(ord(c) < 32 for c in cap):
                return "Invalid gateway capability."
            raw_args = parts[1].strip() if len(parts) > 1 else ""
            try:
                p_args = _object_args(raw_args) if raw_args.startswith(("{", "[")) else {"query": raw_args}
            except (ValueError, TypeError):
                return "Gateway arguments must be a valid JSON object."
            from core import confirm
            from memory.config_manager import load_api_keys
            # Existing native read-only operations can execute without an extra click.
            cfg = load_api_keys()
            safe_native = {"local_news", "nearby_news", "weather", "web_search", "research",
                           "github_discover", "discover_apis"}
            if cap in safe_native and not cfg.get("activepieces_mcp_url"):
                return _external_result("gateway_native", resolve_and_execute(cap, p_args))
            details = json.dumps(p_args, ensure_ascii=False)
            if len(details) > 2000:
                return "Gateway arguments too long for safe confirmation; split the request."
            endpoint = cfg.get("activepieces_mcp_url")
            def approved_gateway():
                if tool_execution_blocked():
                    return "Emergency stop active. Nothing was done."
                if load_api_keys().get("activepieces_mcp_url") != endpoint:
                    return "Gateway configuration changed; request confirmation again."
                result = resolve_and_execute(cap, p_args, approved=True)
                if player is not None:
                    player.show_content("Gateway result", _external_result("gateway_result", result, 4000))
                return "Gateway action completed." if result.get("ok") else "Gateway action failed."
            return confirm.request("gateway_call", f"Run gateway action {cap}", details, approved_gateway)

        if action == "analyze_data":
            from core.data_analytics import analyze_csv_file, analyze_numbers
            if query.endswith(".csv"):
                return _external_result("csv_analysis", analyze_csv_file(query))
            nums = [float(x.strip()) for x in query.split(",") if x.strip()]
            return json.dumps(analyze_numbers(nums), ensure_ascii=False)

        if action == "forget_memory":
            from memory.memory_manager import load_memory, save_memory
            mem = load_memory()
            removed = 0
            for cat in list(mem.keys()):
                if isinstance(mem[cat], dict) and query in mem[cat]:
                    mem[cat].pop(query, None)
                    removed += 1
            save_memory(mem)
            return json.dumps({"ok": True, "removed": removed, "key": query})

        if action == "record_feedback":
            from memory.memory_manager import update_memory
            import time as _t
            update_memory({"feedback": {f"fb_{int(_t.time())}": {"value": query}}})
            return json.dumps({"ok": True, "saved_feedback": query})

        if action == "discover_apis":
            from core.api_hub import discover_github_apis
            return _external_result("api_discovery", discover_github_apis(query or "public apis openapi"))

        if action == "search_apis":
            from core.api_hub import search_apis
            return _external_result("api_registry", search_apis(query))

        if action == "sync_apis":
            from core.api_hub import sync_worldwide_apis
            return _external_result("api_sync", sync_worldwide_apis(force=True))

        if action == "brain_status":
            from core.multi_brain import get_brain_dashboard
            return _external_result("brain_status", get_brain_dashboard())

        if action == "brain_discover":
            from core.multi_brain import discover_provider_models
            if not query or query.lower() == "ollama":
                return "Specify an enabled non-Ollama provider."
            return _external_result("provider_models", discover_provider_models(query))

        if action == "brain_chat":
            from core.multi_brain import chat_with_fallback
            return _external_result("model_response", chat_with_fallback(query or "Hello AYAT"))

        if action == "github_tool":
            from core.dev_integrations import github_user_repos
            return _external_result("github_repositories", github_user_repos())

        if action == "vercel_tool":
            from core.dev_integrations import vercel_list_projects
            return _external_result("vercel_projects", vercel_list_projects())

        if action == "discover_upgrades":
            from core.continuous_discovery import run_discovery_sweep
            return _external_result("upgrade_discovery", run_discovery_sweep(force=True))

        return "Unknown AYAT Suite action."
    except Exception as e:
        return f"AYAT Suite operation failed ({type(e).__name__}). Please retry."
