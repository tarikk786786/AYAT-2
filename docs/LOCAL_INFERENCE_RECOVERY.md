# Rev15: optional text-only inference and local workspace recovery

This is a staging extension to the existing local workspace controller, not production OpenClaw integration, a second autonomous agent, an installed model or actual voice loop. Default mode is offline with no inference traffic. All 107 live acceptance cases remain unverified. No extra npm dependency, paid route, model download or automatic installation is added.

## Optional local model connection
Only proceed if you have already installed a trusted single-model llama.cpp-compatible server and a legitimately licensed multilingual GGUF model on your PC, and confirmed that it runs offline with no tools or proxy/forwarding. Localhost does not prove a server is offline, free, authentic, or safe: a hostile/incorrect local server could transmit data or log it. AYAT cannot verify process identity, model weights, terms, hidden upstream routing, or the server's retention. Use only synthetic/test prompts for staging. No real credentials, private notes or personal conversation should be submitted to the endpoint without your explicit decision and external verification.

For a compatible installed llama.cpp version, example launch using an existing local model (confirm flags using the installed executable's help and verify license/weights/CPU/RAM before starting):
```powershell
llama-server -m "C:\\Models\\approved-multilingual.gguf" --host 127.0.0.1 --port 8080 --alias ayat-local -ngl 0 -t 2 -c 2048
```
Run AYAT separately in its extracted project directory:
```powershell
node virtual/main.mjs --owner-local-inference 8080 ayat-local
```
Use the printed loopback address and ephemeral owner fixture token. Core command:
```text
/ask What is a simple way to organize my day?
```
Use `/ask` explicitly for each turn. Ordinary text remains a fixture, not a live LLM. Local commands such as /calc, /find and /remind remain deterministic; they never send notes or results to the endpoint. The adapter uses only POST /v1/chat/completions, numeric 127.0.0.1 configured port, exact response model alias, no auth, no tools/function calls, no streaming, fixed concise description, 256 maximum output tokens and 2,000-character input. Response cap 32 KiB / 8,000 characters. One in-flight request per process, 20-second transport timeout and 23-second UI timeout, no redirect or proxy logic, no automatic retry, no fallback, no network path except explicit request to configured local port. Refusal, 429, oversized body, invalid response, wrong alias or nontext/tool response are explicit failures. Not a guarantee of actual backend model semantics.
 
Only owner role can use this route. It does not include saved memory/chat history, recordings, tools, credentials, or environment keys. Prompt/response do not enter AYAT's journal or command result table; only state event metadata is recorded, never provider error bodies. The browser shows response transiently, clears it on role/session switch. The endpoint may independently log/process the input. Global Stop, browser disconnect/role switch, explicit cancellation, token revocation and process shutdown fence late results and abort the client transport; this cannot prove server-side inference compute has stopped. Restart never restores inference configuration: explicitly pass option again if desired. Crash leaves a cancellation marker for interrupted text requests, without reissuing them. A successful response means **text observed from owner-configured loopback endpoint, identity not verified**; never production ready. Exact alias is only a protocol check, not model attestation.

No model binary or weights were present in the test execution host. Tests use actual HTTP sockets with deterministic endpoint fixtures, not model inference. There is no local model hallucination, reasoning, language quality, streaming, acoustic barge-in, or end-to-end physical STT→LLM→TTS certification. Existing host doctor + microphone diagnostic remain separate and default off. Test actual Hindi/Urdu/Hinglish/English speech only on owner Windows after the local approved model, real Whisper recognition, TTS locale and barge-in are verified. This package is not a native Windows executable. 
Reference interface: https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md

## Portable recovery
Nexus > Workspace recovery > Generate recovery JSON. Copy the JSON into a private trusted local file. It contains plaintext notes, goals, and artifacts; no encryption, signatures or secure erase. Do not share private content. No automatic transfer or archive creation. 100 records and 96 KiB compact JSON limit; oversized export fails instead of making a partial backup.
Restore: paste the previously exported JSON into recovery field and click Restore as new records. Strict data type/schema/version/checksum (accidental-corruption check, not authentication), count/size bounds, owner-only, atomic transaction. New records have new IDs; existing records are untouched. Same request ID cannot duplicate the import; a separate user-initiated import creates another copy. Cannot restore from stopped state. No reminders, jobs, accounts, tokens, chat, settings, effects, provider receipts, or credentials included or replayed. This is a portable local content export, not a complete SQLite/PITR backup or signed disaster-recovery system. Use a separate encrypted real backup process for production.

## Verification
```powershell
npm run release:virtual -- 10
npm run release:check
npm test
npm run host:doctor
```
Host doctor exit 2 remains correct while production acceptance incomplete. See original HOST_STAGING.md and HOST_ACCEPTANCE_MATRIX.md for all 107 live cases and 14 workflow recipes. UI tests exercise mock DOM and real loopback transport, not actual graphical browser/hardware. No actual model or account tested. Production remains blocked.
