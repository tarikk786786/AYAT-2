# AYAT — Main Edition (0.1.0 foundation)

AYAT is Tarik's personal assistant built around **one pinned, real OpenClaw Gateway**, not another autonomous agent framework. This repository starts the functionality-first edition. It is not the finished assistant and does not claim that the camera, voice, integrations or local models have been installed.

**Order of work:** make the complete Main Edition pass its functional acceptance tests; preserve a tested release; then create a lightweight edition from the same capability contracts. Do not trade away functionality for size before that milestone.

## Getting started on Windows 11

1. Use a supported Node.js version (the baseline was tested with Node 24.24.0). See [OpenClaw installation requirements](https://docs.openclaw.ai/install). Install Node from its official source.
2. Extract this source project into a private folder, open PowerShell there, and run:

```powershell
npm ci
npm run ayat -- init
npm run doctor
npm run ayat -- validate
npm run ayat -- configure
```

The configure step opens OpenClaw's actual model configuration wizard. **Select only a model/provider you authorize, and check its free quota and terms.** AYAT does not configure a paid provider, obtain keys, or silently fall back to paid models. Do not paste credentials into source code or send them to the assistant. Model setup may make a provider test request.

Once the provider is explicitly configured, start the underlying Gateway in a terminal:

```powershell
npm start
```

Keep it open. From another PowerShell window in the same project:

```powershell
npm run ayat -- status
npm run ayat -- dashboard
npm run ayat -- chat "Assalamu Alaikum AYAT. Help me plan today's learning."
```

Ctrl+C in the Gateway terminal stops it. Official Control UI is the initial interface. The command uses a single Gateway, not a second local agent instance. If the Gateway does not become healthy, do not proceed to integrations.

The project is configured for localhost port **19789** and an isolated, named profile. If the port is already used, stop and resolve the conflict; do not kill another application. Never expose the Gateway on a public interface.

## What's included

- The exact OpenClaw runtime dependency and dependency lockfile.
- Cross-platform Node launcher, non-destructive private initialization, config guard and diagnostic command.
- A single agent identity, initial Hindi/Urdu/Hinglish/English persona and explicit safety/permission guidance.
- Five OpenClaw workspace skill instruction templates: learning, research, growth, evolution and ambient awareness.
- Documented capability inventory, implementation phases and acceptance checklist.
- Automated tests for the application foundation.
- Initial loopback-only Gateway, random authentication secret, minimal tool profile and disabled automatic update telemetry.
- No auto-install of a system service and no connection to your existing AYAT repositories or personal accounts.

The installation uses the upstream package. If npm reports install lifecycle scripts requiring approval, review the exact pinned packages/scripts before allowing them; do not blindly approve all packages. The test environment installed the package and ran its CLI without globally approving lifecycle scripts. Some optional plugins may require separately reviewed dependencies.

## Owner controls and private data

`.ayat-state/` is generated locally and stores the config, auth data, sessions, and mutable workspace. It is excluded from Git and delivery. The workspace files under `workspace/` are templates copied once; edit the generated workspace through official UI as needed. Re-running init does not overwrite it.

`npm run ayat -- openclaw <arguments>` is a **human-owner** access path to the real OpenClaw CLI. Do not expose it to untrusted requests, a web endpoint or other users. Initial tools are deliberately minimal. Expand permissions only through the later acceptance sequence. Prompt instructions alone are not enforceable security. Do not expose the launcher or state to a less-trusted OS account. On Windows, configure appropriate ACLs and ensure the private state directory is accessible only to the owner.

Automatic update checks/reporting and ClawHub telemetry are disabled in launched processes. Explicitly authorized model providers, channels and software installation may still contact their own services. Owner-approved update review will be implemented separately; files must not be silently modified. No private token or auth state is included in the ZIP.

## Directory structure

```text
AYAT/
  package.json / package-lock.json
  src/
    foundation.mjs        isolated initialization and OpenClaw adapter
    cli.mjs               human-owner commands
  workspace/
    AGENTS.md SOUL.md USER.md IDENTITY.md MEMORY.md TOOLS.md HEARTBEAT.md
    skills/               reusable instruction templates
  docs/
    capabilities.json     honest acceptance states
    ROADMAP.md            functionality-first build plan
    VERIFICATION.md       actual test evidence and remaining blockers
  test/
    foundation.test.mjs
  .ayat-state/            generated locally, never shipped or committed
```

## Important limitations

The build environment installed and verified OpenClaw and accepted the configuration. Initial real Gateway startup reached its HTTP listener, but model catalog worker creation was blocked by the environment's Unix socket permission restriction. It is not a confirmed healthy end-to-end runtime. The subsequent startup was not attempted after a telemetry safety review; update telemetry was disabled and the resulting configuration was validated. No real AI model, external account, device or Windows hardware is connected. The complete Main Edition is still under construction.

See `docs/ROADMAP.md` and `docs/VERIFICATION.md` before enabling any additional capability.

## Upstream references

- [OpenClaw install](https://docs.openclaw.ai/install)
- [Windows](https://docs.openclaw.ai/platforms/windows)
- [Isolated Gateways](https://docs.openclaw.ai/gateway/multiple-gateways)
- [Agent workspace](https://docs.openclaw.ai/concepts/agent-workspace)
- [Configuration validation](https://docs.openclaw.ai/cli/config)
- [Model setup](https://docs.openclaw.ai/cli/configure)
- [Tool policy](https://docs.openclaw.ai/gateway/config-tools/tool-policy)
- [Telemetry controls](https://docs.openclaw.ai/gateway/telemetry)
