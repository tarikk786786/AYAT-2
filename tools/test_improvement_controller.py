"""
tools/test_improvement_controller.py — Tests for .improvement state,
ImprovementController lifecycle, resource guard, and evidence-based scorecard.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_improvement_state_files_present() -> None:
    imp = ROOT / ".improvement"
    expected = (
        "STATE.json",
        "TASK_QUEUE.json",
        "REQUIREMENTS.json",
        "BASELINE.json",
        "BENCHMARK_HISTORY.json",
        "ISSUE_REGISTRY.json",
        "RESEARCH_LOG.md",
        "ITERATION_HISTORY.md",
        "BLOCKERS.md",
        "LAST_STABLE_VERSION.json",
        "NEXT_ACTION.md",
    )
    for name in expected:
        p = imp / name
        assert p.exists(), f"Missing .improvement/{name}"
        if name.endswith(".json"):
            json.loads(p.read_text(encoding="utf-8"))
    print("PASS  All 11 .improvement persistent recovery files valid")


def test_controller_and_scorecard() -> None:
    from core.improvement_controller import ImprovementController, compute_scorecard

    sc = compute_scorecard()
    assert 0 <= sc["overall_score"] <= 100
    assert len(sc["categories"]) == 14
    assert "REQ-CALL-03" in sc["blocked_requirements"]

    controller = ImprovementController()
    # Exercise the lifecycle without starting unrelated scheduled jobs. Test
    # both headless and working-device results instead of requiring hardware.
    with (patch.object(controller, "_loop", side_effect=controller._stop_event.wait),
          patch("core.improvement_controller.is_emergency_stopped", return_value=False),
          patch.object(controller, "_under_high_load", return_value=False),
          patch("core.improvement_controller.audit_event"),
          patch("core.system_diagnostics.audio_devices_summary") as audio):
        try:
            assert controller.start()["ok"] is True
            assert controller.pause()["paused"] is True
            assert controller.resume()["paused"] is False
            for audio_ok in (True, False):
                audio.return_value = {"ok": audio_ok, "inputs": [], "outputs": [],
                                      "error": "" if audio_ok else "no audio device"}
                hc = controller.run_health_check_now()
                assert hc["brain_ok"] is True, hc
                assert hc["ok"] is audio_ok, hc
                assert hc["audio"] == audio.return_value
                job = controller.status()["jobs"]["health_check"]
                assert job["status"] == ("PASS" if audio_ok else "WARNING")
            with patch.object(controller, "_under_high_load", return_value=True):
                assert controller.run_health_check_now()["skipped"] is True
        finally:
            assert controller.emergency_stop()["emergency"] is True
            if controller._thread is not None:
                controller._thread.join(timeout=2)
                assert not controller._thread.is_alive()
    print(f"PASS  ImprovementController & Quality Scorecard (overall={sc['overall_score']})")


if __name__ == "__main__":
    test_improvement_state_files_present()
    test_controller_and_scorecard()
    print("ALL_IMPROVEMENT_CONTROLLER_TESTS_PASSED")
