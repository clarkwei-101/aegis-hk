# -*- coding: utf-8 -*-
"""Channel router — mounts the chat/webhook routes and the read APIs that
back the Aegis HK operator console.

Route map (contract paths, no duplication):
    POST /api/chat/web              → web.py
    GET  /api/chat/web/{id}         → web.py
    POST /api/webhooks/telegram     → telegram.py
    POST /api/webhooks/whatsapp     → whatsapp.py
    GET  /api/channels/status       → here
    POST /api/demo/seed             → here
    POST /api/demo/play             → here
    GET  /api/sessions              → here
    GET  /api/sessions/{id}         → here
    POST /api/sessions/{id}/kill    → here
    POST /api/kill/all              → here (global kill switch)
    POST /api/kill/all/release      → here
    GET  /api/dashboard/stats       → here
    GET  /api/iocs, /api/entities, /api/entities/graph,
         /api/campaigns, /api/alerts, /api/evidence  → here
"""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.channels import demo as demo_module
from app.channels import telegram as telegram_module
from app.channels import web as web_module
from app.channels import whatsapp as whatsapp_module
from app.channels.base import (
    CHANNELS,
    DEFAULT_OLLAMA_MODEL,
    DEFAULT_OPENAI_MODEL,
    IOC_TYPES,
    TYPOLOGIES,
    _env,
    _json_loads,
    get_service,
    get_store,
    serialize_alert,
    serialize_campaign,
    serialize_entity,
    serialize_evidence,
    serialize_ioc,
    serialize_session,
)

router = APIRouter(tags=["channels"])

#: Fallback read APIs for the intelligence layer.  They are only mounted when
#: the parallel ``app.intel.router`` is unavailable — otherwise that router is
#: the single source of truth and would collide with these paths.
intel_fallback_router = APIRouter(tags=["intel-fallback"])


# ---------------------------------------------------------------------------
# Sub-routers
#
# Each channel module owns its own prefix:
#   web.py       -> /api/chat
#   telegram.py  -> /api/webhooks
#   whatsapp.py -> /api/webhooks
# ---------------------------------------------------------------------------

router.include_router(web_module.router)
router.include_router(telegram_module.router)
router.include_router(whatsapp_module.router)


# ---------------------------------------------------------------------------
# Request bodies
# ---------------------------------------------------------------------------


class SeedRequest(BaseModel):
    """Body of ``POST /api/demo/seed``."""

    reset: bool = Field(default=True, description="Wipe existing data before seeding.")


class PlayRequest(BaseModel):
    """Body of ``POST /api/demo/play``."""

    session_id: str = Field(description="The session to drive.")
    turns: int = Field(default=3, ge=1, le=20, description="Number of scripted turns to play.")


# ---------------------------------------------------------------------------
# Channels status
# ---------------------------------------------------------------------------


@router.get("/api/channels/status")
def channels_status() -> dict[str, Any]:
    """Report which channels are configured on this deployment."""
    return {
        "channels": [
            {
                "id": "web",
                "label": "Web Console",
                "configured": True,
                "endpoint": "/api/chat/web",
                "note": "Always available — the primary operator console.",
            },
            {
                "id": "telegram",
                "label": "Telegram",
                "configured": telegram_module.telegram_configured(),
                "endpoint": "/api/webhooks/telegram",
                "note": (
                    "需要設定 TELEGRAM_BOT_TOKEN 先可以主動發送訊息；"
                    "未設定時 webhook 仍然運作（示範模式）。"
                ),
            },
            {
                "id": "whatsapp",
                "label": "WhatsApp Cloud API",
                "configured": whatsapp_module.whatsapp_configured(),
                "endpoint": "/api/webhooks/whatsapp",
                "note": (
                    "需要設定 WHATSAPP_TOKEN 同 WHATSAPP_PHONE_NUMBER_ID；"
                    "未設定時 webhook 仍然運作（示範模式）。"
                ),
            },
            {
                "id": "sip",
                "label": "SIP / Voice",
                "configured": False,
                "endpoint": None,
                "note": "語音頻道尚未開放，暫時只支援 web / telegram / whatsapp。",
            },
        ],
        "llm": {
            "backend": _llm_backend_name(),
            "model": _llm_model_name(),
        },
    }


def _llm_backend_name() -> str:
    """The configured LLM backend (``ollama`` or ``openai``)."""
    return _env("AEGIS_LLM_BACKEND", "ollama").lower()


def _llm_model_name() -> str:
    """The configured LLM model name, resolved per backend."""
    backend = _llm_backend_name()
    default = DEFAULT_OLLAMA_MODEL if backend == "ollama" else DEFAULT_OPENAI_MODEL
    return _env("AEGIS_LLM_MODEL", default)


# ---------------------------------------------------------------------------
# Demo
# ---------------------------------------------------------------------------


@router.post("/api/demo/seed")
def demo_seed(payload: SeedRequest | None = None) -> dict[str, Any]:
    """Seed the deterministic Hong Kong fraud dataset."""
    reset = True if payload is None else bool(payload.reset)
    try:
        return demo_module.seed_demo_data(reset=reset)
    except Exception as exc:  # noqa: BLE001 - the demo must never 500 the UI
        raise HTTPException(
            status_code=500,
            detail={"error": {"code": "seed_failed", "message": f"{type(exc).__name__}: {exc}"}},
        )


@router.post("/api/demo/play")
def demo_play(payload: PlayRequest) -> dict[str, Any]:
    """Drive a scripted fraud conversation through the live orchestration."""
    try:
        return demo_module.play_demo(payload.session_id, payload.turns)
    except KeyError as exc:
        raise HTTPException(
            status_code=404,
            detail={"error": {"code": "not_found", "message": str(exc)}},
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=500,
            detail={"error": {"code": "play_failed", "message": f"{type(exc).__name__}: {exc}"}},
        )


# ---------------------------------------------------------------------------
# Sessions
# ---------------------------------------------------------------------------


@router.get("/api/sessions")
def list_sessions(
    channel: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    risk_level: Optional[str] = Query(default=None),
    typology: Optional[str] = Query(default=None),
    limit: int = Query(default=200, ge=1, le=1000),
) -> list[dict[str, Any]]:
    """List sessions."""
    service = get_service()
    return service.list_sessions(
        {
            "channel": channel,
            "status": status,
            "risk_level": risk_level,
            "typology": typology,
            "limit": limit,
        }
    )


@router.get("/api/sessions/{session_id}")
def get_session(session_id: str) -> dict[str, Any]:
    """Full session detail: messages, assessment, IOCs, campaign, evidence."""
    service = get_service()
    detail = service.get_session_detail(session_id)
    if detail is None:
        raise HTTPException(
            status_code=404,
            detail={"error": {"code": "not_found", "message": f"session {session_id} 不存在"}},
        )
    return detail


@router.post("/api/sessions/{session_id}/kill")
def kill_session(session_id: str) -> dict[str, Any]:
    """Human kill switch — the decoy stops replying from this moment."""
    service = get_service()
    result = service.kill_session(session_id)
    if result is None:
        raise HTTPException(
            status_code=404,
            detail={"error": {"code": "not_found", "message": f"session {session_id} 不存在"}},
        )
    return result


@router.post("/api/kill/all")
def kill_all_sessions() -> dict[str, Any]:
    """Global kill switch — every decoy persona stops replying at once.

    The operator's panic button.  Sessions and collected evidence are kept;
    only the decoys are silenced.  Release with ``POST /api/kill/all/release``.
    """
    service = get_service()
    return service.kill_all()


@router.post("/api/kill/all/release")
def release_all_sessions() -> dict[str, Any]:
    """Release the global kill switch so the personas may speak again."""
    service = get_service()
    return service.release_all()


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------


@intel_fallback_router.get("/api/dashboard/stats")
def dashboard_stats() -> dict[str, Any]:
    """Aggregate statistics for the operator dashboard."""
    store = get_store()
    risk_distribution = store.group_counts("sessions", "risk_level")
    typology_distribution = store.group_counts("sessions", "typology")
    ioc_type_distribution = store.group_counts("iocs", "type")
    return {
        "total_sessions": store.count_sessions(),
        "active_sessions": store.count_active_sessions(),
        "total_iocs": store.count_iocs(),
        "verified_iocs": store.count_iocs(status="verified"),
        "total_entities": store.count_entities(),
        "active_campaigns": store.count_campaigns(status="active"),
        "time_burned_minutes": store.total_time_burned_minutes(),
        "avg_response_latency_ms": store.avg_response_latency_ms(),
        "risk_distribution": {
            "low": risk_distribution.get("low", 0),
            "medium": risk_distribution.get("medium", 0),
            "high": risk_distribution.get("high", 0),
        },
        "typology_distribution": typology_distribution,
        "ioc_type_distribution": ioc_type_distribution,
        "timeline": store.timeline(),
    }


# ---------------------------------------------------------------------------
# Intelligence read APIs
# ---------------------------------------------------------------------------


@intel_fallback_router.get("/api/iocs")
def list_iocs(
    status: Optional[str] = Query(default=None),
    type: Optional[str] = Query(default=None),
    campaign_id: Optional[str] = Query(default=None),
    session_id: Optional[str] = Query(default=None),
    limit: int = Query(default=500, ge=1, le=2000),
) -> list[dict[str, Any]]:
    """List IOCs."""
    store = get_store()
    rows = store.list_iocs(
        status=status,
        type_=type,
        campaign_id=campaign_id,
        session_id=session_id,
        limit=limit,
    )
    return [serialize_ioc(r) for r in rows]


@intel_fallback_router.get("/api/entities")
def list_entities(limit: int = Query(default=500, ge=1, le=2000)) -> list[dict[str, Any]]:
    """List entities (L2 graph nodes)."""
    store = get_store()
    return [serialize_entity(r, store) for r in store.list_entities(limit=limit)]


@intel_fallback_router.get("/api/entities/graph")
def entities_graph() -> dict[str, Any]:
    """Entity graph, typed for a D3 force layout."""
    store = get_store()
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    for row in store.list_entities(limit=1000):
        entity = serialize_entity(row, store)
        nodes.append(
            {
                "id": entity["id"],
                "type": entity["type"],
                "value": entity["value"],
                "label": entity["label"] or entity["value"],
                "threat_level": entity["threat_level"],
                "confidence": entity["confidence"],
                "ioc_ids": entity["ioc_ids"],
                "campaign_ids": entity["campaign_ids"],
                "size": 8 + min(22, len(entity["ioc_ids"]) * 4),
            }
        )
    for row in store.list_entities(limit=1000):
        entity_id = row["id"]
        for ioc_id in store.entity_iocs(entity_id):
            edges.append({"source": entity_id, "target": ioc_id, "kind": "captures", "type": "entity_ioc"})
        for campaign_id in store.entity_campaigns(entity_id):
            edges.append({"source": entity_id, "target": campaign_id, "kind": "belongs_to", "type": "entity_campaign"})
    for ioc in store.list_iocs(limit=2000):
        ioc_id = ioc["id"]
        nodes.append(
            {
                "id": ioc_id,
                "type": f"ioc_{ioc['type']}",
                "value": ioc["value"],
                "label": ioc["value"],
                "threat_level": "high" if ioc["type"] in {"crypto_wallet", "bank_account", "fps_id", "domain"} else "medium",
                "confidence": float(ioc["confidence"]),
                "status": ioc["status"],
                "session_id": ioc["session_id"],
                "size": 6,
            }
        )
        if ioc.get("entity_id"):
            edges.append({"source": ioc["entity_id"], "target": ioc_id, "kind": "captures", "type": "entity_ioc"})
        if ioc.get("campaign_id"):
            edges.append({"source": ioc_id, "target": ioc["campaign_id"], "kind": "belongs_to", "type": "ioc_campaign"})
    for campaign in store.list_campaigns(limit=200):
        nodes.append(
            {
                "id": campaign["id"],
                "type": "campaign",
                "value": campaign["name"],
                "label": campaign["name"],
                "threat_level": campaign["threat_level"],
                "size": 18,
            }
        )
    return {"nodes": nodes, "edges": edges}


@intel_fallback_router.get("/api/campaigns")
def list_campaigns(limit: int = Query(default=200, ge=1, le=1000)) -> list[dict[str, Any]]:
    """List campaign dossiers (L3)."""
    store = get_store()
    return [serialize_campaign(c, store) for c in store.list_campaigns(limit=limit)]


@intel_fallback_router.get("/api/campaigns/{campaign_id}")
def get_campaign(campaign_id: str) -> dict[str, Any]:
    """Full campaign dossier."""
    store = get_store()
    campaign = store.get_campaign(campaign_id)
    if campaign is None:
        raise HTTPException(
            status_code=404,
            detail={"error": {"code": "not_found", "message": f"campaign {campaign_id} 不存在"}},
        )
    serialized = serialize_campaign(campaign, store)
    entity_rows = [r for r in store.list_entities(limit=1000) if campaign["id"] in store.entity_campaigns(r["id"])]
    ioc_rows = [r for r in store.list_iocs(limit=2000) if r["id"] in store.campaign_iocs(campaign["id"])]
    session_rows = [r for r in store.list_sessions(limit=1000) if r["id"] in store.campaign_sessions(campaign["id"])]
    evidence = [
        serialize_evidence(e)
        for e in store.list_evidence(limit=1000)
        if e.get("entity_ref_id") == campaign_id
        or (_json_loads(e.get("payload"), {}) or {}).get("campaign_id") == campaign_id
    ]
    return {
        "campaign": serialized,
        "entities": [serialize_entity(r, store) for r in entity_rows],
        "iocs": [serialize_ioc(r) for r in ioc_rows],
        "sessions": [serialize_session(r) for r in session_rows],
        "evidence": evidence,
    }


@intel_fallback_router.get("/api/alerts")
def list_alerts(limit: int = Query(default=200, ge=1, le=1000)) -> list[dict[str, Any]]:
    """List L1 alerts."""
    store = get_store()
    return [serialize_alert(a) for a in store.list_alerts(limit=limit)]


@intel_fallback_router.get("/api/evidence")
def list_evidence(limit: int = Query(default=200, ge=1, le=2000)) -> list[dict[str, Any]]:
    """Evidence chain, newest first."""
    store = get_store()
    return [serialize_evidence(e) for e in store.list_evidence(limit=limit)]


@intel_fallback_router.get("/api/evidence/verify")
def verify_evidence() -> dict[str, Any]:
    """Recompute the evidence hash chain and report any break."""
    return get_store().verify_evidence()


# ---------------------------------------------------------------------------
# Meta
# ---------------------------------------------------------------------------


__all__ = ["router", "SeedRequest", "PlayRequest"]
