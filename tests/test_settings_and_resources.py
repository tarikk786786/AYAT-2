"""
Tests for centralized atomic settings service (fixes silent discard of kokoro_voice/tts_speed)
and system vs AYAT process-tree resource governor.
"""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

import pytest

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))


def test_settings_persists_kokoro_voice_tts_speed_and_resource_mode(tmp_path):
    from core import settings_service as ss
    from core import voice_guard as vg

    cfg_file = tmp_path / "ayat_personality.json"
    seen: list[dict] = []
    ss.on_settings_change(seen.append)

    with patch.object(vg, "PERSONALITY_FILE", cfg_file):
        updated = vg.update_personality_config(
            mode="caring",
            language_style="roman_urdu",
            kokoro_voice="hf_beta",
            tts_speed=1.15,
            resource_mode="lightweight",
            daily_briefing_enabled=False,
            proactive_checkins=True,
        )
        assert updated["kokoro_voice"] == "hf_beta"
        assert updated["tts_speed"] == 1.15
        assert updated["resource_mode"] == "lightweight"
        assert updated["daily_briefing_enabled"] is False
        assert updated["proactive_checkins"] is True

        reloaded = vg.get_personality_config()
        assert reloaded["kokoro_voice"] == "hf_beta"
        assert reloaded["tts_speed"] == 1.15
        assert reloaded["resource_mode"] == "lightweight"
        assert reloaded["language_style"] == "roman_urdu"
        assert len(seen) >= 1


def test_settings_rejects_unknown_keys_explicitly(tmp_path):
    from core import settings_service as ss

    cfg_file = tmp_path / "settings.json"
    with pytest.raises(ValueError, match="Unknown setting key"):
        ss.update_settings({"nonexistent_xyz": 123}, path=cfg_file, strict=True)

    res = ss.update_settings({"nonexistent_xyz": 123}, path=cfg_file, strict=False)
    assert res.get("_validation_warnings")


def test_resource_governor_separates_system_and_ayat_usage():
    from core.resource_governor import get_resource_policy, get_resource_snapshot

    snap = get_resource_snapshot()
    assert snap["system_ram_total_gb"] > 0
    assert snap["ayat_ram_mb"] > 0
    assert snap["background_threads"] >= 1

    for mode in ("ultra_low_power", "lightweight", "balanced", "performance", "auto"):
        pol = get_resource_policy(mode)
        assert pol["mode"] in ("ultra_low_power", "lightweight", "balanced", "performance")
        assert "animation_fps" in pol["policy"]


def test_hardware_scaling_priority_and_pressure_ceiling():
    from core.resource_governor import get_resource_policy
    high = {"system_ram_total_gb": 32, "system_ram_used_pct": 40, "system_ram_avail_gb": 19,
            "system_cpu_pct": 15, "system_cpu_logical": 16}
    assert get_resource_policy("auto", snapshot=high)["policy"]["animation_fps"] == 45
    low = {**high, "system_ram_total_gb": 8, "system_ram_avail_gb": 4}
    assert get_resource_policy("auto", snapshot=low)["mode"] == "lightweight"
    critical = {**high, "system_ram_avail_gb": .2}
    result = get_resource_policy("performance", snapshot=critical)
    assert result["mode"] == "ultra_low_power" and result["pressure_limited"]
    assert result["policy"]["max_workers"] == 1
    assert get_resource_policy("lightweight", snapshot=high)["mode"] == "lightweight"
    assert get_resource_policy("auto", snapshot={"system_ram_used_pct": float("nan")})["mode"] == "lightweight"


@pytest.mark.parametrize("invalid", [None, True, False, "invalid", float("nan"), float("inf"), -1])
def test_invalid_available_memory_is_fail_safe(invalid):
    from core.resource_governor import get_resource_policy
    snap = {"system_ram_total_gb": 32, "system_ram_used_pct": 20, "system_cpu_pct": 10,
            "system_ram_avail_gb": invalid}
    assert get_resource_policy("performance", snapshot=snap)["mode"] == "ultra_low_power"


def test_hardware_pressure_monotonic_seeded_properties():
    import random
    from core.resource_governor import get_resource_policy
    rng = random.Random(2027)
    modes = ("ultra_low_power", "lightweight", "balanced", "performance")
    for _ in range(500):
        total = rng.choice([4, 8, 16, 24, 32, 64, 128])
        ram, cpu, avail = rng.uniform(0, 100), rng.uniform(0, 100), rng.uniform(0, total)
        snap = {"system_ram_total_gb": total, "system_ram_used_pct": ram,
                "system_cpu_pct": cpu, "system_ram_avail_gb": avail,
                "system_cpu_logical": rng.choice([2, 4, 8, 16, 32])}
        stressed = {**snap, "system_ram_used_pct": rng.uniform(ram, 100),
                    "system_cpu_pct": rng.uniform(cpu, 100),
                    "system_ram_avail_gb": rng.uniform(0, avail)}
        for request in ("auto", *modes):
            before = get_resource_policy(request, snapshot=snap)
            after = get_resource_policy(request, snapshot=stressed)
            assert modes.index(after["mode"]) <= modes.index(before["mode"])
            assert after["policy"]["max_workers"] <= before["policy"]["max_workers"]
            assert after["policy"]["animation_fps"] <= before["policy"]["animation_fps"]
            if request != "auto":
                assert modes.index(before["mode"]) <= modes.index(request)
