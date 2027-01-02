# AYAT native visual toolchain — reviewed 2027-01-02

Purpose: original black/red and black/cyan command center, real telemetry,
 geographic visualization, weather radar, live browser and desktop controls.
Only free-first libraries and data sources. Do not copy proprietary product
UIs or embed unrelated engines simply to increase dependency count.

| Candidate | Role and evidence | AYAT decision |
|---|---|---|
| [Qt Widgets/QPainter](https://doc.qt.io/qt-6/qpainter.html), [PyQt6](https://www.riverbankcomputing.com/software/pyqt/) | Existing desktop toolkit, paint, accessibility, layouts | Keep native startup, cached globe, bounded native HUD/metrics. PyQt license remains a distribution consideration (personal-use build; audit commercial distribution separately). |
| [PyQtGraph](https://github.com/pyqtgraph/pyqtgraph) | MIT high-rate scientific plots built over Qt/NumPy; latest README requires Python 3.12+ and NumPy 2.2+ | Candidate for zoomable diagnostic workspaces, not an additional mandatory library for four 2-second charts. Check pinned dependency compatibility before adoption. |
| [VisPy](https://github.com/vispy/vispy) | GPU OpenGL plotting and 3D scenes | Candidate for optional dense native GPU scene after hardware/driver checks. Do not force on baseline. |
| [Globe.gl](https://globe.gl/) / [three-globe](https://github.com/vasturiano/three-globe) / [Three.js](https://github.com/mrdoob/three.js) | WebGL geographic layers and arc paths | Candidate for optional high-end 3D stage; bundle pinned dependencies locally, no CDN runtime. Existing software globe remains fallback. No fake targets. |
| [MapLibre GL JS](https://maplibre.org/projects/gl-js/) | GPU vector/raster maps, globe projection, layer styling | Preferred candidate for advanced radar map layer with explicit provider terms, attribution and offline fallback. No GPU mandatory. |
| [CesiumJS](https://github.com/CesiumGS/cesium) | Apache-2.0 WGS84/3D Tiles engine; optional commercial Cesium ion | Not a mandatory engine; redundant with Globe.gl + MapLibre for current needs; no paid ion. |
| [Web WorldWind](https://worldwind.arc.nasa.gov/web/) / [WorldWindJS](https://github.com/WorldWindEarth/worldwindjs) | Geography/terrain/OGC alternate | Not mandated; community fork notes upstream suspension. |
| [RainViewer API](https://www.rainviewer.com/api.html) and [transition rules](https://www.rainviewer.com/api/transition-faq.html) | Personal/educational radar; historical frames only, max zoom 7, universal blue, rate limit 100/min/IP since 2026 | Existing bounded native radar; do not claim nowcast or guaranteed coverage. Retain permission and provenance. |
| [NASA GIBS](https://www.earthdata.nasa.gov/data/tools/gibs) and [Open-Meteo](https://open-meteo.com/) | Existing background earth imagery/forecast sources | Keep observational data separate from forecast and static packaged globe. Personal-use terms and source health still need verification at runtime. |
| [psutil](https://github.com/giampaolo/psutil) | Existing system sampler | Reuse coherent sampler, no new process or polling. GPU unsupported is N/A. |
| [Chrome DevTools Protocol](https://chromedevtools.github.io/devtools-protocol/) | Existing explicit local browser viewport | Keep loopback-only, permission gated, bounded single flight. |
| [Playwright](https://github.com/microsoft/playwright-python), [pytest](https://github.com/pytest-dev/pytest), [GitHub Actions](https://github.com/actions/runner) | Test browser, source and native Windows execution | Keep actual native evidence. No fake UI screenshots or physical hardware claims. |

## Implemented in this pass
Hardware history displays CPU, memory, GPU and disk as four compact native
instrument charts with 1-minute / 5-minute controls and a real Diagnostics link.
Consumes the existing coherent local metrics snapshots at the existing 2-second
rate. History is memory-only, bounded to 160 samples, rejects invalid timestamps,
duplicates, future/stale/unknown measurements, and breaks lines at missing data
or gaps greater than eight seconds. Percentages use a fixed 0–100 scale and real
elapsed time. No added dependency, network/analytics request or fake samples.
Test screenshots explicitly name isolated synthetic fixture data.
Higher-end GPU engines are candidates only, not installed or verified integrations.
