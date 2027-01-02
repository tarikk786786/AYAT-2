# AYAT — Horizon design prototype
This is a visually interactive, isolated Qt Quick design review, not a replacement controller or runtime. Run `python tools/ayat_design_preview.py` with the existing PyQt6 environment. It never reads owner settings, accesses devices, makes API requests, accepts commands for execution, or alters stop state. Preview switches change only visual state. The production shell remains untouched until the owner approves this direction.

## Reusable foundations
- Qt Quick Controls / Layouts (Qt's open-source qtdeclarative repository): built-in buttons, field, scroll view, dialog, shortcut, stack, responsive layout and scene graph.
- Lucide icons: vendored reviewed SVG icon subset from https://github.com/lucide-icons/lucide (ISC/MIT license in icons/LICENSE; stroke color adjusted only).
- Existing AYAT offline Earth texture and core.globe_projection, from the original historical NASA Blue Marble texture already attributed in gui/assets/EARTH_SOURCE.md. No live imagery or geolocation implied.
- Existing backend navigation concepts and boundaries (18 Hub sections plus engine/configuration pages); no second agent.
- Other evaluated repositories: https://github.com/microsoft/WinUI-Gallery for adaptive information architecture, https://github.com/zhiyiYo/PyQt-Fluent-Widgets for Qt patterns (GPL-3.0; not added to CC BY-NC project), https://github.com/pyqtgraph/pyqtgraph for optional high-rate charts (not added), https://github.com/vasturiano/globe.gl and https://github.com/maplibre/maplibre-gl-js for existing optional world extension, https://github.com/open-webui/open-webui as interaction reference only. No copied proprietary UI, imported branding, paid assets, or new dependencies.

The desktop experience contains Companion, Brain, Memory, Voice, World, Workbench, Vision, Research, Agents, Automation, Communications, Devices, Evolution, Diagnostics, Security and Settings. Each workspace exposes distinct UI affordances; none claims a live external connection in this review. Production wiring must map actions onto the one existing controller, permission gates, immutable snapshots and worker dispatch; no new runtime.

## Production integration contract
| Design surface | Existing source of truth |
|---|---|
| Companion, conversation, measured voice animation | ui.JarvisUI signals and gui.window.MainWindow; main.py existing voice controller |
| Provider and model configuration | gui.providers_panel, providers.engine_pipeline, core.settings_service |
| World and radar | core.globe_projection, gui.native_radar; explicit owner permission and existing bounded observation worker |
| Workbench and browser | gui.workbench, gui.live_workbench_panel; existing loopback-only preview worker |
| Every section | gui.workspaces.NAV_GROUPS and gui.ayat_hub.AyatControlCenter existing lazy sections |
| Connections | gui.connection_panels, core.livekit_calling and existing credential boundaries |
| Safety and pending approvals | core.security_hub, core.tasks.effects and actual controller stop state |
| System diagnostics | gui.metrics, resource governor, existing doctor |
| Themes | gui.theme and gui.look; keep saved preferences and accessibility |
The QML presentation must receive a bounded snapshot bridge from the existing main-thread window, not construct another controller or provide a second route around permission admission. Map keyboard navigation, draft persistence, owner-confirmed resets, real source status, and low-resource fallbacks before switching the default UI.

## Local design-only evidence
Run `QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software python tools/test_ayat_design_preview.py` on a test host. It renders all 19 workspaces, tests radar selection, retained draft and disabled send after stop, stop review, cinema, and 820×680 / 1280×720 / 1600×1000 / 1920×1080. This tests design controls, not actual backend effects or Windows packaging.
