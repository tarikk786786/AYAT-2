# AYAT adversarial QA — 2027-01-01

Canonical repository: `tarikk786786/AYAT-2`, main, based on `d28c1f7`.
Scope: disposable credential-free Linux source fixture; existing native Qt/Windows controller; mock only remote services, not numeric/parser/dispatch logic. No actual provider credentials or effects.

## Risk-based matrix

| Priority | Domain | Tests and acceptance criterion |
|---|---|---|
| P0 | Authorization and emergency stop | Direct Suite dispatch refuses stopped state, effects require existing approval, callback checks current stop and connector configuration, malformed MCP arguments never prompt or execute. |
| P0 | Credential and prompt-injection boundaries | External data is bounded before wrapping, closing marker escaped, raw exceptions and confidential MCP command/env withheld, source failure remains failure. Empty plugin response cannot be success. |
| P1 | Data correctness and availability | Nonfinite/overflow, Unicode, missing fields, duplicate headers, CSV size/row/cell bounds, JSON depth/size and numeric limits; reject unrepresentable results and preserve real status. |
| P1 | Integration, API and UI | Full deterministic main/legacy/provider gates, actual local MCP fixture, real Qt navigation and retry, existing pairing replay and storage/recovery suites; Windows/Chromium gates remain separate. |
| P2 | Resource and resilience | Bounded analytics input, seeded hardware/resource policy tests, local fixture measurements; installed/physical endurance, keyboard/assistive technology, throttled-network and actual hardware benchmarks pending. |
| P3 | Cosmetic polish | Theme consistency and optional animation enhancements after functional, accessibility, safety and hardware gates; no new runtime framework required. |

## Reproductions and fixes

All inputs below are synthetic. No external network is needed.

| Severity | Reproduction before change | Root cause | Fix / regression |
|---|---|---|---|
| High | Return a catalogue response with `ok=false` and empty results, then call the Suite book-discovery action. Return a long public social result containing an untrusted closing marker. | Adapter flattened source status into a list; truncation could remove the outer boundary. | Explicit status-preserving bounded preview, sanitize duplicate wrapping, wrap after truncation; parameterized tests for 15 external tool actions. Prompt markers are defense in depth, not authorization. |
| High | Invoke Suite directly with emergency stop active, or schedule MCP confirmation and change the target server configuration/stop before approval. | Suite relied on outer dispatch admission; malformed third MCP argument was silently replaced with an empty object. | Explicit Suite admission/recheck, object-only argument parsing and current configuration/stop check before callback; direct stop and callback regressions. |
| High | Make MCP listing return a command with a synthetic credential or provider exception containing one. | Model-facing registry listing returned full server configuration; generic error handler returned arbitrary exception text. | Allowlist listing metadata; redact known secret keys, omit raw source errors, report exception category only. |
| Medium | Plugin returns None/empty/non-string or raises after an effect may have started. | Registry used implicit “Done.” for no response; echoed raw exception and traceback. | Explicit unverified outcome, no raw exception body; tests for seven result/exception cases. |
| High | Analyze CSV containing NaN/Infinity or a very large input; analyze a series whose forecast overflows. | Unbounded read/materialization and nonfinite NumPy arithmetic could yield invalid JSON or exhaust memory. | Bounded file/row/column/cell/series sizes, finite checks, magnitude scaling, streaming row accumulation, safe failure on unrepresentable output. |
| Medium | Validate JSON input with 2,000 nesting levels or non-standard numeric constants. | Standard decoder accepts certain non-finite constants and depth depends on interpreter limits. | Explicit lexical depth cap outside quoted strings, strict finite parse, bounded input. |

## Tool selection

- Used pytest, coverage, standard-library AST parsing, Ruff critical rules and extended SAST, pip check, existing native Qt fixture tests and Node interoperability. Reviewed the authorized ECC GitHub security-review guidance (`affaan-m/ECC:skills/security-review/SKILL.md`) as development reference; no external toolkit installed, executed or merged.
- Semgrep, Trivy, TruffleHog, k6, Bandit, pip-audit, mypy and Hypothesis were not installed. Playwright Python package was present but its bundled browsers and the system Chromium target executable were absent. Hosted Windows workflow is the required real browser test route; do not weaken browser security to bypass missing binaries.
- Extended SAST reported 7 review findings: 5 SHA1/MD5-style non-security cache/fingerprint uses (S324) and 2 shell-launch patterns (S602: dev-agent VS Code launch, Windows dashboard firewall batch). The latter need targeted Windows behavior and security review; not claimed safe, but no verified exploit was demonstrated in this run. No dependency CVE scanner or complete secret-history audit was available. `pip check` verifies installed dependency consistency only.

