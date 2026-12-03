# -*- coding: utf-8 -*-
"""WhatsApp Cloud API channel — inbound webhook, verification handshake, sender."""

from __future__ import annotations

import hmac
import os
from typing import Any, Optional

import httpx
from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from app.channels.base import get_service

router = APIRouter(prefix="/api/webhooks", tags=["webhooks"])

WHATSAPP_GRAPH_VERSION = os.environ.get("WHATSAPP_GRAPH_VERSION", "v21.0").strip() or "v21.0"
WHATSAPP_API_BASE = f"https://graph.facebook.com/{WHATSAPP_GRAPH_VERSION}"


def whatsapp_token() -> str:
    """Cloud API access token."""
    return os.environ.get("WHATSAPP_TOKEN", "").strip()


def whatsapp_phone_number_id() -> str:
    """Cloud API sender phone-number id."""
    return os.environ.get("WHATSAPP_PHONE_NUMBER_ID", "").strip()


def whatsapp_verify_token() -> str:
    """Token Meta echoes back during the verification handshake."""
    return os.environ.get("WHATSAPP_VERIFY_TOKEN", "").strip()


def whatsapp_configured() -> bool:
    """Whether outbound WhatsApp messages can be sent."""
    return bool(whatsapp_token() and whatsapp_phone_number_id())


def send_whatsapp_message(to: str, text: str) -> bool:
    """Send a WhatsApp text message via the Cloud API.  Never raises."""
    token = whatsapp_token()
    phone_id = whatsapp_phone_number_id()
    if not token or not phone_id:
        return False
    url = f"{WHATSAPP_API_BASE}/{phone_id}/messages"
    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "text",
        "text": {"preview_url": False, "body": text},
    }
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(url, json=payload, headers={"Authorization": f"Bearer {token}"})
        return resp.status_code < 300
    except Exception:
        return False


class WhatsappWebhookResponse(BaseModel):
    """Response of the WhatsApp webhook (contract + demo extras)."""

    ok: bool = True
    reply_text: str = ""
    session_id: Optional[str] = None
    risk_level: Optional[str] = None
    risk_score: Optional[int] = None
    new_iocs: list[dict[str, Any]] = Field(default_factory=list)
    channel_configured: bool = False
    handled: str = "orchestrated"


@router.get("/whatsapp", response_class=PlainTextResponse)
def whatsapp_verify(
    hub_mode: Optional[str] = Query(default=None, alias="hub.mode"),
    hub_verify_token: Optional[str] = Query(default=None, alias="hub.verify_token"),
    hub_challenge: Optional[str] = Query(default=None, alias="hub.challenge"),
) -> Any:
    """Meta webhook verification handshake.

    Meta sends ``hub.verify_token`` and expects it to match the value we
    registered; only then do we echo ``hub.challenge``.  The token is
    compared with :func:`hmac.compare_digest` so the check is not
    vulnerable to timing attacks.  When no token is configured (the default
    for a local demo) the handshake is still answered, but that is reported
    explicitly in the response headers.
    """
    if hub_mode == "subscribe":
        if not hub_challenge:
            raise HTTPException(
                status_code=400,
                detail={"error": {"code": "bad_request", "message": "hub.challenge is required"}},
            )
        expected = whatsapp_verify_token()
        provided = hub_verify_token or ""
        if expected:
            if not hmac.compare_digest(provided, expected):
                raise HTTPException(
                    status_code=403,
                    detail={"error": {"code": "forbidden", "message": "invalid hub.verify_token"}},
                )
            return PlainTextResponse(hub_challenge, headers={"X-Aegis-Verify": "verified"})
        return PlainTextResponse(
            hub_challenge,
            headers={"X-Aegis-Verify": "unverified-no-token-configured"},
        )
    raise HTTPException(
        status_code=403,
        detail={"error": {"code": "forbidden", "message": "invalid hub.mode"}},
    )


@router.post("/whatsapp", response_model=WhatsappWebhookResponse)
async def whatsapp_webhook(request: Request) -> dict[str, Any]:
    """Accept a WhatsApp Cloud API payload and run the orchestration."""
    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(
            status_code=400,
            detail={"error": {"code": "bad_request", "message": "invalid JSON payload"}},
        )
    if not isinstance(payload, dict):
        raise HTTPException(
            status_code=400,
            detail={"error": {"code": "bad_request", "message": "payload must be an object"}},
        )

    entries = payload.get("entry") or []
    if not isinstance(entries, list) or not entries:
        return {"ok": True, "reply_text": "", "channel_configured": whatsapp_configured(), "handled": "empty"}

    external_id: Optional[str] = None
    phone_number_id: Optional[str] = None
    text = ""
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        for change in entry.get("changes") or []:
            if not isinstance(change, dict):
                continue
            value = change.get("value") or {}
            if not isinstance(value, dict):
                continue
            metadata = value.get("metadata") or {}
            if isinstance(metadata, dict) and metadata.get("phone_number_id"):
                phone_number_id = str(metadata["phone_number_id"])
            for message in value.get("messages") or []:
                if not isinstance(message, dict):
                    continue
                if message.get("from"):
                    external_id = str(message["from"])
                body = message.get("text") or {}
                if isinstance(body, dict) and body.get("body"):
                    text = str(body["body"])
    configured = whatsapp_configured()

    if not text:
        return {
            "ok": True,
            "reply_text": "",
            "channel_configured": configured,
            "handled": "empty",
        }

    service = get_service()
    result = service.handle_incoming(
        channel="whatsapp",
        external_id=external_id,
        text=text,
        session_id=None,
        persona_id=None,
        display_name=None,
    )
    reply = result.get("reply") or {}
    reply_text = reply.get("text") or ""
    session = result.get("session") or {}
    assessment = result.get("assessment") or {}

    if configured and external_id and reply_text:
        send_whatsapp_message(external_id, reply_text)

    if not configured:
        reply_text = reply_text or "（示範模式：未設定 WHATSAPP_TOKEN／WHATSAPP_PHONE_NUMBER_ID。）"

    return {
        "ok": True,
        "reply_text": reply_text,
        "session_id": session.get("id"),
        "risk_level": assessment.get("level"),
        "risk_score": assessment.get("score"),
        "new_iocs": result.get("new_iocs") or [],
        "channel_configured": configured,
        "handled": "orchestrated",
        "phone_number_id": phone_number_id,
    }


__all__ = [
    "router",
    "send_whatsapp_message",
    "whatsapp_configured",
    "WhatsappWebhookResponse",
]
