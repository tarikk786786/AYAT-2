# AYAT API & Provider Registry (Secret-Free)

Last live read-only metadata probe: **2026-12-29** (GET `/models`, `/whoami-v2`, `/user` only — zero inference spend, zero secrets stored).

> **Security notice:** Never store API keys, tokens, or credentials in Git, docs, logs, or frontend code. Configure keys strictly via environment variables, gitignored `.env`, or the native **AYAT Hub → Connections** UI.

## Provider Matrix

| Provider | Official Endpoint | Status | Pricing / Policy | Integration Location | Verified Model(s) / Probe (2026-12-29) | Capabilities |
|---|---|---|---|---|---|---|
| **OpenRouter** (`openrouter`) | `https://openrouter.ai/api/v1` | **Selected (Zero-Cost Primary)** | `model_cost_policy.py` enforces `max_price: 0`, `allow_fallbacks: false` | `core/multi_brain.py`, `core/model_cost_policy.py` | Both keys HTTP `200` (`491`/`460` models, `14` `:free`); `default_model`: `openrouter/free`, `vision_model`: `nvidia/nemotron-3.5-super-vl:free` | Vision, coding, reasoning, automation |
| **Google Gemini & Live** (`gemini`) | `https://generativelanguage.googleapis.com/v1beta` | **Selected (Owner-Attested Free)** | Requires `AYAT_GEMINI_FREE_KEY_SHA256` attestation | `core/gemini.py`, `core/multi_brain.py`, `core/model_cost_policy.py` | 3 of 4 keys HTTP `200` (`50` models; `gemini-3.5-flash` live); 1 key HTTP `401` | Voice (Live), vision, reasoning, coding, automation |
| **NVIDIA NIM** (`nvidia`) | `https://integrate.api.nvidia.com/v1` | **Gated by Cost Policy** | Free dev credits; blocked by `allows_generation()` until zero-cost verified | `core/multi_brain.py` | HTTP `200` (`33` models); stale default updated to `nvidia/nemotron-3.5-super-vl-120b-a12b` | Vision, coding, reasoning |
| **Hugging Face Router** (`huggingface`) | `https://router.huggingface.co/v1` | **Gated by Cost Policy** | Free tier / limited; blocked until zero-cost verified | `core/multi_brain.py` | `whoami-v2` HTTP `200`, router HTTP `200` (`109` models; `Qwen/Qwen2.5-72B-Instruct` live) | Coding, reasoning |
| **DeepSeek** (`deepseek`) | `https://api.deepseek.com/v1` | **Optional (Paid Opt-In)** | Paid (`free_or_local: false`) | `core/multi_brain.py` | HTTP `200` (`2` models: `deepseek-flash`, `deepseek-v4-pro`); stale default updated to `deepseek-v4-pro` | Coding, reasoning (never auto-selected) |
| **AI/ML API** (`aimlapi`) | `https://api.aimlapi.com/v1` | **Optional (Paid Opt-In)** | Paid / limited (`free_or_local: false`) | `core/multi_brain.py` | HTTP `200` (`1514` models; legacy `gpt-4o-mini` removed) | Multi-model aggregator (never auto-selected) |
| **Groq** (`groq`) | `https://api.groq.com/openai/v1` | **Key Invalid (Replace)** | Free tier (rate-limited) | `core/multi_brain.py` | HTTP `401` — supplied key rejected/revoked | Fast inference, coding, reasoning |
| **Sarvam AI** (`sarvam`) | `https://api.sarvam.ai` | **Optional (Not Configured)** | Paid / billing-gated | `core/multi_brain.py` | Key empty; `sarvam_tts` blocked unless billing verified | Hindi/Hinglish STT (`saarika:v2`) & TTS (`bulbul:v2`) |
| **OmniRoute** (`omniroute`) | `http://127.0.0.1:20128/v1` | **Optional (Loopback Opt-In)** | Local router | `core/multi_brain.py` | Not running by default | Explicit loopback multi-provider routing |
| **Ollama** (`ollama`) | `http://127.0.0.1:11434/v1` | **Not Required** | Local open-source | `core/multi_brain.py` | Excluded from default chains (explicit `offline` only) | Offline fallback if user explicitly installs |
| **GitHub API** | `https://api.github.com` | **Tooling Only (Not LLM)** | Free / PAT | `core/api_hub.py` | 4 PATs HTTP `200` (3 classic full-admin, 1 fine-grained) — **rotate immediately** | Repo management / public API discovery |
| **Vercel API** | `https://api.vercel.com/v2` | **Not Needed for Desktop** | Free / Pro | Not integrated | HTTP `200` — **rotate if exposed** | Web deployment only |
| **Unlabeled keys (3)** | Unknown | **Held (Do Not Probe)** | Unknown | Not integrated | Never sent to guessed hosts | Owner must identify provider or revoke |

## Routing & Security Guarantees
- **Single authoritative router:** `core/multi_brain.py` (`chat_with_fallback`, `select_provider_chain`).
- **Strict zero-cost admission:** `core/model_cost_policy.py` admits only `openrouter/free` and `:free` OpenRouter models at `https://openrouter.ai/api/v1` with `max_price: 0`, plus owner-attested Gemini keys via `AYAT_GEMINI_FREE_KEY_SHA256`.
- **Bounded multi-key failover:** `chat_with_fallback` tries up to `3` distinct configured keys per provider on HTTP `401`/`403`/`429` before cooling down or advancing to the next provider.
- **No Ollama requirement:** `ollama` is excluded from default task chains (`fast`, `coding`, `reasoning`, `vision`, `automation`).
- **Secret redaction & guards:** `core/api_key_health.py`, `core/legacy_migration.py`, and `memory/memory_manager.py` redact/block `AQ.` (Google AI Studio auth keys), `AIza`, `sk-`, `nvapi-`, `gsk_`, `hf_`, `vcp_`, `gh[pousr]_`, `github_pat_`, and `Bearer` headers.
- **Protected brain digests:** `config/brain_hashes.json` (12 protected modules) is untouched by provider registry updates.
