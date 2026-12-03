# Aegis HK

[![CI](https://github.com/clarkwei-101/aegis-hk/actions/workflows/ci.yml/badge.svg)](https://github.com/clarkwei-101/aegis-hk/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**AI-native deception disruption for Hong Kong** — a decoy-persona engine that actively engages fraudsters on their own channels, extracts their operational payload (mule accounts, FPS identifiers, crypto wallets, live phishing domains), and delivers it as verifiable, tamper-evident intelligence to the Police's Anti-Deception Coordination Centre, telecom operators and banks.

This repository is the **CCMF MVP**: a working, self-contained, offline-capable demonstration of the core loop.

---

## What actually runs here

| Module | Path | What it does |
|---|---|---|
| Persona engine | `backend/app/personas/` | 15 parameterised Cantonese decoy personas (6 aged 55+), 63 HK fraud scenarios with escalation trees, 29 IOC extractor specs, safety rails, human kill switch |
| Detection engine | `backend/app/detect/` | 46-rule engine, text preprocessing + PII masking, entity extraction, model-agnostic LLM analysis, fusion scorer `R = 0.30S + 0.30B + 0.20U + 0.20H` |
| Intelligence layer | `backend/app/intel/` | Entity resolution & L2 graph, L3 campaign dossiers, L1 real-time alerts, SHA-256 hash-chained evidence store |
| Channel layer | `backend/app/channels/` | Web chat (Mode 1/2), Telegram + WhatsApp Cloud API webhooks (Mode 1), shared orchestration core |
| Dashboard | `frontend/` | React + Vite intelligence console: live chat, entity graph, campaign dossiers, IOC vault, evidence-chain viewer |

---

## Quick start

### Prerequisites
- Python 3.12+
- Node 18+
- [Ollama](https://ollama.com) with `qwen3:8b` pulled (`ollama pull qwen3:8b`)
  — or any OpenAI-compatible server (see **LLM backends** below)

### One command

```bash
./scripts/start.sh
```

This starts the API on `http://127.0.0.1:8000` and the dashboard on `http://localhost:5173`,
then seeds demo data automatically.

If either port is already taken the script moves to the next free one and tells you
which it chose — override with `AEGIS_PORT` and `AEGIS_WEB_PORT` if you need specific
ports.

### Manual

```bash
# Backend
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # optional
uvicorn app.main:app --reload --port 8000

# Frontend (second terminal)
cd frontend
npm install
npm run dev
```

### Demo data

```bash
curl -X POST http://127.0.0.1:8000/api/demo/seed -H 'Content-Type: application/json' -d '{"reset": true}'
```

Seeding creates 12 conversations, 51 IOCs, 45 entities, 7 campaign dossiers and a
60-record evidence chain. A share of the IOCs are corroborated by a second
independent source so the triple-source promotion rule is visible in the console
rather than every indicator sitting in `captured` forever.

---

## LLM backends

The reasoning layer is model-agnostic and selected by environment variable, so the
same build runs entirely local or against a remote OpenAI-compatible server.

| Backend | `AEGIS_LLM_BACKEND` | Default URL | Default model |
|---|---|---|---|
| Ollama (local) | `ollama` | `http://127.0.0.1:11434` | `qwen3:8b` |
| OpenAI-compatible | `openai` | `http://127.0.0.1:8000` | `deepseek-v4-flash` |

Switch to the DGX Spark DeepSeek server:

```bash
export AEGIS_LLM_BACKEND=openai
export AEGIS_LLM_URL=http://192.168.1.193:8000
export AEGIS_LLM_MODEL=deepseek-v4-flash
```

`AEGIS_LLM_URL` and `AEGIS_LLM_MODEL` override the defaults for whichever backend
is selected; the older `AEGIS_OLLAMA_URL` / `AEGIS_OLLAMA_MODEL` names still work
for the Ollama backend, and `AEGIS_OPENAI_URL` / `AEGIS_OPENAI_MODEL` for the
OpenAI-compatible one. `GET /api/health` reports the active backend, the model and
whether it is reachable — it always reflects the backend that is actually serving
replies, so the probe can never contradict the running system.

`AEGIS_LLM_TIMEOUT` defaults to **90 seconds**. The first request after a cold
start has to load the model into memory, which routinely takes 30–60s on Apple
Silicon; a short timeout makes the demo silently fall back to canned replies.

**Reasoning models are handled.** `qwen3:8b` is a thinking model — left on its
default, it spends the entire token budget on its reasoning trace and returns an
empty answer. The adapter therefore sends `think: false` unless you opt in with
`AEGIS_LLM_THINKING=1`, and falls back to the reasoning trace if a model still
answers only inside it.

**One model call per turn, not two.** The persona's reply and the fraud analyst's
assessment are produced **concurrently**, because they are independent. Running
them one after the other doubled the latency of every message (65–70s per turn
against the DGX Spark; now ~35s). The rule engine stays authoritative for the
score and its components — the model refines the typology label, the summary and
the written explanation, and the explanation is rebased onto the rule score so
the prose and the number can never disagree.

**Degradation is visible, never silent.** If the model cannot be reached, the
persona answers from a deterministic Cantonese fallback so the demo keeps
running, the reply is flagged `llm_ok: false`, the risk gauge shows **分析中**
instead of a misleading `0 / 低風險`, and the reason is written to the evidence
chain as an `llm_unavailable` record.

---

## Detection

The rule catalogue holds **46 patterns** across four dimensions — `behavior`
(what the sender asks the victim to do), `linguistic` (how the message is
written), `url` (properties of links and domains) and `history` (matches against
known-bad indicators). Each pattern carries a severity from 1 to 5, and the
fusion scorer applies diminishing returns, so many weak signals cannot by
themselves manufacture a high-risk verdict.

Hong Kong fraud material arrives in Traditional Chinese, Simplified Chinese,
English and code-mixed Cantonese, so every pattern is matched against both the
original text and its Simplified variant.

The catalogue covers the local specifics that a generic scam filter misses —
among them **轉數快 / FPS** collection (Hong Kong's instant payment system),
加密貨幣收款, 八達通, 假冒銀行／警方／政府, 魚餌關鍵詞, and the Telegram /
WhatsApp channel-migration move. Ordinary Cantonese is deliberately *not* a
signal: 「今日天氣好好」 and 「打電話畀我」 must score zero, and the accuracy
suite asserts that they do.

---

## Safety controls

The decoy personas engage real criminals, so the outbound path is fenced off:

- **Outbound safety rails** — 13 regex rails block any persona reply that would
  disclose a HKID, bank account, FPS identifier, one-time password, card number,
  crypto wallet, phone number, email address, or claim to be a real bank or
  government officer. A blocked reply is replaced with a neutral in-character
  refusal, so nothing leaks.
- **Per-session kill switch** — `POST /api/sessions/{id}/kill` silences one decoy.
- **Global kill switch** — `POST /api/kill/all` silences every decoy at once while
  keeping the sessions and the collected evidence. Release it with
  `POST /api/kill/all/release`. The console exposes both under **系統設定**.
- **Evidence chain** — every record is SHA-256 hash-chained, so any edit breaks the
  chain and `GET /api/evidence/verify` reports the position of the break.
- **No misleading readouts** — while a turn is being scored the risk gauge shows
  **分析中**, never a confident `0 / 低風險`; the score only appears once the
  assessment is real.

---

## Verification

Four suites cover the stack. Run them against a live instance.

```bash
# 1. Detection accuracy — 10 scam + 7 benign samples, discriminated correctly
cd backend && .venv/bin/python tests/test_detection_accuracy.py

# 2. Safety rails — 18 disclosure attempts blocked, 6 ordinary replies allowed
cd backend && .venv/bin/python tests/test_safety_rails.py

# 3. End-to-end API — 120 assertions across every endpoint, incl. tamper detection + IOC provenance
cd backend && .venv/bin/python tests/test_end_to_end.py

# 4. Browser behaviour — 8 Playwright checks (rendering, persistence, navigation, IOC badges)
cd frontend && npm install && npx playwright install chromium
cd frontend && npx playwright test
```

The browser suite asserts the things that only break in a real browser: every
route renders with no console errors, no failed requests and no dead links, the
dashboard shows live numbers rather than empty placeholders, a live chat
transcript survives a page reload, and the IOCs extracted from a scammer's
message render inline on that message.

---

## The 6-minute demo script

1. **Dashboard** (`/`) — stats, risk distribution, live L1 alert feed.
2. **Live Chat** (`/chat`) — pick persona **陳美琳** (32, 餐飲業), then click a scam opener:
   - 「你好，我係環球投資嘅顧問，我哋平台每月穩賺 12% 保本，想問下你有冇興趣了解？」
   - The persona replies in idiomatic written Cantonese, hesitant but interested.
   - Over 4–5 turns she steers toward the natural probe: 「你個 app 係邊個公司做㗎？我想睇下個地址同入金方法」
   - The fraudster discloses the fake platform domain and the USDT TRC20 wallet.
   - **IOC chips light up inline; the L1 alert fires; the entity graph gains two new nodes.**
3. **Intelligence** (`/intel`) — the graph now shows the campaign node linked to the domain, the wallet, the phone and the Telegram handle.
4. **Campaign dossier** (`/campaigns`) — full L3 dossier: script summary, funnel topology, evidence chain, analyst sign-off.
5. **Evidence** (`/evidence`) — the SHA-256 chain, verified live.
6. **IOC Vault** (`/iocs`) — promote an IOC to `verified` using the triple-source rule (bot capture + independent reputation check + counterparty confirmation).

---

## Architecture

```
fraudster ──▶ channel adapter ──▶ ConversationService
 (web/tg/wa)                        │
                                    ├─▶ persona engine ──▶ LLM (Ollama qwen3:8b)
                                    │      │  fallback: deterministic Cantonese reply
                                    │      └─▶ SafetyGuard ──▶ outbound text
                                    ├─▶ extractor sweep ──▶ IOC + evidence
                                    ├─▶ rule engine ──▶ risk score ──▶ typology
                                    ├─▶ EntityResolver ──▶ L2 graph
                                    └─▶ CampaignService ──▶ L3 dossier + L1 alerts
```

Every meaningful state change appends a **hash-chained evidence record**
(`hash = sha256(prev_hash ‖ canonical_json(payload) ‖ seq ‖ ts)`), so a dossier handed to the
Police is demonstrably unaltered. `GET /api/evidence/verify` recomputes the whole chain.

---

## Safety rails (non-negotiable)

1. Decoys never transmit money, never send a real credential, never accept an OTP.
2. Decoys never impersonate a real identifiable person or institution.
3. Decoys never hack back, trace, or retaliate — they observe and report.
4. Every engagement is fully logged and access-controlled; a human kill switch halts any session instantly.

---

## API reference

See [`docs/API_CONTRACT.md`](docs/API_CONTRACT.md) — every endpoint, payload and response shape.

---

## Roadmap (post-CCMF)

- Cantonese elder-speech adaptation profile (targets the 44.4% of losses carried by the 55+ cohort)
- Voice-authenticity scoring for incoming calls
- Cross-lingual persona transfer (Cantonese ↔ Mandarin ↔ English)
- Federated learning so carriers can train on our signals without sharing raw data
- FRONTIER+-compatible IOC exchange format

---

*Aegis HK — Hong Kong deception intelligence. Built for Cyberport CCMF.*
