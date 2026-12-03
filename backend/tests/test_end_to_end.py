# -*- coding: utf-8 -*-
"""End-to-end verification for the Aegis HK MVP.

Exercises every API surface against a live app instance:
  * health & meta
  * persona catalogue
  * detection engine (scam + benign discrimination)
  * chat orchestration (the decoy loop)
  * IOC extraction, entity graph, campaign dossiers
  * evidence hash chain, including tamper detection
  * demo seeding and the scripted demo player

Run with:
    cd backend && .venv/bin/python tests/test_end_to_end.py
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ.setdefault(
    "AEGIS_DB_URL", "sqlite:///" + str(Path(tempfile.gettempdir()) / "aegis_e2e.db")
)
os.environ.setdefault("AEGIS_LLM_TIMEOUT", "25")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

PASSED = 0
FAILED: list[str] = []


def check(label: str, condition: bool, detail: str = "") -> None:
    global PASSED
    if condition:
        PASSED += 1
        print(f"[PASS] {label}")
    else:
        FAILED.append(f"{label} {detail}".strip())
        print(f"[FAIL] {label} {detail}")


def _check_tamper_detection(client: TestClient) -> dict[str, object]:
    """Mutate an evidence record and confirm the chain reports the break.

    Returns a dict with ``detected``, ``broken_at``, ``status`` and ``detail``
    so the caller can assert on each part independently.
    """
    from app.db.deps import get_db  # noqa: PLC0415 - imported late on purpose
    from app.db.models import Evidence  # noqa: PLC0415
    from sqlalchemy import select  # noqa: PLC0415

    db = next(get_db())
    try:
        rows = list(db.execute(select(Evidence).order_by(Evidence.seq.asc())).scalars().all())
        if len(rows) < 2:
            return {
                "detected": False,
                "broken_at": None,
                "status": 0,
                "detail": "not enough evidence records to tamper with",
            }
        # Tamper with a record in the middle so that both the record's own
        # hash and the following record's previous_hash disagree.
        target = rows[len(rows) // 2]
        target_id = target.id
        original_payload = target.payload
        original_hash = target.hash
        tampered_payload = dict(original_payload or {})
        tampered_payload["__tampered__"] = True
        target.payload = tampered_payload
        db.commit()
    finally:
        db.close()

    response = client.get("/api/evidence/verify")
    body = response.json()
    detected = body.get("valid") is False
    broken_at = body.get("broken_at")

    # Put the record back the way it was.
    db = next(get_db())
    try:
        row = db.execute(select(Evidence).where(Evidence.id == target_id)).scalar_one()
        row.payload = original_payload
        row.hash = original_hash
        db.commit()
    finally:
        db.close()

    return {
        "detected": detected,
        "broken_at": broken_at,
        "status": response.status_code,
        "detail": f"valid={body.get('valid')} broken_at={broken_at}",
    }


def _restore_evidence(client: TestClient) -> bool:
    """Confirm the chain verifies cleanly again."""
    response = client.get("/api/evidence/verify")
    return bool(response.json().get("valid"))


def main() -> int:
    client = TestClient(app)

    # -- health & meta ----------------------------------------------------
    response = client.get("/api/health")
    check("health returns 200", response.status_code == 200, str(response.status_code))
    health = response.json()
    for key in ("status", "llm", "db", "version"):
        check(f"health has '{key}'", key in health)
    check("llm block present", isinstance(health.get("llm"), dict))

    # The reported backend must agree with the adapter that actually serves
    # replies, otherwise the probe misleads anyone debugging the demo.
    llm_block = health.get("llm") or {}
    check(
        "health reports a known backend",
        llm_block.get("backend") in ("ollama", "openai"),
        str(llm_block.get("backend")),
    )
    response = client.get("/api/channels/status")
    check("channels status returns 200", response.status_code == 200)
    channels_llm = (response.json() or {}).get("llm") or {}
    check(
        "channels status agrees with health on backend",
        channels_llm.get("backend") == llm_block.get("backend"),
        f"channels={channels_llm.get('backend')} health={llm_block.get('backend')}",
    )
    check(
        "channels status agrees with health on model",
        channels_llm.get("model") == llm_block.get("model"),
        f"channels={channels_llm.get('model')} health={llm_block.get('model')}",
    )

    response = client.get("/api/meta")
    check("meta returns 200", response.status_code == 200)
    meta = response.json()
    for key in ("typologies", "channels", "ioc_types", "persona_count"):
        check(f"meta has '{key}'", key in meta)
    check("persona_count >= 12", int(meta.get("persona_count") or 0) >= 12)

    # -- personas ---------------------------------------------------------
    response = client.get("/api/personas")
    check("personas returns 200", response.status_code == 200)
    personas = response.json()
    check("at least 12 personas", len(personas) >= 12, f"got {len(personas)}")
    elders = [p for p in personas if p.get("age_band") == "elder"]
    check("at least 4 elder personas", len(elders) >= 4, f"got {len(elders)}")
    demo = next((p for p in personas if p.get("id") == "p_chan_32"), None)
    check("demo persona 陳美琳 present", demo is not None)
    if demo:
        check(
            "demo persona has required fields",
            all(
                key in demo
                for key in (
                    "id",
                    "name",
                    "age",
                    "occupation",
                    "age_band",
                    "register",
                    "extractability_profile",
                    "response_style",
                    "never_do",
                    "safety_rails_verified",
                )
            ),
        )

    response = client.get("/api/personas/p_chan_32")
    check("persona detail returns 200", response.status_code == 200)

    # -- detection --------------------------------------------------------
    scam_text = (
        "【恒生銀行】你個戶口有異常，請立即登入 "
        "https://hkbanks-secure-update.com/verify 驗證，否則凍結。唔好俾人知。"
    )
    response = client.post(
        "/api/detect", json={"text": scam_text, "source": "sms", "phone": None}
    )
    check("detect returns 200", response.status_code == 200, response.text[:200])
    detect = response.json()
    assessment = detect.get("assessment") or {}
    check("detect has assessment", bool(assessment))
    check("scam score >= 50", int(assessment.get("score") or 0) >= 50, str(assessment.get("score")))
    check("scam level is medium/high", assessment.get("level") in ("medium", "high"))
    check(
        "assessment has components",
        all(k in (assessment.get("components") or {}) for k in (
            "text_risk", "behavior_risk", "url_risk", "history_risk")),
    )
    check("assessment has rule_hits", len(assessment.get("rule_hits") or []) > 0)
    check("assessment carries the calibration caveat", "校準" in (assessment.get("explanation") or ""))
    check("recommendation present", bool(assessment.get("recommendation")))

    response = client.post(
        "/api/detect",
        json={"text": "喂今晚食飯唔？我哋去咗銅鑼灣新開嘅日本菜，你幾點到？", "source": "sms"},
    )
    benign = (response.json().get("assessment") or {})
    check("benign score <= 40", int(benign.get("score") or 0) <= 40, str(benign.get("score")))

    response = client.get("/api/detect/rules")
    check("detect rules returns 200", response.status_code == 200)
    check(
        "rule catalogue has >= 40 rules",
        len((response.json().get("rules") or [])) >= 40,
    )

    # -- demo seeding -----------------------------------------------------
    response = client.post("/api/demo/seed", json={"reset": True})
    check("demo seed returns 200", response.status_code == 200, response.text[:200])
    seed = response.json()
    for key in ("sessions", "iocs", "entities", "campaigns"):
        check(f"demo seed reports '{key}'", key in seed)

    # -- chat orchestration ----------------------------------------------
    payload = {
        "session_id": None,
        "text": (
            "你好，我係環球投資嘅顧問，我哋平台每月穩賺 12% 保本。"
            "你直接入金 USDT 啦，地址係 TQLkj3f8mN2pR9xV4bY6cZ1aE5hG7jK9wQ。"
            "平台網址 https://hk-global-crypto.top/app.apk"
        ),
        "persona_id": "p_chan_32",
    }
    response = client.post("/api/chat/web", json=payload)
    check("chat returns 200", response.status_code == 200, response.text[:300])
    chat = response.json()
    session = chat.get("session") or {}
    reply = chat.get("reply") or {}
    check("chat returns a session", bool(session.get("id")))
    check("chat returns a non-empty reply", bool((reply.get("text") or "").strip()))
    check("chat reply is Chinese", any("一" <= ch <= "鿿" for ch in (reply.get("text") or "")))
    check("chat returns an assessment", bool(chat.get("assessment")))
    chat_assessment = chat.get("assessment") or {}
    check("chat session score >= 50", int(chat_assessment.get("score") or 0) >= 50)
    new_iocs = chat.get("new_iocs") or []
    ioc_types = {i.get("type") for i in new_iocs}
    check("chat extracted a crypto wallet", "crypto_wallet" in ioc_types, str(sorted(ioc_types)))
    check("chat extracted a domain or url", bool(ioc_types & {"domain", "url"}), str(sorted(ioc_types)))
    check("chat raised at least one alert", len(chat.get("alerts") or []) >= 1)

    # follow-up turn on the same session
    response = client.post(
        "/api/chat/web",
        json={
            "session_id": session.get("id"),
            "text": "你個app喺邊度download㗎？我想睇下公司名同地址先。",
            "persona_id": None,
        },
    )
    check("chat follow-up returns 200", response.status_code == 200)
    follow = response.json()
    check("follow-up produced a reply", bool((follow.get("reply") or {}).get("text")))

    # -- session detail ---------------------------------------------------
    session_id = session.get("id")
    response = client.get(f"/api/sessions/{session_id}")
    check("session detail returns 200", response.status_code == 200)
    detail = response.json()
    for key in ("session", "messages", "assessment", "iocs", "campaign", "evidence"):
        check(f"session detail has '{key}'", key in detail)
    check("session has messages", len(detail.get("messages") or []) >= 2)

    # kill switch
    response = client.post(f"/api/sessions/{session_id}/kill")
    check("kill switch returns 200", response.status_code == 200, response.text[:200])

    # -- sessions list ----------------------------------------------------
    response = client.get("/api/sessions")
    check("sessions list returns 200", response.status_code == 200)
    check("sessions list non-empty", len(response.json()) > 0)

    # -- intelligence -----------------------------------------------------
    response = client.get("/api/iocs")
    check("iocs returns 200", response.status_code == 200)
    iocs = response.json()
    check("iocs non-empty after seed", len(iocs) > 0)

    # -- IOC provenance ----------------------------------------------------
    # The technical proposal requires every indicator to record where it came
    # from and under what authorised scope, so that a reader can tell what it
    # may (and may not) be used to conclude.
    provenance_fields = ("source", "observed_at", "query_time", "data_scope")
    for field in provenance_fields:
        check(
            f"ioc exposes '{field}'",
            any(ioc.get(field) for ioc in iocs),
            "no IOC carried a provenance value",
        )
    scopes = {ioc.get("data_scope") for ioc in iocs}
    check(
        "ioc data_scope values are recognised",
        scopes <= {
            "decoy_conversation",
            "public_reputation",
            "operator_supplied",
            "authorised_partner",
        },
        str(scopes),
    )

    response = client.get("/api/entities")
    check("entities returns 200", response.status_code == 200)
    check("entities non-empty after seed", len(response.json()) > 0)

    response = client.get("/api/entities/graph")
    check("entity graph returns 200", response.status_code == 200)
    graph = response.json()
    check("graph has nodes", len(graph.get("nodes") or []) > 0)
    check("graph has edges", len(graph.get("edges") or []) > 0)

    response = client.get("/api/campaigns")
    check("campaigns returns 200", response.status_code == 200)
    campaigns = response.json()
    check("campaigns non-empty after seed", len(campaigns) > 0)

    if campaigns:
        campaign_id = campaigns[0]["id"]
        response = client.get(f"/api/campaigns/{campaign_id}")
        check("campaign dossier returns 200", response.status_code == 200)
        dossier = response.json()
        for key in ("campaign", "entities", "iocs", "sessions", "evidence"):
            check(f"dossier has '{key}'", key in dossier)

        response = client.post(f"/api/campaigns/{campaign_id}/signoff", json={"analyst": "演示分析員"})
        check("campaign signoff returns 200", response.status_code == 200)
        if response.status_code == 200:
            signed = (response.json().get("campaign") or {}).get("analyst_signoff")
            check("signoff recorded", bool(signed))

    # -- IOC verification (triple source rule) ----------------------------
    unverified = [i for i in iocs if i.get("status") in ("captured", "verifying")]
    if unverified:
        ioc_id = unverified[0]["id"]
        response = client.post(f"/api/iocs/{ioc_id}/verify", json={"source": "url_reputation"})
        check("ioc verify returns 200", response.status_code == 200)
        if response.status_code == 200:
            body = response.json()
            check("ioc verify returns 'promoted'", "promoted" in body)
            promoted = body.get("promoted")
            ioc = body.get("ioc") or {}
            if promoted:
                check("promoted ioc status is verified", ioc.get("status") == "verified")
                check("promoted ioc created an alert", body.get("alert") is not None)
                check(
                    "verified ioc records its source",
                    ioc.get("source") == "url_reputation",
                    str(ioc.get("source")),
                )
                check(
                    "verified ioc records its data scope",
                    ioc.get("data_scope") == "public_reputation",
                    str(ioc.get("data_scope")),
                )
                check(
                    "verified ioc keeps the original observation time",
                    bool(ioc.get("observed_at")),
                    str(ioc.get("observed_at")),
                )
            else:
                check(
                    "unpromoted ioc stays in verifying",
                    ioc.get("status") in ("captured", "verifying"),
                )

    # -- alerts & evidence ------------------------------------------------
    response = client.get("/api/alerts")
    check("alerts returns 200", response.status_code == 200)
    check("alerts non-empty", len(response.json()) > 0)

    response = client.get("/api/evidence")
    check("evidence returns 200", response.status_code == 200)
    check("evidence non-empty", len(response.json()) > 0)

    response = client.get("/api/evidence/verify")
    check("evidence verify returns 200", response.status_code == 200)
    chain = response.json()
    check("evidence chain is valid", chain.get("valid") is True, str(chain))
    check("chain checked >= 10 records", int(chain.get("checked") or 0) >= 10)

    # -- tamper detection --------------------------------------------------
    # The evidentiary claim of the whole platform is that a modified record
    # breaks the chain.  A chain that is only ever checked in its valid state
    # proves nothing, so we mutate a record in the database and confirm the
    # verifier notices.
    tamper_result = _check_tamper_detection(client)
    check("tampered chain is detected as invalid", tamper_result["detected"], tamper_result["detail"])
    check("tampered chain reports the broken position", tamper_result["broken_at"] is not None, str(tamper_result))
    check("tampered chain still returns 200", tamper_result["status"] == 200, str(tamper_result["status"]))

    # Restore the chain so the remaining checks see an intact system.
    restored = _restore_evidence(client)
    check("evidence chain restored after tamper test", restored, "chain did not recover")
    response = client.get("/api/evidence/verify")
    check("evidence chain valid again after restore", response.json().get("valid") is True, str(response.json()))

    # -- dashboard --------------------------------------------------------
    response = client.get("/api/dashboard/stats")
    check("dashboard returns 200", response.status_code == 200)
    stats = response.json()
    for key in (
        "total_sessions",
        "active_sessions",
        "total_iocs",
        "verified_iocs",
        "total_entities",
        "active_campaigns",
        "time_burned_minutes",
        "avg_response_latency_ms",
        "risk_distribution",
        "typology_distribution",
        "ioc_type_distribution",
        "timeline",
    ):
        check(f"dashboard has '{key}'", key in stats)

    # -- channel webhooks -------------------------------------------------
    response = client.post(
        "/api/webhooks/telegram",
        json={
            "update_id": 1,
            "message": {
                "message_id": 1,
                "from": {"id": 999, "first_name": "測試"},
                "chat": {"id": 999},
                "text": "你好，我係銀行客服，請即刻提供驗證碼 123456 解除鎖定。",
            },
        },
    )
    check("telegram webhook returns 200", response.status_code == 200, response.text[:200])
    if response.status_code == 200:
        check("telegram webhook returns reply_text", "reply_text" in response.json())

    response = client.post(
        "/api/webhooks/whatsapp",
        json={
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "changes": [
                        {
                            "value": {
                                "messages": [
                                    {
                                        "from": "85291234567",
                                        "text": {"body": "投資平台保本穩賺 12%，入金地址 TQLkj3f8mN2pR9xV4bY6cZ1aE5hG7jK9wQ"},
                                    }
                                ],
                                "metadata": {"phone_number_id": "123"},
                            }
                        }
                    ]
                }
            ],
        },
    )
    check("whatsapp webhook returns 200", response.status_code == 200, response.text[:200])

    response = client.get("/api/channels/status")
    check("channels status returns 200", response.status_code == 200)

    # -- demo player ------------------------------------------------------
    response = client.post("/api/demo/play", json={"session_id": session_id, "turns": 1})
    check("demo play returns 200", response.status_code == 200, response.text[:200])

    # -- 404 shape --------------------------------------------------------
    response = client.get("/api/sessions/does-not-exist")
    check("unknown session returns 404", response.status_code == 404, str(response.status_code))

    # -- summary ----------------------------------------------------------
    print()
    print(f"passed: {PASSED}   failed: {len(FAILED)}")
    if FAILED:
        print("\nFAILURES:")
        for failure in FAILED:
            print("  -", failure)
        return 1
    print("ALL END-TO-END CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
