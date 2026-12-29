# AYAT-Next private repository handoff

Target: tarikk786786/AYAT-Next, private, main branch. The existing AYAT repositories
must not be changed or deleted. This package is an isolated local staging source;
not a production release. No GitHub tokens or personal runtime state belong in Git.

## Publish the local Git bundle
Create a new **empty private** repository named AYAT-Next in the owner account;
do not initialize it with README, license, or gitignore if importing the bundle.
Authenticate using your own GitHub CLI or normal Git credential manager. Do not
paste credentials into AYAT or chat. In a terminal:
```powershell
git clone AYAT-Next.bundle AYAT-Next
cd AYAT-Next
git remote set-url origin https://github.com/tarikk786786/AYAT-Next.git
git push -u origin main
```
Verify repository visibility is private first. If a README was already committed
remotely, inspect and integrate the remote history instead of force-pushing.
The prepared source commit excludes runtime databases, local keys, environment
files, dependency caches, and generated gate/repeat logs. The full tested ZIP
contains source-bound evidence. A Git checkout can regenerate it independently.

## Verify in a clean clone
```powershell
npm test
npm run release:virtual -- 10
npm run release:check
python -B scripts/adversarial-gate.py
npm run host:doctor
npm start
```
The host doctor and production release gate intentionally return nonzero until
actual owner PC tests are fulfilled. The GitHub Actions workflow is included
for virtual verification; remote CI execution and branch protection must be
verified separately. See AGENTS.md for the ongoing Codex maintenance loop.
