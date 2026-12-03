"""CRUD repository layer over the Aegis ORM models.

Every helper accepts a live ORM session and returns ORM rows, so callers
can keep using the ORM for richer queries while the REST layer serialises
through :mod:`app.db.schemas`.
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session as OrmSession

from app.db.models import (
    Alert,
    Campaign,
    Entity,
    Evidence,
    IOC,
    Message,
    Session,
    utcnow,
)
from app.intel.evidence import EvidenceChain

# ----------------------------------------------------------------------
# identifiers
# ----------------------------------------------------------------------


def new_session_id() -> str:
    """Return a fresh ``s_`` prefixed identifier."""
    return f"s_{uuid.uuid4().hex[:12]}"


def new_message_id() -> str:
    """Return a fresh ``m_`` prefixed identifier."""
    return f"m_{uuid.uuid4().hex[:12]}"


def new_ioc_id() -> str:
    """Return a fresh ``ioc_`` prefixed identifier."""
    return f"ioc_{uuid.uuid4().hex[:12]}"


def new_entity_id() -> str:
    """Return a fresh ``e_`` prefixed identifier."""
    return f"e_{uuid.uuid4().hex[:12]}"


def new_campaign_id() -> str:
    """Return a fresh ``cmp_`` prefixed identifier."""
    return f"cmp_{uuid.uuid4().hex[:12]}"


def new_alert_id() -> str:
    """Return a fresh ``al_`` prefixed identifier."""
    return f"al_{uuid.uuid4().hex[:12]}"


def sha256_of(value: str) -> str:
    """Hex sha256 of ``value`` (used for IOC and campaign fingerprints)."""
    return hashlib.sha256((value or "").encode("utf-8")).hexdigest()


# ----------------------------------------------------------------------
# sessions
# ----------------------------------------------------------------------


def create_session(
    db: OrmSession,
    *,
    id: Optional[str] = None,
    channel: str = "web",
    persona_id: Optional[str] = None,
    persona_name: Optional[str] = None,
    status: str = "active",
    typology: Optional[str] = None,
    scenario_id: Optional[str] = None,
    summary: Optional[str] = None,
    risk_score: int = 0,
    risk_level: str = "low",
) -> Session:
    """Insert a new conversation session and return it."""
    now = utcnow()
    row = Session(
        id=id or new_session_id(),
        channel=channel,
        persona_id=persona_id,
        persona_name=persona_name,
        status=status,
        created_at=now,
        last_message_at=now,
        message_count=0,
        risk_score=risk_score,
        risk_level=risk_level,
        typology=typology,
        iocs_found=0,
        verified_iocs=0,
        summary=summary,
        scenario_id=scenario_id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def get_session(db: OrmSession, session_id: str) -> Optional[Session]:
    """Fetch one session by id, or ``None``."""
    return db.get(Session, session_id)


def list_sessions(
    db: OrmSession,
    *,
    status: Optional[str] = None,
    limit: Optional[int] = None,
) -> list[Session]:
    """List sessions, newest first, optionally filtered by status."""
    stmt = select(Session).order_by(Session.created_at.desc())
    if status:
        stmt = stmt.where(Session.status == status)
    if limit:
        stmt = stmt.limit(limit)
    return list(db.execute(stmt).scalars().all())


def update_session(db: OrmSession, session_id: str, **fields: Any) -> Optional[Session]:
    """Update arbitrary session columns and persist."""
    row = db.get(Session, session_id)
    if row is None:
        return None
    for key, value in fields.items():
        if hasattr(row, key):
            setattr(row, key, value)
    db.commit()
    db.refresh(row)
    return row


# ----------------------------------------------------------------------
# messages
# ----------------------------------------------------------------------


def add_message(
    db: OrmSession,
    *,
    session_id: str,
    role: str = "fraudster",
    channel: str = "web",
    text: str = "",
    latency_ms: Optional[int] = None,
    extracted_iocs: Optional[list[str]] = None,
    metadata: Optional[dict[str, Any]] = None,
    id: Optional[str] = None,
    created_at: Optional[datetime] = None,
) -> Message:
    """Insert a chat message and bump the parent session counters."""
    now = created_at or utcnow()
    row = Message(
        id=id or new_message_id(),
        session_id=session_id,
        role=role,
        channel=channel,
        text=text,
        created_at=now,
        extracted_iocs=list(extracted_iocs or []),
        latency_ms=latency_ms,
        metadata_=dict(metadata or {}),
    )
    db.add(row)
    parent = db.get(Session, session_id)
    if parent is not None:
        parent.message_count = int(parent.message_count or 0) + 1
        parent.last_message_at = now
    db.commit()
    db.refresh(row)
    return row


def list_messages(db: OrmSession, session_id: str) -> list[Message]:
    """List all messages of a session in chronological order."""
    stmt = (
        select(Message)
        .where(Message.session_id == session_id)
        .order_by(Message.created_at.asc())
    )
    return list(db.execute(stmt).scalars().all())


# ----------------------------------------------------------------------
# IOCs
# ----------------------------------------------------------------------


def create_ioc(
    db: OrmSession,
    *,
    id: Optional[str] = None,
    type: str,
    value: str,
    normalized_value: str,
    label: Optional[str] = None,
    status: str = "captured",
    confidence: float = 0.5,
    session_id: Optional[str] = None,
    message_id: Optional[str] = None,
    evidence_span: Optional[str] = None,
    evidence_message_id: Optional[str] = None,
    sources: Optional[list[str]] = None,
    source: str = "bot_capture",
    observed_at: Optional[datetime] = None,
    query_time: Optional[datetime] = None,
    data_scope: str = "decoy_conversation",
    entity_id: Optional[str] = None,
    campaign_id: Optional[str] = None,
    sha256: Optional[str] = None,
) -> IOC:
    """Insert an IOC row and return it."""
    now = utcnow()
    row = IOC(
        id=id or new_ioc_id(),
        type=type,
        value=value,
        normalized_value=normalized_value,
        label=label,
        first_seen_at=now,
        last_seen_at=now,
        status=status,
        confidence=confidence,
        session_id=session_id,
        message_id=message_id,
        evidence_span=evidence_span,
        evidence_message_id=evidence_message_id,
        sources=list(sources or []),
        source=source or "bot_capture",
        observed_at=observed_at or now,
        query_time=query_time or now,
        data_scope=data_scope or "decoy_conversation",
        entity_id=entity_id,
        campaign_id=campaign_id,
        sha256=sha256 or sha256_of(normalized_value),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def get_ioc(db: OrmSession, ioc_id: str) -> Optional[IOC]:
    """Fetch one IOC by id, or ``None``."""
    return db.get(IOC, ioc_id)


def list_iocs(
    db: OrmSession,
    *,
    status: Optional[str] = None,
    type: Optional[str] = None,
    campaign_id: Optional[str] = None,
    session_id: Optional[str] = None,
    entity_id: Optional[str] = None,
    limit: Optional[int] = None,
) -> list[IOC]:
    """List IOCs filtered by any combination of the supported filters."""
    stmt = select(IOC).order_by(IOC.last_seen_at.desc())
    if status:
        stmt = stmt.where(IOC.status == status)
    if type:
        stmt = stmt.where(IOC.type == type)
    if campaign_id:
        stmt = stmt.where(IOC.campaign_id == campaign_id)
    if session_id:
        stmt = stmt.where(IOC.session_id == session_id)
    if entity_id:
        stmt = stmt.where(IOC.entity_id == entity_id)
    if limit:
        stmt = stmt.limit(limit)
    return list(db.execute(stmt).scalars().all())


def update_ioc(db: OrmSession, ioc_id: str, **fields: Any) -> Optional[IOC]:
    """Update arbitrary IOC columns and persist."""
    row = db.get(IOC, ioc_id)
    if row is None:
        return None
    for key, value in fields.items():
        if hasattr(row, key):
            setattr(row, key, value)
    db.commit()
    db.refresh(row)
    return row


# ----------------------------------------------------------------------
# entities
# ----------------------------------------------------------------------


def create_entity(
    db: OrmSession,
    *,
    id: Optional[str] = None,
    type: str,
    value: str,
    label: Optional[str] = None,
    aliases: Optional[list[str]] = None,
    confidence: float = 0.5,
    threat_level: str = "low",
    campaign_ids: Optional[list[str]] = None,
    ioc_ids: Optional[list[str]] = None,
    sources: Optional[list[str]] = None,
) -> Entity:
    """Insert an entity node and return it."""
    now = utcnow()
    row = Entity(
        id=id or new_entity_id(),
        type=type,
        value=value,
        label=label,
        aliases=list(aliases or []),
        confidence=confidence,
        first_seen_at=now,
        last_seen_at=now,
        campaign_ids=list(campaign_ids or []),
        ioc_ids=list(ioc_ids or []),
        threat_level=threat_level,
        sources=list(sources or []),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def get_entity(db: OrmSession, entity_id: str) -> Optional[Entity]:
    """Fetch one entity by id, or ``None``."""
    return db.get(Entity, entity_id)


def list_entities(
    db: OrmSession,
    *,
    type: Optional[str] = None,
    campaign_id: Optional[str] = None,
    limit: Optional[int] = None,
) -> list[Entity]:
    """List entities, optionally filtered by type or campaign."""
    stmt = select(Entity).order_by(Entity.last_seen_at.desc())
    if type:
        stmt = stmt.where(Entity.type == type)
    if limit:
        stmt = stmt.limit(limit)
    rows = list(db.execute(stmt).scalars().all())
    if campaign_id:
        rows = [r for r in rows if campaign_id in (r.campaign_ids or [])]
    return rows


def update_entity(db: OrmSession, entity_id: str, **fields: Any) -> Optional[Entity]:
    """Update arbitrary entity columns and persist."""
    row = db.get(Entity, entity_id)
    if row is None:
        return None
    for key, value in fields.items():
        if hasattr(row, key):
            setattr(row, key, value)
    db.commit()
    db.refresh(row)
    return row


# ----------------------------------------------------------------------
# campaigns
# ----------------------------------------------------------------------


def create_campaign(
    db: OrmSession,
    *,
    id: Optional[str] = None,
    name: str,
    typology: str = "other",
    status: str = "active",
    threat_level: str = "low",
    script_summary: Optional[str] = None,
    funnel_topology: Optional[str] = None,
    geography: Optional[str] = None,
    victim_profile: Optional[str] = None,
    session_ids: Optional[list[str]] = None,
    entity_ids: Optional[list[str]] = None,
    ioc_ids: Optional[list[str]] = None,
) -> Campaign:
    """Insert a campaign dossier and return it."""
    now = utcnow()
    fingerprint = sha256_of(
        "|".join(sorted(session_ids or []) + sorted(entity_ids or [])) or name
    )
    row = Campaign(
        id=id or new_campaign_id(),
        name=name,
        typology=typology,
        status=status,
        threat_level=threat_level,
        created_at=now,
        updated_at=now,
        session_ids=list(session_ids or []),
        entity_ids=list(entity_ids or []),
        ioc_ids=list(ioc_ids or []),
        script_summary=script_summary,
        funnel_topology=funnel_topology,
        geography=geography,
        victim_profile=victim_profile,
        analyst_signoff=False,
        analyst_signoff_by=None,
        time_burned_minutes=0.0,
        sha256=fingerprint,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def get_campaign(db: OrmSession, campaign_id: str) -> Optional[Campaign]:
    """Fetch one campaign by id, or ``None``."""
    return db.get(Campaign, campaign_id)


def list_campaigns(
    db: OrmSession,
    *,
    status: Optional[str] = None,
    typology: Optional[str] = None,
    limit: Optional[int] = None,
) -> list[Campaign]:
    """List campaigns, newest first."""
    stmt = select(Campaign).order_by(Campaign.updated_at.desc())
    if status:
        stmt = stmt.where(Campaign.status == status)
    if typology:
        stmt = stmt.where(Campaign.typology == typology)
    if limit:
        stmt = stmt.limit(limit)
    return list(db.execute(stmt).scalars().all())


def update_campaign(db: OrmSession, campaign_id: str, **fields: Any) -> Optional[Campaign]:
    """Update arbitrary campaign columns and persist."""
    row = db.get(Campaign, campaign_id)
    if row is None:
        return None
    for key, value in fields.items():
        if hasattr(row, key):
            setattr(row, key, value)
    db.commit()
    db.refresh(row)
    return row


# ----------------------------------------------------------------------
# alerts
# ----------------------------------------------------------------------


def create_alert(
    db: OrmSession,
    *,
    id: Optional[str] = None,
    level: str = "L1",
    kind: str = "generic",
    title: str = "",
    body: Optional[str] = None,
    ioc_id: Optional[str] = None,
    entity_id: Optional[str] = None,
    campaign_id: Optional[str] = None,
    session_id: Optional[str] = None,
    acknowledged: bool = False,
) -> Alert:
    """Insert an operator alert and return it."""
    row = Alert(
        id=id or new_alert_id(),
        level=level,
        kind=kind,
        title=title,
        body=body,
        ioc_id=ioc_id,
        entity_id=entity_id,
        campaign_id=campaign_id,
        session_id=session_id,
        created_at=utcnow(),
        acknowledged=acknowledged,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def get_alert(db: OrmSession, alert_id: str) -> Optional[Alert]:
    """Fetch one alert by id, or ``None``."""
    return db.get(Alert, alert_id)


def list_alerts(
    db: OrmSession,
    *,
    level: Optional[str] = None,
    acknowledged: Optional[bool] = None,
    campaign_id: Optional[str] = None,
    limit: Optional[int] = None,
) -> list[Alert]:
    """List alerts newest first."""
    stmt = select(Alert).order_by(Alert.created_at.desc())
    if level:
        stmt = stmt.where(Alert.level == level)
    if acknowledged is not None:
        stmt = stmt.where(Alert.acknowledged == acknowledged)
    if campaign_id:
        stmt = stmt.where(Alert.campaign_id == campaign_id)
    if limit:
        stmt = stmt.limit(limit)
    return list(db.execute(stmt).scalars().all())


def update_alert(db: OrmSession, alert_id: str, **fields: Any) -> Optional[Alert]:
    """Update arbitrary alert columns and persist."""
    row = db.get(Alert, alert_id)
    if row is None:
        return None
    for key, value in fields.items():
        if hasattr(row, key):
            setattr(row, key, value)
    db.commit()
    db.refresh(row)
    return row


# ----------------------------------------------------------------------
# evidence
# ----------------------------------------------------------------------


def append_evidence(
    db: OrmSession,
    event_type: str,
    entity_ref_type: str,
    entity_ref_id: str,
    payload: Optional[dict[str, Any]] = None,
) -> Evidence:
    """Append one record to the tamper-evident chain."""
    return EvidenceChain(db).append(
        event_type=event_type,
        entity_ref_type=entity_ref_type,
        entity_ref_id=entity_ref_id,
        payload=payload,
    )


def list_evidence(
    db: OrmSession,
    *,
    event_type: Optional[str] = None,
    entity_ref_type: Optional[str] = None,
    entity_ref_id: Optional[str] = None,
    limit: Optional[int] = None,
) -> list[Evidence]:
    """List evidence records newest first."""
    stmt = select(Evidence).order_by(Evidence.seq.desc())
    if event_type:
        stmt = stmt.where(Evidence.event_type == event_type)
    if entity_ref_type:
        stmt = stmt.where(Evidence.entity_ref_type == entity_ref_type)
    if entity_ref_id:
        stmt = stmt.where(Evidence.entity_ref_id == entity_ref_id)
    if limit:
        stmt = stmt.limit(limit)
    return list(db.execute(stmt).scalars().all())


def count_rows(db: OrmSession, model: type) -> int:
    """Count rows of ``model`` — handy for dashboard stats."""
    return int(db.execute(select(func.count()).select_from(model)).scalar_one())


def delete_all(db: OrmSession) -> None:
    """Delete every row from every table (demo reset helper)."""
    for model in (Evidence, Alert, Campaign, Entity, IOC, Message, Session):
        db.execute(delete(model))
    db.commit()
