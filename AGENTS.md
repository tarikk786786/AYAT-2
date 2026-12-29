# AYAT-Next maintenance contract

This is a private, local-first **staging** source tree, not a production assistant.
Do not claim a real account, model, microphone, browser, native Windows EXE, or
OpenClaw runtime is working based on the fixture gate. Production remains blocked
until every actual case in catalog/rev12-ledger.json has owner-host evidence.

## Codex working loop
1. Read README.md, docs/RELEASE_GATE.md, docs/HOST_ACCEPTANCE_MATRIX.md, and the relevant adapter docs.
2. Verify the current source with npm test. Record failing tests before repairing a defect.
3. Make the smallest coherent root-cause change; add a named regression and preserve old cases.
4. Run targeted tests, then npm test, then npm run release:virtual -- 10.
5. Run npm run release:check and python -B scripts/adversarial-gate.py. If any gate fails, diagnose and repeat; never remove required tests or alter evidence to pass.
6. Run npm run host:doctor, record actual missing dependencies/device/account blockers, and preserve the production denial.
7. Review the diff and source fingerprint, ensure no credentials, private state, or raw account data are staged, commit to an isolated branch, and verify clean checkout.
8. Stop after a bounded successful verification or report a concrete blocker; no uncontrolled auto-updates or infinite repair loop.

One authoritative controller, local loopback by default, explicit owner consent
for live adapters, deny model-initiated actions and uncontrolled account access.
Do not introduce paid services, duplicate agents, automatic installation, opaque
telemetry, secret logging, or destructive upgrades. Use owner-approved test-only
profiles and credentials, separately from production. No automatic deployment.