## Eight-layer personal assistant acceptance

| Layer | Actual source/fixture evidence | Unverified acceptance |
|---|---|---|
| Real-time voice | `main.py`, `providers/audio.py`, `core/tts.py`, EchoGuard, STT queue/revocation, TTS cancellation and multilingual text fixture suites. Synthetic echo classifier: 500 calls, median 3.64 ms, p95 7.29 ms, 0 self-trigger classifications for the selected identical synthetic signal; stop signal call 2.67 ms. | Physical audio flow, accent/entity STT accuracy, natural female Hindi/Urdu/Hinglish voice, actual end-of-speech-to-first-audio latency targets (typical <1 s, p95 <2 s), varied real-room echo/noise. |
| Brain/MCP | Existing authoritative controller, local MCP round-trip, provider fallback/cost and task effect tests; newly verified status and schema boundaries. | Model-specific tool choice/hallucination rate on held-out prompts and real provider latency/limits. |
| Memory | SQLite/FTS, protected memory and settings, recovery and idempotency fixtures. | Long multi-turn natural recall, contradiction resolution and deletion across installed backup lifecycle. |
| UI/avatar | 18 Qt sections on compact and large fixture viewports, actual retry controls, existing state and worker tests. | Hosted installed Windows UI, real mobile browser, screen reader/keyboard completeness and measured rendering/GPU stability. |
| Safety | Existing authorization tests, new untrusted content and plugin effect-status tests, security doctor and extended Ruff. | Independent pentest, dependency CVE and complete source-history secret scan; shell-launch review. |
| Performance | 32 calls to real analytics with 10,000 values each, four concurrent workers, 0.635 s total, 2.78 MiB peak Python-traced allocations; all 32 returned correct counts. Resource fixture matrix. | Whole-runtime memory-leak and endurance tests, physical baseline/high-end Windows latency. |
| Observability | Typed generic failures, unverified outcomes, existing structured diagnostics and candidate audit receipts. | Complete privacy-preserving per-turn STT/LLM TTFT/TTS/token/tool tracing and production SRE alert thresholds. |
| Build/config | AST parse 312 tracked Python files before the voice addition; critical Ruff, pip check, protected brain verification, deterministic source coverage. | Windows EXE candidate packaging, installed cold-start and first-run voice test. |

The local voice doctor is BLOCKED: zero input/output devices, missing PortAudio; EdgeTTS/decoder dependency detected but synthesis and audio flow not tested. These measurements are component fixtures, not full voice E2E. Do not claim zero hallucinations, zero leaks or latency targets from this evidence. DeepEval, Promptfoo, Langfuse/Phoenix, Pipecat or LiveKit Agents evaluation harnesses are candidates for future isolated, free-only evaluation, not installed runtime dependencies.

## Voice test-first red/green

- **High — invalid rate metadata:** `audio.resample(b"\\x01\\x00"*20, 0, 16000)` raised division-by-zero; a synthetic trillion-Hz destination could request a huge allocation. The initial red run was interrupted before it could attempt that allocation to completion. The final red test uses an allocation guard that fails if invalid metadata reaches NumPy's allocation path. Reject non-integral, non-finite, boolean, or out-of-range rates before division/allocation; normal 1–192 kHz integral device rates remain compatible.
- **High — invalid samples:** `audio.to_pcm16([0.5, NaN, +Infinity, -Infinity])` produced invalid casts or loud clipped values. Replace nonfinite samples with silence before clipping; ordinary finite clipping is unchanged.
- **Medium — broken transport frames:** odd-byte PCM at equal input/output rates was passed through; malformed channel counts and partial 32-bit sample payloads caused invalid output or exceptions. Align to complete samples, reject invalid channel counts, trim partial 32-bit payload, reject invalid playback chunk size/rate. Same-rate valid bytes retain zero-copy behavior.
- **Medium — test isolation:** the standalone shared-client reuse test inherited the executor's SOCKS proxy and failed due to the optional socksio dependency. Isolate only the offline test's proxy environment and close its actual test-created pooled client, preserving production proxy/TLS behavior.
- Reproduced 12 failures in the bounded 14-case PCM red test, then all 14 passed after repair. The combined voice-focused regression run passed 53 tests and 10 subtests, including voice interruption, STT queue, TTS cancellation and language normalization. No real microphone/audio synthesis was performed.

