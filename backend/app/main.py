# -*- coding: utf-8 -*-
"""Aegis HK — FastAPI application entry point.

Mounts every router so that the final paths match the API contract exactly:

    /api/health            /api/meta              /api/personas
    /api/detect            /api/iocs              /api/entities
    /api/entities/graph    /api/campaigns         /api/alerts
    /api/evidence          /api/dashboard/stats   /api/sessions
    /api/chat/web          /api/webhooks/telegram /api/webhooks/whatsapp
    /api/demo/seed         /api/demo/play         /api/channels/status

Robustness contract
--------------------
* The app boots even when the parallel ``app.personas`` / ``app.detect`` /
  ``app.intel`` modules are missing or broken.  Missing routers are replaced
  by a stub that answers ``503 {"error": {"code": "module_unavailable"}}`` so
  the front-end never sees a 500.
* ``GET /api/health`` never raises: if the local LLM is down the response is
  still ``status: "ok"`` with ``llm.available: false``.
* A global exception handler converts any unhandled error into
  ``{"error": {"code": "internal", "message": "…"}}`` with HTTP 500 — no stack
  trace ever reaches the client.
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.channels import router as channels_router
from app.channels.base import (
    CHANNELS,
    IOC_TYPES,
    TYPOLOGIES,
    _RISK_RULES,
    extract_iocs_from_text,
    get_service,
    get_store,
    iso,
    list_personas,
    normalize_ioc,
    score_text,
    serialize_ioc,
)
from app.channels.demo import seed_demo_data

APP_TITLE = "Aegis HK — AI Deception Disruption"
APP_VERSION = "1.0.0"

ALLOWED_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:4173",
    "http://127.0.0.1:4173",
]


# ---------------------------------------------------------------------------
# Parallel-build router imports.
#
# Each of these modules is written by another agent in parallel.  We import
# them at module top level inside try/except so the app can boot without them.
# If a router is missing we register a stub that answers 503 instead of
# letting the front-end hit a 500.
# ---------------------------------------------------------------------------

try:  # pragma: no cover - parallel agent: backend/app/personas/router.py
    from app.personas.router import router as personas_router  # type: ignore
except ImportError:  # pragma: no cover
    personas_router = None  # type: ignore[assignment]

try:  # pragma: no cover - parallel agent: backend/app/detect/router.py
    from app.detect.router import router as detect_router  # type: ignore
except ImportError:  # pragma: no cover
    detect_router = None  # type: ignore[assignment]

try:  # pragma: no cover - LLM configuration, used by the health probe
    from app.detect.llm import LLMConfig  # type: ignore
except ImportError:  # pragma: no cover
    LLMConfig = None  # type: ignore[assignment]

try:  # pragma: no cover - parallel agent: backend/app/intel/router.py
    from app.intel.router import router as intel_router  # type: ignore
except ImportError:  # pragma: no cover
    intel_router = None  # type: ignore[assignment]


def _make_stub_router(module_name: str, paths: list[str], methods: list[str]) -> APIRouter:
    """A router whose routes answer 503 with a contract-shaped error.

    The paths are explicit (never a catch-all) so a stub can never shadow a
    real route registered elsewhere.
    """
    stub = APIRouter()

    for stub_path in paths:

        @stub.api_route(stub_path, methods=methods, include_in_schema=False)
        def _stub(path: str = stub_path) -> JSONResponse:  # pragma: no cover - trivial
            return JSONResponse(
                status_code=503,
                content={
                    "error": {
                        "code": "module_unavailable",
                        "message": f"模組 {module_name} 尚未就緒，功能稍後會自動啟用。",
                    }
                },
            )

    return stub


# ---------------------------------------------------------------------------
# Lifespan
# ---------------------------------------------------------------------------


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Initialise the store and optionally auto-seed the demo dataset."""
    try:
        store = get_store()
        _ = store.count_sessions()
    except Exception:
        pass
    if os.environ.get("AEGIS_AUTOSEED", "").strip() == "1":
        try:
            seed_demo_data(reset=False)
        except Exception:
            pass
    yield


# ---------------------------------------------------------------------------
# Application
# ---------------------------------------------------------------------------

app = FastAPI(
    title=APP_TITLE,
    version=APP_VERSION,
    description="Aegis HK — 香港 AI 反詐騙「誘餌對話」平台後端。",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Never leak a stack trace to the client."""
    return JSONResponse(
        status_code=500,
        content={
            "error": {
                "code": "internal",
                "message": f"伺服器內部錯誤：{type(exc).__name__}",
            }
        },
    )


# ---------------------------------------------------------------------------
# Health & meta  (registered before the routers so they always win a match)
# ---------------------------------------------------------------------------


@app.get("/api/health")
def health() -> dict[str, Any]:
    """Liveness probe.  Never raises, whatever the LLM or DB state is."""
    llm_info: dict[str, Any] = {
        "backend": LLMConfig.from_env().backend if LLMConfig is not None else "ollama",
        "model": os.environ.get("AEGIS_LLM_MODEL", "qwen3:8b"),
        "available": False,
        "error": None,
    }
    db_state = "ok"
    try:
        store = get_store()
        store.count_sessions()
    except Exception as exc:  # noqa: BLE001
        db_state = f"error: {type(exc).__name__}"

    try:
        service = get_service()
        available, error = service.llm.available()
        llm_info["available"] = bool(available)
        llm_info["error"] = error or None
        llm_info["url"] = service.llm.url
        # Trust the adapter's own view so the probe can never contradict the
        # backend that is actually serving replies.
        llm_info["backend"] = service.llm.backend
        llm_info["model"] = service.llm.model
    except Exception as exc:  # noqa: BLE001
        llm_info["available"] = False
        llm_info["error"] = f"{type(exc).__name__}: {exc}"

    return {
        "status": "ok",
        "llm": llm_info,
        "db": db_state,
        "version": APP_VERSION,
    }


@app.get("/api/meta")
def meta() -> dict[str, Any]:
    """Static catalogue used by the front-end to build filters and labels."""
    try:
        personas = list_personas()
    except Exception:
        personas = []
    return {
        "typologies": list(TYPOLOGIES),
        "channels": list(CHANNELS),
        "ioc_types": list(IOC_TYPES),
        "persona_count": len(personas),
        "version": APP_VERSION,
    }


@app.get("/")
def root() -> dict[str, Any]:
    """A tiny landing payload so the API is friendly when opened in a browser."""
    return {
        "name": APP_TITLE,
        "version": APP_VERSION,
        "docs": "/docs",
        "health": "/api/health",
        "meta": "/api/meta",
    }


# ---------------------------------------------------------------------------
# Routers
# ---------------------------------------------------------------------------

# Chat / channels / demo / sessions / dashboard / intel read APIs.
app.include_router(channels_router.router)

# Parallel routers.  Their own prefixes (if any) are preserved; we mount them
# with an empty prefix so a router that already declares "/api/personas"
# does not end up at "/api/personas/api/personas".
if personas_router is not None:
    app.include_router(personas_router, prefix="")
else:
    # Fallback: serve the built-in persona catalogue so the front-end still
    # has personas to choose from while the parallel module is missing.
    @app.get("/api/personas", tags=["personas"])
    def personas_fallback() -> list[dict[str, Any]]:
        """Persona catalogue (built-in fallback)."""
        return list_personas()

    @app.get("/api/personas/{persona_id}", tags=["personas"])
    def persona_fallback(persona_id: str) -> dict[str, Any]:
        """One persona (built-in fallback)."""
        for persona in list_personas():
            if persona.get("id") == persona_id:
                return persona
        raise HTTPException(
            status_code=404,
            detail={"error": {"code": "not_found", "message": f"persona {persona_id} 不存在"}},
        )

if detect_router is not None:
    app.include_router(detect_router, prefix="")
else:
    # Fallback: a rule-based scan so the console's "scan" panel still works.
    @app.post("/api/detect", tags=["detect"])
    def detect_fallback(payload: dict[str, Any]) -> dict[str, Any]:
        """Scan pasted scam content with the built-in rule engine."""
        text = str(payload.get("text") or "")
        source = str(payload.get("source") or "sms")
        assessment = score_text(text)
        assessment["created_at"] = iso(utcnow())
        iocs: list[dict[str, Any]] = []
        store = get_store()
        for raw in extract_iocs_from_text(text):
            normalized = normalize_ioc(raw.value, raw.type)
            if not normalized:
                continue
            ioc = store.add_ioc(
                type=raw.type,
                value=raw.value,
                normalized_value=normalized,
                label=raw.label,
                confidence=raw.confidence,
                session_id=None,
                message_id=None,
                evidence_span=raw.evidence_span,
                evidence_message_id=None,
                sources=[source],
            )
            iocs.append(serialize_ioc(ioc))
        return {"assessment": assessment, "iocs": iocs}

    @app.get("/api/detect/rules", tags=["detect"])
    def detect_rules_fallback() -> dict[str, Any]:
        """Rule catalogue (built-in fallback)."""
        return {
            "rules": [
                {"rule": rule, "label": label, "weight": weight}
                for rule, label, weight in _RISK_RULES
            ]
        }

if intel_router is not None:
    app.include_router(intel_router, prefix="")
    # The parallel intel router owns /api/iocs, /api/entities, /api/campaigns,
    # /api/alerts, /api/evidence and /api/dashboard/stats.  Our store-backed
    # fallbacks stay unmounted so the paths never collide.
else:
    # Fallback: the chat store serves the intelligence read APIs.
    app.include_router(channels_router.intel_fallback_router, prefix="")
    # The intel write endpoints are not implemented by the chat layer.
    app.include_router(
        _make_stub_router(
            "app.intel.router",
            paths=["/iocs/{ioc_id}/verify", "/campaigns/{campaign_id}/signoff"],
            methods=["POST"],
        ),
        prefix="/api",
    )


__all__ = ["app", "lifespan", "health", "meta"]
