# -*- coding: utf-8 -*-
"""Detection API routes for Aegis HK.

``POST /api/detect`` is the *victim-facing* scan: a user pastes a suspicious
message and gets back a risk verdict plus any indicators we could extract.
It is the consumer of the technical proposal's five-layer detection pipeline,
running on the same engine that powers the decoy side.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException

from .rules import RULES_VERSION, get_engine
from .schemas import DetectRequest, DetectResponse
from .scoring import RiskScorer

logger = logging.getLogger(__name__)

router = APIRouter(tags=["detect"])

# The persona engine owns the IOC extractors.  It is built in a parallel
# module, so the import is guarded at module level: if it is unavailable the
# scan still returns a full risk assessment, just without indicators.
try:  # pragma: no cover - depends on parallel module availability
    from app.personas.extractors import extract_iocs as _extract_iocs
except Exception as exc:  # noqa: BLE001 - deliberate graceful degradation
    _extract_iocs = None
    logger.warning("IOC extractors unavailable: %s", exc)


def _extract(text: str) -> list[dict[str, Any]]:
    """Run the IOC extractor sweep, tolerating a missing extractor module."""
    if _extract_iocs is None:
        return []
    try:
        return list(_extract_iocs(text))
    except Exception as exc:  # noqa: BLE001 - never break the scan
        logger.warning("IOC extraction failed: %s", exc)
        return []


@router.post("/api/detect", response_model=DetectResponse)
def detect(request: DetectRequest) -> DetectResponse:
    """Scan user-supplied suspicious content and return a risk verdict."""
    text = (request.text or "").strip()
    if not text:
        raise HTTPException(
            status_code=422,
            detail={"error": {"code": "empty_text", "message": "請提供要分析的內容"}},
        )
    scorer = RiskScorer()
    assessment = scorer.assess(text)
    return DetectResponse(assessment=assessment, iocs=_extract(text))


@router.get("/api/detect/rules")
def list_rules() -> dict[str, Any]:
    """Return the rule catalogue for the UI."""
    engine = get_engine()
    by_dimension = {
        dimension: len(rules) for dimension, rules in engine.rules_by_dimension().items()
    }
    return {
        "rules": engine.catalogue_view(),
        "version": RULES_VERSION,
        "by_dimension": by_dimension,
    }


__all__ = ["router"]