## Final deterministic gate for this source change

- Main pytest: **1,229 passed**, 312 subtests, 6 explicit specialized skips; no failures.
- Legacy: 54 passed, four live checks deselected. Provider: 101 passed.
- 18/18 native section navigation and forced-retry fixtures; 14 fully passing selected section groups, four partial.
- Combined scope 57.10% statement / 43.73% branch; repository-wide 56.28% statement / 44.03% branch. 20,222 unexecuted statements, 8,172 unexecuted branches, zero exclusions.
- Critical static check passed; broad default Ruff rules on changed files reported 30 style, typing, exception-handler and unused-import findings. These are additional quality debt, not all security defects. Dependency consistency passed; CVE and full history scans remain unavailable.
- Skips: archived exact Rev30 Node recovery/device modules, staged Whisper executable/diagnostic WAV, staged Rev30 runtime, real Win32 monitor geometry, real Windows DPAPI/known folders. No fake replacement or coverage exclusion. Windows pipeline must independently pass on the final commit.

## Follow-up: remote access privilege boundaries and hosted-test reliability

| Severity | Reproduction before fix | Root cause | Repair |
|---|---|---|---|
| High | Open Remote Control when the Windows rule inspection reports a block. | A generated elevated batch could delete owner/admin block rules and add broad port/program allow rules. Other OS paths could attempt privileged firewall changes as well. | Remote setup is entirely read-only. No batch generation, shell execution, elevation, firewall mutation or network-profile change. Owner/admin manages any needed network policy explicitly; trusted HTTPS remains required. |
| High | Launch a development project whose directory contains command metacharacters. | VS Code launch used shell=True and Windows .cmd wrappers, with a fixed sleep and optimistic success. | Direct executable argument vector, reject Windows command wrappers, preserve literal project path, refuse missing editor or stopped state, report launch requested rather than window verified. |
| Medium | Windows firewall query returns nonzero, unrecognized output, a disabled block, or a block for an unrelated executable. | Diagnostic could treat a failed query as successful clearance and parser depended on field order. | Status unknown on failed/unrecognized output; parse complete records, require enabled inbound matching blocks, preserve cache until refresh completes, cached-only Qt read. No diagnostic alone proves phone reachability. |
| Medium | Hosted Windows pytest remains in progress without a completed log/artifact. | Prior workflow lacked a test-step timeout and stall traceback. | Bounded Windows job/test step and Ubuntu coverage job; pytest faulthandler dumps thread stacks after 90 seconds per stalled test. This makes failures observable, not automatically resolved. |

The five initial focused red tests failed on the former implementation and passed after repair. The historical Rev32 frontend integrity test rejected the intended overlay edit in the first whole-suite run (1,240 passed, one failed, six skipped). The reviewed overlay digest is explicitly pinned in the test while preserving the original baseline and all unrelated hashes; only the reviewed `main.py` caller comment/error category is re-pinned in the brain inventory. Added actual Qt overlay verification of cached-only diagnostics and owner-managed wording. New regressions also check rule order, disabled/outbound/unrelated rules, unknown output, direct executable launch, wrapper denial and refresh behavior.

Both prior S602 shell-launch findings are eliminated from the extended Ruff selection. Five S324 non-security cache/fingerprint uses remain visible; no hash suppression or cache migration was introduced. Windows job API still reported pytest in progress and its log retrieval returned no available blob. Actual Windows firewall behavior, connected phone and executable build remain independent acceptance gates.

Final follow-up gate after the reviewed hash update: 1,243 passed, 312 subtests, six skipped, zero failures; 54 legacy passed/four live deselected; 101 provider passed. Repository-wide 56.79% statement and 44.47% branch coverage; scoped 57.66%/44.21%; zero executable exclusions. Previously unsafe mutation branches were removed, so increased coverage reflects both new execution and a smaller legitimate code inventory. The full 100% target is still open.
