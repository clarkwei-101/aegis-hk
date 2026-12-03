# -*- coding: utf-8 -*-
"""Telegram channel — inbound webhook + outbound Bot API sender.

The webhook works whether or not ``TELEGRAM_BOT_TOKEN`` is configured: without
a token we still run the orchestration (useful for local demos) but we clearly
report ``channel_configured: false``.
"""

from __future__ import annotations

import os
from typing import Any, Optional

import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.channels.base import get_service

router = APIRouter(prefix="/api/webhooks", tags=["webhooks"])

TELEGRAM_API_BASE = "https://api.telegram.org"

TELEGRAM_INTRO_ZH = (
    "你好，我係「香港防騙研究」監測帳戶。\n"
    "我唔係任何銀行、政府部門或者投資機構嘅代表，"
    "亦唔會代任何機構發放指示、要求轉款或者索取個人資料。\n"
    "如果有人喺呢度要求你轉數、俾密碼、俾驗證碼或者裝未知 App，"
    "請先停一停，唔好回覆，並且打 18222 或者向警方舉報。"
)

TELEGRAM_HELP_ZH = (
    "我可以做嘅事：\n"
    "• 監察有冇可疑收款帳戶、假平台連結、加密貨幣地址被公開使用\n"
    "• 幫你核實一段可疑訊息或者一條可疑連結\n\n"
    "我唔會做嘅事：\n"
    "• 唔會冒充任何銀行、警方、政府部門或者客服\n"
    "• 唔會要求你提供密碼、驗證碼或者轉賬\n"
    "• 唔會叫你安裝任何不明 App\n\n"
    "輸入 /start 開始。"
)


def telegram_token() -> str:
    """Read the bot token from the environment."""
    return os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()


def telegram_configured() -> bool:
    """Whether outbound Telegram messages can be sent."""
    return bool(telegram_token())


def send_telegram_message(chat_id: str | int, text: str) -> bool:
    """Send a message via the Bot API.  Never raises; returns success flag."""
    token = telegram_token()
    if not token:
        return False
    url = f"{TELEGRAM_API_BASE}/bot{token}/sendMessage"
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(url, json={"chat_id": chat_id, "text": text})
        return resp.status_code == 200
    except Exception:
        return False


class TelegramWebhookResponse(BaseModel):
    """Response of the Telegram webhook (contract + demo extras)."""

    ok: bool = True
    reply_text: str = ""
    session_id: Optional[str] = None
    risk_level: Optional[str] = None
    risk_score: Optional[int] = None
    new_iocs: list[dict[str, Any]] = Field(default_factory=list)
    channel_configured: bool = False
    handled: str = "orchestrated"


@router.post("/telegram", response_model=TelegramWebhookResponse)
async def telegram_webhook(request: Request) -> dict[str, Any]:
    """Accept a Telegram ``Update`` object and run the orchestration."""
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

    message = payload.get("message") or payload.get("edited_message") or {}
    if not isinstance(message, dict):
        message = {}

    chat = message.get("chat") or {}
    sender = message.get("from") or {}
    chat_id = chat.get("id")
    external_id = str(chat_id) if chat_id is not None else None
    display_name = sender.get("first_name") or sender.get("username") or None
    text = (message.get("text") or "").strip()
    configured = telegram_configured()

    if not text:
        return {
            "ok": True,
            "reply_text": "",
            "channel_configured": configured,
            "handled": "empty",
        }

    # Slash commands are answered directly, without orchestration.
    lowered = text.lower()
    if lowered in {"/start", "/help"}:
        reply_text = TELEGRAM_INTRO_ZH if lowered == "/start" else TELEGRAM_HELP_ZH
        if configured and external_id:
            send_telegram_message(external_id, reply_text)
        return {
            "ok": True,
            "reply_text": reply_text,
            "session_id": None,
            "risk_level": None,
            "risk_score": None,
            "new_iocs": [],
            "channel_configured": configured,
            "handled": "command",
        }

    service = get_service()
    result = service.handle_incoming(
        channel="telegram",
        external_id=external_id,
        text=text,
        session_id=None,
        persona_id=None,
        display_name=display_name,
    )
    reply = result.get("reply") or {}
    reply_text = reply.get("text") or ""
    session = result.get("session") or {}
    assessment = result.get("assessment") or {}

    if configured and external_id and reply_text:
        send_telegram_message(external_id, reply_text)

    if not configured:
        reply_text = reply_text or "（示範模式：未設定 TELEGRAM_BOT_TOKEN，回覆只會顯示喺呢個 API 回應。）"

    return {
        "ok": True,
        "reply_text": reply_text,
        "session_id": session.get("id"),
        "risk_level": assessment.get("level"),
        "risk_score": assessment.get("score"),
        "new_iocs": result.get("new_iocs") or [],
        "channel_configured": configured,
        "handled": "orchestrated",
    }


__all__ = ["router", "send_telegram_message", "telegram_configured", "TelegramWebhookResponse"]
