"""Native dashboard workspace routing and honest presentation-only status."""
from __future__ import annotations

# Each existing Hub section belongs to exactly one workspace. No extra runtime.
WORKSPACES = (
    ("Companion", (0, 1, 5, 6, 8)),
    ("Mission", (2, 3)),
    ("Knowledge", (4, 7)),
    ("Connections", (9, 10, 11, 12, 13)),
    ("Security", (15, 17)),
    ("System", (14, 16)),
)


def section_matches(index: int, title: str, query: str, workspace: str | None) -> bool:
    allowed = next((ids for name, ids in WORKSPACES if name == workspace), None)
    return (allowed is None or index in allowed) and query.strip().casefold() in title.casefold()


def microphone_status(state: str, muted: bool, permissions: dict) -> tuple[str, str]:
    """Do not equate a permission or an unmute choice with actual audio capture."""
    if permissions.get("emergency_stop_active") is True:
        return "STOPPED", "MUTED_C"
    if permissions.get("mic_enabled") is not True:
        return "MIC BLOCKED", "MUTED_C"
    if muted:
        return "MIC MUTED", "MUTED_C"
    if state == "LISTENING":
        return "MIC LISTENING", "GREEN"
    if state in ("NO ENGINE", "CONNECTING", "RECONNECTING"):
        return "MIC NOT CONNECTED", "MUTED_C"
    if state == "SLEEPING":
        return "MIC STANDBY", "PRI"
    return "MIC ALLOWED", "PRI"


def display_state(runtime: str, mic: str) -> str:
    """Present the runtime state consistently on both header and core."""
    if mic == "STOPPED":
        return "STOPPED"
    if runtime == "LISTENING" and mic in ("MIC BLOCKED", "MIC MUTED"):
        return "MUTED" if mic == "MIC MUTED" else "MIC BLOCKED"
    return runtime


# The desktop shell presents direct sections, not a second service registry.
# Every index is an existing lazy Hub section.
NAV_GROUPS = (
    ("Personal", (("Personal assistant", 0), ("Voice & conversation", 1),
                  ("Calendar & reminders", 6), ("Entertainment", 8))),
    ("Intelligence & work", (("Mission & automation", 2), ("Computer workbench", 3),
                  ("Memory & knowledge", 4), ("Personal memory", 5),
                  ("Research centre", 7), ("Agents & MCP tools", 13), ("Evolution & upgrades", 14))),
    ("Connections", (("Communication & social", 9), ("Connected accounts", 10),
                     ("Devices & calling", 11), ("World & local awareness", 12))),
    ("Administration", (("Security & privacy", 15), ("System diagnostics", 16),
                        ("Backup & recovery", 17))),
)


def command_readiness(runtime: str, permissions: dict, stop_pending: bool, callback_ready: bool):
    """Return (admit text, accessible explanation, recovery target).
    A disconnected voice session may still use the existing text fallback.
    No permission is granted by presentation; dispatch rechecks centrally.
    """
    stopped = permissions.get("emergency_stop_active")
    if stop_pending:
        return False, "Stopping operations. Your draft is retained.", "security"
    if stopped is True:
        return False, "Emergency stop is active. Review Security before resuming.", "security"
    if stopped is not False:
        return False, "Security status unavailable. Commands are blocked.", "security"
    if not callback_ready:
        return False, "Runtime is starting. Your draft is retained.", None
    if runtime == "NO ENGINE":
        return True, "No eligible voice engine. Configure providers; text fallback may be available.", "providers"
    if runtime in ("CONNECTING", "RECONNECTING"):
        return True, "Voice session connecting. Text fallback may be available.", "providers"
    if runtime == "SLEEPING":
        return True, "Voice is on standby. Wake AYAT if a command is refused.", "wake"
    if permissions.get("mic_enabled") is not True:
        return True, "Microphone permission is blocked. Text is still available.", "security"
    return True, "", None


def side_columns(width: int, height: int, focus: bool) -> tuple[int, int, bool]:
    """Keep the central HUD legible, including small display / TV mode."""
    compact = width < 1080 or height < 720
    left = max(190, min(250, int(width * .19)))
    right = max(290, min(470, width-left-340, int(width * (.29 if focus else .30))))
    return left, right, compact
