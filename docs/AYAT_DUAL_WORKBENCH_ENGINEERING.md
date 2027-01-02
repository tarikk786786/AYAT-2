# Adaptive Earth, radar and browser workbench — 2027-01-02

Baseline: ee0c57974e923499691b881343f03f3a1cceef3c. Windows run
[53264899610](https://github.com/tarikk786786/AYAT-2/actions/runs/53264899610)
passed verification, coverage, native screenshot checks and portable candidate
smoke. Actual screenshot inspection shows the Earth displayed correctly but
the browser and radar are mutually exclusive at all viewport sizes, and browser
target IDs must be entered manually. This iteration fixes those usability gaps.

## Research and engineering decision

| Primary source | Adopted mechanism | Reason |
|---|---|---|
| [Qt QSplitter](https://doc.qt.io/qt-6/qsplitter.html) | Native horizontal splitter with non-collapsible children and non-opaque resize | Resizable dual workspace, no extra renderer or compositor; avoid constant redraw during handle drag. |
| [Qt QStackedWidget](https://doc.qt.io/qt-6/qstackedwidget.html) | Remove/reparent the same Qt pages, preserve their stable indices | One existing browser worker and one existing radar transaction; compact mode restores normal focused tabs. |
| [Chrome DevTools Protocol](https://chromedevtools.github.io/devtools-protocol/) | Explicit local GET /json/list, page target IDs, existing bounded JPEG screenshot commands | A usable local tab picker and visible opt-in live preview without adding WebEngine or copying a browser. CDP is powerful and unsupported as a stable public API; do not expose it on a LAN. |
| [Chrome remote-debugging security changes](https://developer.chrome.com/blog/remote-debugging-port) | Separate test/automation data directory only | Do not use a real default browser profile or disable Chrome's protections. No implicit browser startup or account access. |
| [HTTPX streaming](https://www.python-httpx.org/quickstart/#streaming-responses) | Bounded response, no proxy environment or redirect, explicit loopback target | Prevent unbounded discovery payloads and remote redirects. Ignore remote debugger URLs and all URLs returned by listing. |
| Existing Globe.gl/Three.js/MapLibre and native Earth/radar | Keep native software Earth and existing opt-in advanced GPU Earth | Fast default with no new runtime package, GPU or paid requirement. |

The default compact view remains useful on the minimum Windows baseline. On
workbench widths >=820 logical pixels the Dual view button exposes a native
splitter; switching routes or resizing below the threshold restores the
original pages. The globe and sound display stay above, and conversation,
system/task and log tabs remain accessible on the right. Radar is still
explicit-load and requires its existing location permission. No radar
observations are carried across the split lifecycle after deactivation.

Browser discovery is an explicit, permission-gated GET to the selected
127.0.0.1 port, capped at 128 KiB and 32 page IDs/titles. A selected tab may be
captured once or explicitly previewed live through one worker and a two-second
Qt timer. Live stops and clears on hiding, leaving the browser workspace,
emergency stop/permission revocation, changing port/target or failed capture.
No navigation, clicks, JS evaluation, cookies, authentication extraction, remote
URLs, or automatic browser startup. No silent polling at startup. A running
request may finish after stop; its generation cannot restore cleared data.
The owner must already have a dedicated local debugging browser profile on the
chosen port. Keep it loopback-only and close that profile when finished.

## Verification

Local 11 pure regressions pass (three discovery/transport tests, three globe
tests and five dashboard presentation cases). New native Qt tests cover dual
reparenting/reflow, tab selection, single-flight live capture and late-result
revocation. The hosted native harness captures a standalone wide workbench
because hosted Windows resolution caps the actual main window; no fake
1920×1080 screenshot. The browser acceptance script exercises discovery and
a JPEG capture in a disposable real Chromium profile in addition to pairing.
These new hosted tests and candidate build remain required. Physical Windows
devices, actual signed-in services and radar coverage are not certified.
