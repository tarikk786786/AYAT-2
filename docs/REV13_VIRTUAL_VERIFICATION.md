# AYAT Rev13 — Virtual implementation and test/fix report
Owner: Tarik Islam | 28 December 2026 IST
**Executable offline virtual implementation, no production certification.** Source archive derives from a8c2c4dba42c225077ff1b9e14d107c4691ef42f, installed upstream OpenClaw version previously verified 2026.12.22. Original repository untouched. Node v24.24.0 on Linux, built-in SQLite, localhost HTTP. No live OpenClaw, real account, external provider, model, camera, microphone, phone or controlled device used.

## Delivered
- Six frontend workspaces + compact Pulse mode and event inspector, actual scoped localhost backend communication. Core deterministic conversation; Canvas virtual browser lease, artifacts and task view; Pulse actual local event history; Radar explicitly no live sources; Nexus persistent fixture notes/goals; Control connectors/devices, 14 workflows, scheduling, exact approval, virtual dispatch, Stop/resume and staged Doctor.
- One virtual authority, SQLite journal, distinct fixture provider DB, explicit owner/paired read-only scope, snapshot/delta projection, versioned object edits, note tombstone IDs, role change clears prior private view, session lifecycle and restart. No real internet side effect.
- Strict virtual-only configuration candidate (exact allowlist-shaped baseline plus expected digest, rejects models/channels/plugins/expanded tools/config writes and weak token shape), live launcher commands disabled in this copy. It is not real upstream policy certification.
- 110 requirements, 125 baseline + 32 proposed controls, 83 original backend + 24 frontend acceptance cases, 14 disabled-by-default workflow recipes preserved in a machine-readable ledger. 0/107 production cases certified.
- One standalone source project ZIP, no node_modules or private data. No npm install needed for the virtual path, Node 24 compatible runtime needed.

## Test–fix–retest loop
| Cycle | Cases | Pass | Fail | Result |
|---|---:|---:|---:|---|
| Initial integration | 43 | 41 | 2 | Found stale note-ID reuse after deletion and task remaining awaiting after verified effect. |
| Repair/regression | 43 | 43 | 0 | Tombstone fencing and receipt-linked task state transitions fixed. |
| Added restart/concurrency/stress | 46 | 46 | 0 | Separate provider/journal crash cases, unknown reconcile, HTTP concurrent CAS, 300 event replay. |
| Added launcher/UI/scheduler | 49 | 49 | 0 | Real local child process restart, exclusive session lock, mock DOM over HTTP, all 14 virtual workflow/clock cases. |
| Final bounded repeat | 5 × 49 | 245 | 0 | Five consecutive full passing runs; repeat execution count is not unique tests. |
| Ledger validation | 10 mutations | 10 rejected | 0 missed | Exact original IDs/entries and DAG, plan-only evidence; not app readiness. |

## Important proven properties (virtual scope)
- Actual independent fixture DB commit before simulated failure: journal DISPATCHED survives close/reopen and becomes UNKNOWN; reconcile reads matching fixture receipt, verifies without duplicate, updates related task. Failure before fixture provider commit remains UNKNOWN with no receipt; no blind retry. This is controlled failure injection, not actual OS power-loss or remote server semantics.
- Owner approval binds exact target/body/cost hash; stale/expired approval or previous stop epoch is denied. Duplicate same command returns stored result, conflicting command is denied. Unapproved recipient/price and unregistered commands denied.
- Two frontend projections converge, detect gap and conflicting duplicate, use snapshot/replay. 300 events delivered in 3 bounded pages and duplicate replay ignored. Viewer omits notes/goals/connector content. UI mock tests verify six surfaces, local chat/note/connect, compact and role switch, not actual browser layout.
- Actual launched virtual server on ephemeral numeric loopback, child process clean stop/reopen, old token rejected and note retained; second same-session process refused. Node startup tested on Linux, not Windows.
- All 14 workflows initially disabled; each virtual recipe exercised explicitly. External-write recipes create approval-bound fixture proposals; protected update stage only; STOP requires explicit owner action; unavailable source state truthful. Opt-in virtual scheduler runs only due enabled jobs once per occurrence, skips excessive catch-up, blocks disabled workflows and respects Stop.
- Eight original wrapper mutation patterns rejected by the new strict virtual-only candidate, including with recomputed digest. It deliberately permits no real providers or live commands. Actual policy enforcement remains a production M01 task.
- No private source state copied. Fixture token is ephemeral; no external provider keys used. The ZIP contains no installer, no model weights, no node_modules. Production zero-error claim impossible.

## Remaining verification boundaries
| Main phase | Virtual status | Real production status |
|---|---|---|
| M00 | Source + contract fixture passes | Actual clean Windows foundation path pending |
| M01 | Local auth, candidate guard, independent fixture journal/effect/stop tested | Actual upstream effective policy and stable Gateway health blocked/pending |
| M02 | Deterministic responses and no-model state | Model connection, local LLM and quality pending |
| M03 | Six UI routes, mini mode, sample reactor, role/HTTP tests | Native Windows shell, visual browser, physical mic/STT/TTS and female voice pending |
| M04 | Fixture note correction/deletion tombstone and viewer scope | Native OpenClaw memory integration, secure erasure and actual learning pending |
| M05 | Unsupported commands denied, simulated registry | Real MCP/tool scope and sandbox pending |
| M06 | Fixture connectors, workflows, artifact and browser lease states, separate receipt recovery | Actual connector login/action, live browser/desktop and real effect verification pending |
| M07 | Unknown/stale sources shown | Actual verified local/global/social feeds and consented vision pending |
| M08–M09 | Fixture pairing/revoke, viewer scope, clean session restart | Physical devices/TV/watch/phone/calls and authenticated remote transport pending |
| M10 | Stage-only Doctor, blocked production update | Real diagnosis, signed update/rollback and production recovery pending |
| M11/L01 | Release blocked | Full 107 production cases, packaging, owner acceptance and Lite optimization pending |

Chromium launcher exists but actual binary /usr/lib/chromium/chromium is missing; Playwright cannot render this UI here. Mock DOM and localhost HTTP were tested, not real rendering or accessibility. UI is a virtual web app, not a signed Windows EXE. No actual backend connection to OpenClaw in virtual edition; prior stable health failure remains unresolved. Policy fixture is intentionally not a production permission broker; raw event content privacy and secure erasure, durable external effect leases, cross-process isolation and real providers require production engineering and tests. No production modifications or promotions made. Runtime resource budgets, actual latency and size comparisons still need measurement.

## Run on your PC
Extract the source project. Node 24.24.0 or compatible Node24 with node:sqlite. No npm ci for virtual app.
```powershell
node scripts/verify.mjs 5
npm start
```
Open the numeric loopback URL printed in the terminal; use the temporary fixture token, never real credentials. Ctrl+C stops. Resume a clean virtual session with `node virtual/main.mjs --resume <session-id>`. Test loop is bounded to 1–10 cycles and fails on regression; never silently auto-patches or certifies. Full logs included in docs/. Next: implement actual M01 against pinned OpenClaw in an isolated owner Windows staging environment and validate effective policy/healthy runtime before enabling real model or account connections.
