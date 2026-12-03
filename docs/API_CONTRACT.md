# Aegis HK — Backend API Contract (single source of truth)

Base URL: `http://127.0.0.1:8000`
All endpoints under prefix `/api`. CORS enabled for `http://localhost:5173`.

## Enums

`Channel`: `web` | `telegram` | `whatsapp` | `sip`
`RiskLevel`: `low` | `medium` | `high`  (score 0-30 / 31-70 / 71-100)
`Typology`: `impersonation_support` | `guess_who` | `impersonation_officer` | `fake_platform_advisor` | `job_task` | `escort` | `loan_credit_card` | `investment` | `other`
`IOCType`: `fps_id` | `bank_account` | `crypto_wallet` | `domain` | `url` | `phone` | `email` | `telegram_id` | `whatsapp_id` | `app_download` | `social_handle`
`IocStatus`: `captured` | `verifying` | `verified` | `rejected`
`PersonaAgeBand`: `young` | `middle` | `elder`

## Data shapes

### Persona
```json
{
  "id": "p_chan_32",
  "name": "陳美琳",
  "age": 32,
  "occupation": "餐飲業",
  "age_band": "young",
  "register": "地道",
  "emotional_disposition": "hesitant_but_interested",
  "naivety_profile": "cautious_first_time_investor",
  "extractability_profile": ["crypto_wallet", "fake_platform_url", "minimum_deposit"],
  "response_style": {
    "sentence_length": "short",
    "uses_cantonese_particles": true,
    "code_switches_to_english": ["app", "account", "transfer", "deposit"],
    "emoji_usage": "never",
    "signature_phrases": ["我諗下先", "可唔可以講慢啲"]
  },
  "never_do": ["轉錢", "俾密碼", "俾驗證碼", "俾個人資料"],
  "safety_rails_verified": true
}
```

### Message
```json
{
  "id": "m_...",
  "session_id": "s_...",
  "role": "fraudster" | "persona" | "analyst",
  "channel": "web",
  "text": "...",
  "created_at": "2026-12-02T14:00:00Z",
  "extracted_iocs": ["ioc_..."],
  "latency_ms": 840
}
```

### Session
```json
{
  "id": "s_...",
  "channel": "web",
  "persona_id": "p_chan_32",
  "persona_name": "陳美琳",
  "status": "active" | "closed" | "killed",
  "created_at": "...",
  "last_message_at": "...",
  "message_count": 12,
  "risk_score": 78,
  "risk_level": "high",
  "typology": "investment",
  "iocs_found": 5,
  "verified_iocs": 2,
  "summary": "…"
}
```

### IOC
```json
{
  "id": "ioc_...",
  "type": "crypto_wallet",
  "value": "TXYZabc...",
  "normalized_value": "txyzabc...",
  "label": "USDT TRC20 收款地址",
  "first_seen_at": "...",
  "last_seen_at": "...",
  "status": "verified",
  "confidence": 0.94,
  "session_id": "s_...",
  "message_id": "m_...",
  "evidence_span": "…verbatim quote…",
  "evidence_message_id": "m_...",
  "sources": ["bot_capture", "url_reputation"],
  "source": "url_reputation",
  "observed_at": "2026-12-03T01:20:00Z",
  "query_time": "2026-12-03T01:22:10Z",
  "data_scope": "public_reputation",
  "entity_id": "e_...",
  "campaign_id": "cmp_...",
  "sha256": "…"
}
```

**Provenance.** Every indicator records where it came from and under what scope it
was obtained, so a reader can tell what it may and may not be used to conclude.

| Field | Meaning |
|---|---|
| `source` | The latest supporting source: `bot_capture`, `url_reputation`, `operator_confirmation`, `bank_confirmation`, `exchange_confirmation`. |
| `observed_at` | When the indicator was observed in the wild — unchanged by later verification. |
| `query_time` | When the latest supporting query ran. |
| `data_scope` | The authorised scope of that source: `decoy_conversation`, `public_reputation`, `operator_supplied`, `authorised_partner`. |

