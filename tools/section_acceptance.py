"""Map actual collected JUnit results to the 18 AYAT Hub sections.

A fixture pass is not a live-capability, Windows or hardware certification.
No separate runtime/service, no test re-execution and no invented test count.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import xml.etree.ElementTree as ET

# Each entry is (workspace, section, backend fixtures, integration/boundary
# fixtures, unresolved real acceptance). Selectors are exact module names or
# module::test-name prefixes and may overlap: do NOT sum section test counts.
SECTIONS = [
    ("Companion", "Home & Companion", ["test_life_intelligence", "test_life_scenarios_500", "test_ayat_hub_deep"], ["test_settings_and_resources", "test_adaptive_intelligence"], "Natural live conversation, personalization and consent"),
    ("Companion", "Voice & Communication", ["test_voice_and_perf", "test_voice_responsiveness", "test_rev44_voice_reliability", "test_rev61_speech_bounds", "test_pcm_adversarial", "test_wake_word_readiness"], ["test_gemini_voice_safety", "test_main_mic_recovery", "test_tts_cancellation_regressions", "test_rev41_windows_audio"], "Physical mic/render, female Hindi/Urdu/Hinglish/English, barge-in latency"),
    ("Mission", "Mission Control", ["test_rev51_task_effect_recovery", "test_rev36_tasks_and_cloud"], ["test_qa_failure_injection", "test_rev33_event_bus_and_registry", "test_e2e_scenarios"], "Installed full controller task and effect receipts"),
    ("Mission", "Computer & Browser", ["test_rev37_browser", "test_rev37_computer", "test_rev37_screenact", "test_rev36_file_workflows"], ["test_rev41_windows_control", "test_rev42_screenview_privacy", "test_rev38_perception"], "Real Windows desktop/browser/camera with approved effects"),
    ("Knowledge", "Knowledge & Books", ["test_section_backend_journeys::test_knowledge_import"], ["test_section_backend_journeys::test_knowledge_invalid", "test_section_backend_journeys::test_knowledge_discovery", "test_section_backend_journeys::test_knowledge_stop", "test_suite_tool_boundaries::test_external_content_preserves_boundary_and_failure[discover_books-"], "Real legal catalogue API and permitted document corpus"),
    ("Companion", "Memory & Preferences", ["test_rev43_memory_safety", "test_rev46_memory_protection", "test_rev49_protected_settings"], ["test_rev54_credential_recovery", "test_settings_and_resources"], "Installed OS-backed memory and long-duration recall"),
    ("Companion", "Calendar & Reminders", ["test_rev36_tasks_and_cloud::test_routine_startup", "test_section_ui_journeys::test_calendar_routine_refresh"], ["test_rev39_cloud_protocol", "test_rev39_cloud_state", "test_life_intelligence"], "Real calendar sync, timezone/notification delivery after restart"),
    ("Knowledge", "Research & Discovery", ["test_rev37_research_workflow", "test_rev36_screen_and_research", "test_discovery_piper_regressions"], ["test_model_cost_policy", "test_rev37_cloud_boundaries", "test_data_analytics_hardening"], "Live sources, citation accuracy, held-out research evaluation"),
    ("Companion", "Movies & Entertainment", ["test_live_tv", "test_section_backend_journeys::test_movies"], ["test_rev30_device_and_ingress", "test_rev42_screenview_privacy", "test_suite_tool_boundaries::test_external_content_preserves_boundary_and_failure[search_movies-"], "Authorized broadcaster playback, TMDB account and actual TV"),
    ("Connections", "Social Media", ["test_section_backend_journeys::test_social_concurrent"], ["test_section_backend_journeys::test_social_corruption", "test_section_backend_journeys::test_social_public", "test_section_ui_journeys::test_social_draft_denial", "test_virtual_user_journeys", "test_suite_tool_boundaries::test_external_content_preserves_boundary_and_failure[social_monitor-"], "Authorized social account, approved publish receipts and schedule delivery"),
    ("Connections", "Connected Accounts", ["test_connection_management", "test_virtual_user_journeys"], ["test_rev54_credential_recovery", "test_rev50_registry_contract"], "Real WhatsApp, mail, calendar and other account authentication/effects"),
    ("Connections", "Calling & Mobile Access", ["test_livekit_calling", "test_rev57_call_isolation", "test_rev59_livekit_room_security", "test_rev60_asterisk_isolation"], ["test_dashboard_browser_contract", "test_rev55_remote_sessions", "test_rev56_transport_security", "test_dashboard_ingress_regressions", "test_cross_runtime_reference::test_device", "test_network_launch_safety"], "Actual phone, TLS pairing, authenticated LiveKit media and hardware"),
    ("Connections", "Nearby Info & Alerts", ["test_awareness_research_reconciliation", "test_rev40_runtime"], ["test_life_intelligence", "test_doctor_evidence"], "Live local source freshness, weather, notification and consent"),
    ("Connections", "Tools & MCP", ["test_rev50_registry_contract", "test_remote_mcp_acceptance", "test_rev33_event_bus_and_registry"], ["test_virtual_user_journeys", "test_rev51_task_effect_recovery", "test_suite_tool_boundaries"], "Real approved external MCP servers and effect receipt"),
    ("System", "Auto Improvements", ["test_ayat_diagnostics_scheduler_regressions", "test_prod_readiness_regressions", "test_adaptive_intelligence"], ["test_release_safety_regressions", "test_rev52_brain_manifest"], "Approved signed update, rollback and unattended endurance"),
    ("Security", "Security & Permissions", ["test_rev41_platform_security", "test_rev52_brain_manifest", "test_rev36_dashboard_security"], ["test_rev42_screenview_privacy", "test_rev56_transport_security", "test_qa_failure_injection", "test_suite_tool_boundaries", "test_network_launch_safety"], "Independent security/dependency review and installed platform boundaries"),
    ("System", "System Diagnostics", ["test_doctor_evidence", "test_settings_and_resources", "test_runtime_smoothness"], ["test_rev41_windows_foundation", "test_candidate_acceptance", "test_windows_historical_recovery"], "Actual EXE, baseline/high-end target hardware and long-duration benchmark"),
    ("Security", "Backup & Recovery", ["test_rev47_encrypted_backups", "test_rev48_portable_recovery", "test_rev53_ordinary_recovery"], ["test_rev54_credential_recovery", "test_rev30_recovery_crypto", "test_rev46_memory_protection", "test_cross_runtime_reference::test_recovery"], "Actual Windows install restore, OS key/recovery and disaster drill"),
]


def load_cases(junit: Path) -> list[dict]:
    cases = []
    for row in ET.parse(junit).iter("testcase"):
        class_name = row.get("classname", "")
        module = next((part for part in class_name.split(".") if part.startswith("test_")), "")
        name = row.get("name", "")
        status = ("failed" if row.find("failure") is not None or row.find("error") is not None else
                  "skipped" if row.find("skipped") is not None else "passed")
        cases.append({"module": module, "name": name, "class": class_name, "status": status})
    if not cases:
        raise ValueError("Missing test cases in JUnit evidence")
    return cases


def matches(case: dict, selector: str) -> bool:
    module, _, prefix = selector.partition("::")
    return case["module"] == module and (not prefix or case["name"].startswith(prefix))


def summarize(cases: list[dict], selectors: list[str]) -> dict:
    selected = [c for c in cases if any(matches(c, s) for s in selectors)]
    missing = [s for s in selectors if not any(matches(c, s) for c in selected)]
    counts = {s: sum(c["status"] == s for c in selected) for s in ("passed", "failed", "skipped")}
    status = ("FAIL" if counts["failed"] else "MISSING" if missing or not counts["passed"] else
              "PARTIAL" if counts["skipped"] else "PASS")
    return {"status": status, **counts, "missing_selectors": missing, "selectors": selectors}


def report(junit: Path) -> dict:
    cases = load_cases(junit)
    rows = []
    for index, (workspace, name, backend, boundary, live) in enumerate(SECTIONS, 1):
        ui = [f"test_section_ui_journeys::{name}[section-{index:02d}]" for name in
              ("test_section_navigation_layout_and_revisit", "test_section_failure_and_retry")]
        groups = {"native_navigation_layout_scroll": summarize(cases, ui),
                  "backend_fixtures": summarize(cases, backend),
                  "integration_failure_security_fixtures": summarize(cases, boundary)}
        states = [r["status"] for r in groups.values()]
        status = ("FAIL" if "FAIL" in states else "MISSING" if "MISSING" in states else
                  "PARTIAL" if "PARTIAL" in states else "PASS")
        rows.append({"section": index, "workspace": workspace, "name": name,
                     "fixture_status": status, "groups": groups,
                     "live_acceptance": {"status": "NOT VERIFIED BY THIS RUN", "required": live}})
    return {"scope": "deterministic per-section JUnit mapping; groups share tests and counts must not be summed",
            "ok": all(row["fixture_status"] in ("PASS", "PARTIAL") for row in rows),
            "all_section_fixtures_pass": all(row["fixture_status"] == "PASS" for row in rows),
            "sections": rows}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--junit", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    result = report(args.junit)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    for row in result["sections"]:
        print(f"{row['section']:02d} {row['name']}: {row['fixture_status']}")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
