# Verification report — 2026-12-27 (Main foundation 0.1.0)

| Check | Result | Evidence |
|---|---|---|
| Actual upstream dependency install | PASS | npm installed 347 packages, OpenClaw 2026.12.22 (4c846a0), Node v24.24.0. npm lifecycle-script review warnings remain for optional scripts. |
| One agent, state isolation and init | PASS | Local tests; separate .ayat-state and profile, gateway port 19789 |
| Non-destructive reinitialization | PASS | Automated test preserves edited owner file and generated token |
| Reject unsafe initial network configuration | PASS | Tests for wrong port, non-loopback, short token, extra agent |
| Telemetry policy | PASS (configuration and env only) | update.checkOnStart false, OPENCLAW_NO_AUTO_UPDATE=1, CLAWHUB_DISABLE_TELEMETRY=1, DO_NOT_TRACK=1; not a network traffic audit |
| Model guard | PASS | Chat refuses when actual model is not explicitly configured |
| Secret-free doctor | PASS | Test checks generated token is not printed |
| OpenClaw configuration validation | PASS | Real CLI config validate reported Config valid after removing the obsolete heartbeat config |
| Skill discovery | PASS | Real CLI skills list returned all five AYAT skills as eligible and not disabled; does not certify implementations of their described activities |
| Gateway startup | PARTIAL / BLOCKED | Real Gateway reached the HTTP listener with 15 plugins. Catalog worker then failed with EPERM for resource.sock in the restricted execution environment. Stable health, full chat and restart cannot be certified. |
| Actual model response | NOT TESTED | No approved provider/model or credentials supplied |
| Windows runtime, GUI and peripherals | NOT TESTED | Build/test host is Linux, not Tarik's Windows PC |
| Full feature integrations and signed upgrades | NOT TESTED | Initial foundation, not finished project |

Automated test result: **8 passed, 0 failed**.

The initial Gateway attempt was stopped/blocked during the execution environment's review. Default update telemetry was identified and disabled afterward. No further live Gateway startup was attempted because the worker socket restriction still prevents reliable acceptance here. There was no authorization to send usage metadata or choose a cloud service. A model must be explicitly selected in the owner's isolated setup.

The upstream documentation says automatic update checks send versions/platform information by default and that disabling update checks disables the Gateway's update telemetry; third-party providers have their own policies. No assertion is made that the initial attempt sent no data. The new baseline disables those automatic checks and reporting before future runs.

The dependency install occupied approximately **634 MB** on the Linux test host (node_modules only; not RAM). This is initial evidence, not a Windows resource target. Main Edition intentionally has no lightweight optimization work yet.

Reproduce static checks:
```pwsh
npm ci
npm test
npm run ayat -- init
npm run ayat -- validate
npm run ayat -- doctor
npm run ayat -- openclaw skills list --json
```

Then proceed with the owner-authorized model and real physical device tests in README and ROADMAP.
