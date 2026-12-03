# -*- coding: utf-8 -*-
"""Pydantic schemas for the Aegis HK detection stack."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class RuleHit(BaseModel):
    """A single rule match with its verbatim evidence."""

    rule: str
    evidence: str
    span: str = ""
    severity: int = 1
    dimension: str = "linguistic"
    name_zh: str = ""
    explanation_zh: str = ""
    category: str = ""
    typology_hints: list[str] = Field(default_factory=list)


class RiskComponents(BaseModel):
    """The four risk components that feed the fusion formula."""

    text_risk: int = 0
    behavior_risk: int = 0
    url_risk: int = 0
    history_risk: int = 0


class RiskAssessment(BaseModel):
    """The unified risk verdict for a piece of suspicious content."""

    score: int = 0
    level: str = "low"
    components: RiskComponents = Field(default_factory=RiskComponents)
    typology: str = "other"
    typology_confidence: float = 0.0
    typology_multi_label: list[str] = Field(default_factory=list)
    rule_hits: list[RuleHit] = Field(default_factory=list)
    llm_summary: str | None = None
    llm_model: str | None = None
    explanation: str = ""
    recommendation: str = ""
    model_version: str = ""
    created_at: str = Field(default_factory=_utcnow)


class DetectRequest(BaseModel):
    """Request body for the user-facing scan endpoint."""

    text: str = ""
    source: str = "sms"
    phone: str | None = None


class DetectResponse(BaseModel):
    """Response body for the user-facing scan endpoint."""

    assessment: RiskAssessment
    iocs: list[dict[str, Any]] = Field(default_factory=list)


__all__ = [
    "DetectRequest",
    "DetectResponse",
    "RiskAssessment",
    "RiskComponents",
    "RuleHit",
]
