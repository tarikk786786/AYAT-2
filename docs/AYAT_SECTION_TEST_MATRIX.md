# AYAT — section-by-section acceptance, 2027-01-01

Canonical AYAT-2 main only. Tested source change on prior main 78397d6. The full fixture run passed 1,106 tests and 312 subtests (six skipped). All 18 sections individually passed navigation, layout, scrolling and revisit tests at 820×580 and 1280×720; the six workspaces retain their existing mapping. The table reports deterministic fixtures, NOT production readiness.

Each count is actual JUnit evidence from the named selector groups in `tools/section_acceptance.py`; groups and rows can overlap, so do not sum them. Per-section unit/backend and integration/negative/security suites are grouped; not every individual test kind has been exhaustively exercised in every section. PASS means all selected fixtures passed; PARTIAL means at least one selected specialized fixture was skipped. Live acceptance remains unverified.

| Workspace | Section | UI | Backend fixtures | Integration/boundary fixtures | Fixture status | Live acceptance still required |
|---|---|---:|---:|---:|---|---|
| Companion | Home & Companion | 1 | 29 | 13 | PASS | Natural live conversation, personalization and consent |
| Companion | Voice & Communication | 1 | 28 | 28 | PASS | Physical mic/render, female Hindi/Urdu/Hinglish/English, barge-in latency |
| Mission | Mission Control | 1 | 29 | 14 | PASS | Installed full controller task and effect receipts |
| Mission | Computer & Browser | 1 | 143 | 57 + 1 skipped | PARTIAL | Real Windows desktop/browser/camera with approved effects |
| Knowledge | Knowledge & Books | 1 | 1 | 3 | PASS | Real legal catalogue API and permitted document corpus |
| Companion | Memory & Preferences | 1 | 36 | 14 | PASS | Installed OS-backed memory and long-duration recall |
| Companion | Calendar & Reminders | 1 | 2 | 65 | PASS | Real calendar sync, timezone/notification delivery after restart |
| Knowledge | Research & Discovery | 1 | 40 | 25 | PASS | Live sources, citation accuracy, held-out research evaluation |
| Companion | Movies & Entertainment | 1 | 5 | 11 + 1 skipped | PARTIAL | Authorized broadcaster playback, TMDB account and actual TV |
| Connections | Social Media | 1 | 1 | 9 | PASS | Authorized social account, approved publish receipts and schedule delivery |
| Connections | Connected Accounts | 1 | 14 | 15 | PASS | Real WhatsApp, mail, calendar and other account authentication/effects |
| Connections | Calling & Mobile Access | 1 | 31 | 26 | PASS | Actual phone, TLS pairing, authenticated LiveKit media and hardware |
| Connections | Nearby Info & Alerts | 1 | 86 | 25 | PASS | Live local source freshness, weather, notification and consent |
| Connections | Tools & MCP | 1 | 9 | 19 | PASS | Real approved external MCP servers and effect receipt |
| System | Auto Improvements | 1 | 25 | 17 | PASS | Approved signed update, rollback and unattended endurance |
| Security | Security & Permissions | 1 | 55 | 22 | PASS | Independent security/dependency review and installed platform boundaries |
| System | System Diagnostics | 1 | 19 | 58 + 1 skipped | PARTIAL | Actual EXE, baseline/high-end target hardware and long-duration benchmark |
| Security | Backup & Recovery | 1 | 25 | 26 + 1 skipped | PARTIAL | Actual Windows install restore, OS key/recovery and disaster drill |

## Verification types and remaining gates

- Existing full suite covers unit, integration, contract, regression, system simulation, negative/failure injection, permission/authentication, data integrity, encryption/recovery, concurrency, resource policy and UI journeys where relevant. New separate section tests require all 18 to render and navigate; real backend calls are tested through safe fixtures, not by activating owner accounts.
- Cross-language Rev30 device/recovery fixtures need the original external JavaScript modules (not in this repository) and exact runtime; Node itself was available. Actual Windows Win32 geometry and DPAPI require Windows. Staged Whisper binaries/diagnostic WAV were absent. Do not reconstruct missing legacy modules or silently remove their tests.
- Real Chromium UI acceptance, physical mic/speaker/camera, actual Windows install, authorized external services, release license/CVE audit, cross-device interactions, long endurance, hardware performance and accessibility with real assistive technologies require further verification. Full statement/branch coverage remains a separate target.
- Each CI run publishes JUnit XML, the machine-readable section matrix, coverage and native evidence. No new test failure is tolerated, and a missing required selector or a completely skipped group fails the section gate. Partial groups are explicitly reported and not a full acceptance certificate.