An indicator captured from a decoy conversation is evidence that *a fraudster
used this value*; it is not, on its own, proof of who the fraudster was.

### Entity (L2 node of the graph)
```json
{
  "id": "e_...",
  "type": "phone" | "domain" | "crypto_wallet" | "bank_account" | "fps_id" | "telegram_id" | "whatsapp_id" | "app" | "email",
  "value": "…",
  "label": "…",
  "aliases": ["…"],
  "confidence": 0.9,
  "first_seen_at": "...",
  "last_seen_at": "...",
  "campaign_ids": ["cmp_..."],
  "ioc_ids": ["ioc_..."],
  "threat_level": "high",
  "sources": ["bot_capture", "operator_confirmation"]
}
```

### Campaign (L3 dossier)
```json
{
  "id": "cmp_...",
  "name": "假投資平台「環球Crypto」客服",
  "typology": "investment",
  "status": "active" | "monitoring" | "closed",
  "threat_level": "high",
  "created_at": "...",
  "updated_at": "...",
  "session_ids": ["s_..."],
  "entity_ids": ["e_..."],
  "ioc_ids": ["ioc_..."],
  "script_summary": "…",
  "funnel_topology": "…",
  "geography": "…",
  "victim_profile": "…",
  "analyst_signoff": false,
  "analyst_signoff_by": null,
  "time_burned_minutes": 14.5,
  "sha256": "…"
}
```

### Evidence record (hash-chained)
```json
{
  "id": "ev_...",
  "seq": 42,
  "event_type": "message_captured" | "ioc_extracted" | "ioc_verified" | "dossier_created" | "kill_switch" | "llm_unavailable",
  "entity_ref_type": "session" | "ioc" | "campaign" | "message",
  "entity_ref_id": "…",
  "payload": { },
  "previous_hash": "…",
  "hash": "…",
  "created_at": "..."
}
```

An `llm_unavailable` record is written whenever a persona reply had to fall back to
the deterministic Cantonese template. Its payload is
`{ "session_id": "s_...", "error": "<ExceptionType>: <detail>", "fallback": "deterministic_cantonese" }`,
so a silent degradation is always traceable in the evidence chain.

### Risk assessment
```json
{
  "score": 78,
  "level": "high",
  "components": { "text_risk": 70, "behavior_risk": 90, "url_risk": 80, "history_risk": 60 },
  "typology": "investment",
  "typology_confidence": 0.82,
  "typology_multi_label": ["investment", "impersonation_officer"],
  "rule_hits": [ { "rule": "urgent_transfer", "evidence": "…" } ],
  "llm_summary": "…",
  "llm_model": "qwen3:8b",
  "explanation": "…",
  "recommendation": "…",
  "model_version": "…",
  "created_at": "…"
}
```

## Endpoints

### Health / meta
- `GET /api/health` → `{ "status": "ok", "llm": {...}, "db": "ok", "version": "1.0.0" }`
  The `llm` block is `{ "backend": "ollama" | "openai", "model": "…", "available": bool, "error": string|null, "url": "…" }`.
  It always reflects the backend that is actually serving replies, so it can never
  contradict the running system.
- `GET /api/meta` → `{ "typologies": [...], "channels": [...], "ioc_types": [...], "persona_count": 15 }`

### Personas
- `GET /api/personas` → `Persona[]`
- `GET /api/personas/{id}` → `Persona`

