"""Pydantic v2 response schemas mirroring ``docs/API_CONTRACT.md``.

Every model uses ``from_attributes`` so ORM rows serialise directly, and
timestamps are emitted as UTC ISO-8601 with a trailing ``Z``.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_serializer


def iso_z(value: Optional[datetime]) -> Optional[str]:
    """Format a naive/aware datetime as UTC ISO-8601 with a ``Z`` suffix."""
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class BaseSchema(BaseModel):
    """Common configuration for every response schema."""

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class SessionOut(BaseSchema):
    id: str
    channel: str
    persona_id: Optional[str] = None
    persona_name: Optional[str] = None
    status: str
    created_at: Optional[datetime] = None
    last_message_at: Optional[datetime] = None
    message_count: int = 0
    risk_score: int = 0
    risk_level: str = "low"
    typology: Optional[str] = None
    iocs_found: int = 0
    verified_iocs: int = 0
    summary: Optional[str] = None
    scenario_id: Optional[str] = None

    @field_serializer("created_at", "last_message_at")
    def _ser_ts(self, value: Optional[datetime]) -> Optional[str]:
        return iso_z(value)


class MessageOut(BaseSchema):
    id: str
    session_id: str
    role: str
    channel: str
    text: str
    created_at: Optional[datetime] = None
    extracted_iocs: list[str] = Field(default_factory=list)
    latency_ms: Optional[int] = None
    metadata: dict[str, Any] = Field(
        default_factory=dict,
        validation_alias=AliasChoices("metadata", "metadata_"),
        serialization_alias="metadata",
    )

    @field_serializer("created_at")
    def _ser_ts(self, value: Optional[datetime]) -> Optional[str]:
        return iso_z(value)


class IOCOut(BaseSchema):
    id: str
    type: str
    value: str
    normalized_value: str
    label: Optional[str] = None
    first_seen_at: Optional[datetime] = None
    last_seen_at: Optional[datetime] = None
    status: str
    confidence: float = 0.0
    session_id: Optional[str] = None
    message_id: Optional[str] = None
    evidence_span: Optional[str] = None
    evidence_message_id: Optional[str] = None
    sources: list[str] = Field(default_factory=list)
    source: Optional[str] = None
    observed_at: Optional[datetime] = None
    query_time: Optional[datetime] = None
    data_scope: Optional[str] = None
    entity_id: Optional[str] = None
    campaign_id: Optional[str] = None
    sha256: Optional[str] = None

    @field_serializer("first_seen_at", "last_seen_at", "observed_at", "query_time")
    def _ser_ts(self, value: Optional[datetime]) -> Optional[str]:
        return iso_z(value)


class EntityOut(BaseSchema):
    id: str
    type: str
    value: str
    label: Optional[str] = None
    aliases: list[str] = Field(default_factory=list)
    confidence: float = 0.0
    first_seen_at: Optional[datetime] = None
    last_seen_at: Optional[datetime] = None
    campaign_ids: list[str] = Field(default_factory=list)
    ioc_ids: list[str] = Field(default_factory=list)
    threat_level: str = "low"
    sources: list[str] = Field(default_factory=list)

    @field_serializer("first_seen_at", "last_seen_at")
    def _ser_ts(self, value: Optional[datetime]) -> Optional[str]:
        return iso_z(value)


class CampaignOut(BaseSchema):
    id: str
    name: str
    typology: str
    status: str
    threat_level: str
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    session_ids: list[str] = Field(default_factory=list)
    entity_ids: list[str] = Field(default_factory=list)
    ioc_ids: list[str] = Field(default_factory=list)
    script_summary: Optional[str] = None
    funnel_topology: Optional[str] = None
    geography: Optional[str] = None
    victim_profile: Optional[str] = None
    analyst_signoff: bool = False
    analyst_signoff_by: Optional[str] = None
    time_burned_minutes: float = 0.0
    sha256: Optional[str] = None

    @field_serializer("created_at", "updated_at")
    def _ser_ts(self, value: Optional[datetime]) -> Optional[str]:
        return iso_z(value)


class AlertOut(BaseSchema):
    id: str
    level: str
    kind: str
    title: str
    body: Optional[str] = None
    ioc_id: Optional[str] = None
    entity_id: Optional[str] = None
    campaign_id: Optional[str] = None
    session_id: Optional[str] = None
    created_at: Optional[datetime] = None
    acknowledged: bool = False

    @field_serializer("created_at")
    def _ser_ts(self, value: Optional[datetime]) -> Optional[str]:
        return iso_z(value)


class EvidenceOut(BaseSchema):
    id: str
    seq: int
    event_type: str
    entity_ref_type: str
    entity_ref_id: str
    payload: dict[str, Any] = Field(default_factory=dict)
    previous_hash: str
    hash: str
    created_at: Optional[datetime] = None

    @field_serializer("created_at")
    def _ser_ts(self, value: Optional[datetime]) -> Optional[str]:
        return iso_z(value)


class GraphNode(BaseSchema):
    id: str
    label: str
    type: str
    group: str
    value: str
    confidence: float = 0.0
    threat_level: str = "low"
    campaign_ids: list[str] = Field(default_factory=list)
    ioc_count: int = 0


class GraphEdge(BaseSchema):
    source: str
    target: str
    label: str
    kind: str


class GraphOut(BaseSchema):
    nodes: list[GraphNode] = Field(default_factory=list)
    edges: list[GraphEdge] = Field(default_factory=list)


class VerifyIOCRequest(BaseSchema):
    source: str


class SignoffRequest(BaseSchema):
    analyst: str


class IOCVerifyResponse(BaseSchema):
    ioc: IOCOut
    promoted: bool
    alert: Optional[AlertOut] = None


class CampaignDetailResponse(BaseSchema):
    campaign: CampaignOut
    entities: list[EntityOut] = Field(default_factory=list)
    iocs: list[IOCOut] = Field(default_factory=list)
    sessions: list[SessionOut] = Field(default_factory=list)
    evidence: list[EvidenceOut] = Field(default_factory=list)


class ChainVerification(BaseSchema):
    valid: bool
    broken_at: Optional[str] = None
    checked: int = 0


class TimelinePoint(BaseSchema):
    date: str
    sessions: int = 0
    iocs: int = 0


class DashboardStats(BaseSchema):
    total_sessions: int = 0
    active_sessions: int = 0
    total_iocs: int = 0
    verified_iocs: int = 0
    total_entities: int = 0
    active_campaigns: int = 0
    time_burned_minutes: float = 0.0
    avg_response_latency_ms: int = 0
    risk_distribution: dict[str, int] = Field(default_factory=dict)
    typology_distribution: dict[str, int] = Field(default_factory=dict)
    ioc_type_distribution: dict[str, int] = Field(default_factory=dict)
    timeline: list[TimelinePoint] = Field(default_factory=list)


class ErrorBody(BaseSchema):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorBody
