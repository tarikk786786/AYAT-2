# AYAT release gate — virtual source only (Rev13.2)

The local release gate replaces informal console-pass claims with a fail-closed, source-bound, structured test receipt. It does not authorize production, install software, use external providers, push code, deploy, sign releases, or autonomously patch anything.

## Commands
- `npm run release:virtual -- 5` — 5–10 full cycles required. Use 10 for the candidate package.
- `npm run release:check` — validates latest successful receipt, source hash, complete named test inventory on every cycle, hashes of each retained structured result and stderr log, and the acceptance ledger evidence.
- `python scripts/adversarial-gate.py` — exercises deliberate regressions, stale proof, tampered evidence, missing tests, altered ledger, abandoned lock and production-denial in disposable copies (requires successful current gate).
- `npm run release:production` — intentionally exits nonzero. Virtual gate cannot promote real AYAT.
- `npm start` — development fixture only, not a release action.
- `node scripts/verify.mjs 1` — quick development check; insufficient to promote a candidate.

Every original 65 case and 12 release-gate cases are named in the required-test inventory. Additional discovered flat cases must also pass; after approval add their names to the inventory so subsequent upgrades cannot accidentally remove them. Skipped, TODO, cancelled, missing, failed, duplicated and substituted required cases block. The check revalidates the current source fingerprint including code, tests, catalog, CI configuration and static documentation. Only known runtime/generated state directories and gate/repeat evidence are excluded. Evidence records are local to docs/gate; a failure invalidates the latest attempted gate. A running/abandoned gate lock blocks reuse until manually reviewed.

The receipt is an integrity and repeatability record, not an authenticated attestation against a malicious caller with local file access. A person able to edit the gate, test inventory and evidence can modify the policy; require reviewed changes and separately signed release attestations for production. A passed gate is strictly a virtual candidate verdict.

## Optional GitHub CI integration
An included workflow runs the same gate on Linux on pull requests, pushes, merge groups and manual runs, without npm installation or external assistant services. It preserves structured evidence as a CI artifact. It is a template, not installed in Tarik's GitHub repo or run on GitHub here. GitHub usage depends on the account's runner/artifact allowance. Action major tags are mutable; review and pin them to verified commits before enabling a security-sensitive CI pipeline.

To make it mandatory on a separate virtual development branch, first commit the isolated package, run the workflow once, then in GitHub rulesets/branch protection require the **AYAT virtual gate (Linux)** check, restrict bypass, and require independent review for gate and inventory changes. Do not apply the fixture workflow blindly to the production branch. Merge-queue trigger is included, no path/branch filter. Actual branch protection is not configured by this archive.

Official references:
- https://nodejs.org/download/release/latest-v24.x/docs/api/test.html
- https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks
- https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets
- https://github.com/actions/upload-artifact

## Still blocked
Actual OpenClaw healthy Gateway and effective policy, physical model/voice/vision/accounts/devices, actual browser rendering, native Windows packaging and 107 production acceptance cases remain unverified. Linux fixture test evidence cannot substitute for those gates. No release to production, update without review, account login or credentials accepted.
