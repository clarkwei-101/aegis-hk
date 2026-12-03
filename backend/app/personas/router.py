# -*- coding: utf-8 -*-
"""HTTP router for the Aegis HK persona catalogue.

Contract endpoints (see ``docs/API_CONTRACT.md``)::

    GET /api/personas        -> Persona[]
    GET /api/personas/{id}   -> Persona

The router mounts at prefix ``/api/personas``; ``app.main`` includes it with
an empty prefix so the final paths match the contract exactly.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from app.personas.engine import PersonaEngine
from app.personas.schemas import Persona

router = APIRouter(prefix="/api/personas", tags=["personas"])

# One module-level engine: the catalogue is static, so there is no reason to
# rebuild it per request.
_engine = PersonaEngine()


def get_engine() -> PersonaEngine:
    """The shared persona engine."""
    return _engine


@router.get("", response_model=list[Persona])
@router.get("/", response_model=list[Persona], include_in_schema=False)
def list_personas() -> list[dict[str, Any]]:
    """Every persona in the catalogue."""
    return _engine.list_personas()


@router.get("/{persona_id}", response_model=Persona)
def get_persona(persona_id: str) -> dict[str, Any]:
    """One persona by id.

    Raises ``404`` with the contract's error envelope when the id is
    unknown.
    """
    persona = _engine.get_persona(persona_id)
    if persona is None:
        raise HTTPException(
            status_code=404,
            detail={
                "error": {
                    "code": "not_found",
                    "message": f"persona {persona_id} 不存在",
                }
            },
        )
    return persona


__all__ = ["router", "get_engine"]
