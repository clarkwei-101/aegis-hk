"""SQLAlchemy ORM models for the Aegis HK intelligence layer.

Column names mirror the field names published in ``docs/API_CONTRACT.md``
exactly (snake_case throughout), so ORM rows serialise straight onto the
wire without an alias layer.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utcnow() -> datetime:
    """Return the current UTC time as a naive datetime (SQLite friendly)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    """Declarative base for every Aegis table."""

    type_annotation_map = {dict[str, Any]: JSON, list[str]: JSON}


class Session(Base):
    """A single fraud conversation tracked by the platform."""

    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    channel: Mapped[str] = mapped_column(String(32), default="web")
    persona_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    persona_name: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_message_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    message_count: Mapped[int] = mapped_column(Integer, default=0)
    risk_score: Mapped[int] = mapped_column(Integer, default=0)
    risk_level: Mapped[str] = mapped_column(String(16), default="low")
    typology: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    iocs_found: Mapped[int] = mapped_column(Integer, default=0)
    verified_iocs: Mapped[int] = mapped_column(Integer, default=0)
    summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    scenario_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    __table_args__ = (Index("ix_sessions_status", "status"),)


class Message(Base):
    """A single chat turn (fraudster / persona / analyst)."""

    __tablename__ = "messages"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    session_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("sessions.id", ondelete="CASCADE")
    )
    role: Mapped[str] = mapped_column(String(32), default="fraudster")
    channel: Mapped[str] = mapped_column(String(32), default="web")
    text: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    extracted_iocs: Mapped[list[str]] = mapped_column(JSON, default=list)
    latency_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    metadata_: Mapped[dict[str, Any]] = mapped_column("metadata", JSON, default=dict)

    __table_args__ = (Index("ix_messages_session_created", "session_id", "created_at"),)


class IOC(Base):
    """An indicator of compromise extracted from a conversation."""

    __tablename__ = "iocs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    type: Mapped[str] = mapped_column(String(32), index=True)
    value: Mapped[str] = mapped_column(Text)
    normalized_value: Mapped[str] = mapped_column(Text, default="")
    label: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    status: Mapped[str] = mapped_column(String(32), default="captured")
    confidence: Mapped[float] = mapped_column(Float, default=0.5)
    session_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    message_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    evidence_span: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    evidence_message_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    sources: Mapped[list[str]] = mapped_column(JSON, default=list)
    entity_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    campaign_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    sha256: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    # -- provenance ---------------------------------------------------------
    # The technical proposal requires every piece of network intelligence to
    # record where it came from and what it may not be used to conclude
    # ("不可直接推断").  Without these, an indicator is an assertion; with
    # them it is evidence that can be defended in front of a court.
    #: Where this indicator was observed — e.g. "bot_capture" (decoy chat),
    #: "url_reputation" (public reputation lookup), "operator_confirmation".
    source: Mapped[str] = mapped_column(String(64), default="bot_capture", index=True)
    #: When the indicator was observed in the wild (not when it was stored).
    observed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, default=utcnow)
    #: When the supporting query ran — distinct from ``observed_at``.
    query_time: Mapped[Optional[datetime]] = mapped_column(DateTime, default=utcnow)
    #: The authorised scope of the underlying query, e.g.
    #: "decoy_conversation", "public_reputation", "operator_supplied".
    data_scope: Mapped[str] = mapped_column(String(64), default="decoy_conversation")

    __table_args__ = (
        Index("ix_iocs_normalized_value", "normalized_value"),
        Index("ix_iocs_status", "status"),
        Index("ix_iocs_campaign_id", "campaign_id"),
    )


class Entity(Base):
    """L2 node of the entity graph — one real-world thing behind many IOCs."""

    __tablename__ = "entities"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    type: Mapped[str] = mapped_column(String(32))
    value: Mapped[str] = mapped_column(Text)
    label: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    aliases: Mapped[list[str]] = mapped_column(JSON, default=list)
    confidence: Mapped[float] = mapped_column(Float, default=0.5)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    campaign_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    ioc_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    threat_level: Mapped[str] = mapped_column(String(16), default="low")
    sources: Mapped[list[str]] = mapped_column(JSON, default=list)

    __table_args__ = (Index("ix_entities_type", "type"),)


class Campaign(Base):
    """L3 dossier grouping sessions, entities and IOCs behind one scam ring."""

    __tablename__ = "campaigns"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    typology: Mapped[str] = mapped_column(String(64), default="other")
    status: Mapped[str] = mapped_column(String(32), default="active")
    threat_level: Mapped[str] = mapped_column(String(16), default="low")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    session_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    entity_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    ioc_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    script_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    funnel_topology: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    geography: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    victim_profile: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    analyst_signoff: Mapped[bool] = mapped_column(Boolean, default=False)
    analyst_signoff_by: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    time_burned_minutes: Mapped[float] = mapped_column(Float, default=0.0)
    sha256: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    __table_args__ = (Index("ix_campaigns_status", "status"),)


class Alert(Base):
    """Real-time operator alert raised by the intelligence layer."""

    __tablename__ = "alerts"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    level: Mapped[str] = mapped_column(String(8), default="L1")
    kind: Mapped[str] = mapped_column(String(64), default="generic")
    title: Mapped[str] = mapped_column(String(255), default="")
    body: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    ioc_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    entity_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    campaign_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    session_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    acknowledged: Mapped[bool] = mapped_column(Boolean, default=False)

    __table_args__ = (Index("ix_alerts_created_at", "created_at"),)


class Evidence(Base):
    """Tamper-evident audit record; each row hashes its predecessor."""

    __tablename__ = "evidence"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    seq: Mapped[int] = mapped_column(Integer, default=0)
    event_type: Mapped[str] = mapped_column(String(64), default="generic")
    entity_ref_type: Mapped[str] = mapped_column(String(32), default="session")
    entity_ref_id: Mapped[str] = mapped_column(String(64), default="")
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    previous_hash: Mapped[str] = mapped_column(String(64), default="0" * 64)
    hash: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    __table_args__ = (Index("ix_evidence_seq", "seq"),)