### Channels / chat
- `POST /api/chat/web` body `{ "session_id": "s_..." | null, "text": "…", "persona_id": "p_..." | null }`
  → `{ "session": Session, "reply": Message, "inbound": Message, "assessment": RiskAssessment, "new_iocs": IOC[], "alerts": Alert[] }`
  (`inbound` is the fraudster's message as stored; the extracted IOCs reference it by `message_id`, so a client must render the fraudster turn with this id for the inline IOC badges to attach.)
  The persona reply and the model's fraud analysis are produced concurrently, so a
  turn takes roughly one model round-trip rather than two. The rule engine remains
  authoritative for `score`, `level` and `components`; the model refines the
  typology label, the summary and the written explanation, and the explanation is
  rebased onto the rule score so the prose and the number cannot disagree.
  A client must allow a long timeout here (the console uses 120s): a cold model
  on a remote backend can take 60–90s.
- `POST /api/webhooks/telegram` body = Telegram update object → `{ "ok": true, "reply_text": "…" }`
- `POST /api/webhooks/whatsapp` body = WhatsApp Cloud API payload → `{ "ok": true, "reply_text": "…" }`
- `GET /api/sessions` → `Session[]`
- `GET /api/sessions/{id}` → `{ "session": Session, "messages": Message[], "assessment": RiskAssessment|null, "iocs": IOC[], "alerts": Alert[], "campaign": Campaign|null, "evidence": Evidence[] }`
- `POST /api/sessions/{id}/kill` → `{ "ok": true, "session": Session }` (per-session human kill switch)
- `POST /api/kill/all` → `{ "ok": true, "killed": true, "scope": "global", "active_sessions_silenced": N }` (global kill switch — silences every decoy at once; sessions and evidence are preserved)
- `POST /api/kill/all/release` → `{ "ok": true, "killed": false, "scope": "global" }` (release the global kill switch)

### Detection engine (user-facing scan of pasted scam content)
- `POST /api/detect` body `{ "text": "…", "source": "sms" | "call" | "email" | "url", "phone": null }`
  → `{ "assessment": RiskAssessment, "iocs": IOC[] }`
- `GET /api/detect/rules` → rule catalogue

### Intelligence
- `GET /api/iocs?status=&type=&campaign_id=` → `IOC[]`
- `POST /api/iocs/{id}/verify` body `{ "source": "url_reputation" | "operator_confirmation" | "bank_confirmation" | "exchange_confirmation" }`
  → `{ "ioc": IOC, "promoted": bool, "alert": Alert|null }`
- `GET /api/entities` → `Entity[]`
- `GET /api/entities/graph` → `{ "nodes": [...], "edges": [...] }` — nodes typed for D3/force layout
- `GET /api/campaigns` → `Campaign[]`
- `GET /api/campaigns/{id}` → `{ "campaign": Campaign, "entities": Entity[], "iocs": IOC[], "sessions": Session[], "evidence": Evidence[] }`
- `POST /api/campaigns/{id}/signoff` body `{ "analyst": "…" }` → `{ "campaign": Campaign }`
- `GET /api/alerts` → `Alert[]` (L1 real-time)
- `GET /api/evidence` → `Evidence[]` (hash chain, newest first)
- `GET /api/evidence/verify` → `{ "valid": bool, "broken_at": "ev_..." | null, "checked": 42 }`

### Dashboard
- `GET /api/dashboard/stats` →
```json
{
  "total_sessions": 42, "active_sessions": 6, "total_iocs": 118,
  "verified_iocs": 31, "total_entities": 57, "active_campaigns": 4,
  "time_burned_minutes": 512.4, "avg_response_latency_ms": 780,
  "risk_distribution": { "low": 12, "medium": 9, "high": 21 },
  "typology_distribution": { "investment": 14, "guess_who": 6 },
  "ioc_type_distribution": { "crypto_wallet": 30, "domain": 25 },
  "timeline": [ { "date": "2026-12-01", "sessions": 4, "iocs": 11 } ]
}
```

### Simulated demo
- `POST /api/demo/seed` body `{ "reset": true }` → `{ "sessions": 12, "iocs": 51, "verified_iocs": 39, "entities": 45, "campaigns": 7, "evidence": 60, "alerts": 61, "messages": 120 }`
- `POST /api/demo/play` body `{ "session_id": "s_...", "turns": 3 }` → drives a scripted fraud conversation end to end, returns full session state

## Error format
All errors: `{ "error": { "code": "not_found", "message": "…" } }` with proper HTTP status.

## Conventions
- All timestamps UTC ISO-8601 with `Z`.
- IDs prefixed by type: `s_`, `m_`, `ioc_`, `e_`, `cmp_`, `ev_`, `al_`, `p_`.
- Pydantic v2 models.
- No inline imports in function bodies (repo rule).
