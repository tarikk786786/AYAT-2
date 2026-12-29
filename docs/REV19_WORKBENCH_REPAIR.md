# Rev19 repair and diagnosis

The default local server is a staging controller, separate from the hosted design.
Actual recording previously depended on the STT adapter readiness flag. This
prevented basic hardware diagnostics before a decoder was configured.

1. Start the local controller with `npm start` (Node 24.24+).
2. Open the numeric loopback URL printed in the terminal and enter the fixture owner token.
3. In Core, record a microphone clip, allow device permission, speak and finish.
4. Play the recorded clip. Check your microphone, speaker, volume and browser permission.
5. To transcribe, configure the owner-selected whisper.cpp executable and model using
   LOCAL_VOICE_TURN.md and restart. Review the text before sending it.
6. Configure the exact installed Windows female voice and optional local model separately
   as described in the same guide. No cloud or male fallback is added.
7. For Canvas's real selected-tab preview, use the owner-approved CDP configuration in
   OWNER_LOCAL_INTEGRATION.md. Take the lease and explicitly start preview.
8. Control reports connector and model setup state. Gmail/WhatsApp real OAuth and
   other provider account integrations remain unimplemented; simulated connection is
   explicitly a fixture action. Automation fixtures are not external delivery.
9. Stop/mini/role change release audio resources; privacy/lease changes clear both
   browser preview surfaces.

Regression exercises run actual local HTTP with injected media/transport fixtures:
recording and playback without STT, no false transcribe readiness, owner/viewer
scope, shared preview frame and revocation. Real windows, physical sound,
speech accuracy, full duplex barge-in, real account sign-in and native EXE
acceptance need the user's Windows PC and configured resources. Do not treat
fixture successes as live production certification.

Verify: `npm test`, `npm run release:virtual -- 10`, `npm run release:check`,
`python -B scripts/adversarial-gate.py`, `npm run host:doctor`.
