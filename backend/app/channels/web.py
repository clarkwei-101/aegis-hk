# -*- coding: utf-8 -*-
"""Web chat channel — the primary front-end entry point.

Exposes the orchestration service over HTTP for the Aegis HK operator console.
"""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.channels.base import get_service, serialize_message, serialize_session

router = APIRouter(prefix="/api/chat", tags=["chat-web"])


class WebChatRequest(BaseModel):
    """Body of ``POST /api/chat/web``."""

    session_id: Optional[str] = Field(default=None, description="Existing session id; omit to start a new one.")
    text: str = Field(default="", description="The incoming (fraudster) message text.")
    persona_id: Optional[str] = Field(default=None, description="Persona to impersonate.")


@router.post("/web")
def chat_web(payload: WebChatRequest) -> dict[str, Any]:
    """Run one fraudster message through the orchestration pipeline."""
    if not payload.text or not payload.text.strip():
        raise HTTPException(status_code=422, detail={"error": {"code": "empty_text", "message": "text 不能為空"}})
    service = get_service()
    result = service.handle_incoming(
        channel="web",
        external_id=None,
        text=payload.text,
        session_id=payload.session_id,
        persona_id=payload.persona_id,
    )
    return result


@router.get("/web/{session_id}")
def chat_web_history(session_id: str) -> dict[str, Any]:
    """Full chat history + assessment for one session (used by the UI panel)."""
    service = get_service()
    detail = service.get_session_detail(session_id)
    if detail is None:
        raise HTTPException(
            status_code=404,
            detail={"error": {"code": "not_found", "message": f"session {session_id} 不存在"}},
        )
    return detail


@router.get("/sessions")
def list_web_sessions(limit: int = 200) -> dict[str, Any]:
    """List sessions (mirrors ``GET /api/sessions`` for convenience)."""
    service = get_service()
    sessions = service.list_sessions({"limit": limit})
    return {"sessions": sessions}


@router.get("/sessions/{session_id}/messages")
def list_session_messages(session_id: str) -> dict[str, Any]:
    """Messages of one session."""
    service = get_service()
    detail = service.get_session_detail(session_id)
    if detail is None:
        raise HTTPException(
            status_code=404,
            detail={"error": {"code": "not_found", "message": f"session {session_id} 不存在"}},
        )
    return {"messages": detail["messages"]}


__all__ = ["router", "WebChatRequest", "serialize_session", "serialize_message"]
