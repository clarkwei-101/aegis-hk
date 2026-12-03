"""Intelligence REST router: IOCs, entities, campaigns, alerts, evidence, dashboard."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session as OrmSession

from app.db.deps import get_db
from app.db.models import (
    Alert,
    Campaign,
    Entity,
    IOC,
    Message,
    Session,
    utcnow,
)
from app.db.schemas import (
    AlertOut,
    CampaignDetailResponse,
    CampaignOut,
    ChainVerification,
    DashboardStats,
    EntityOut,
    EvidenceOut,
    GraphOut,
    IOCOut,
    IOCVerifyResponse,
    SessionOut,
    TimelinePoint,
)
from app.intel import repo
from app.intel.campaigns import CampaignService
from app.intel.evidence import EvidenceChain, log_ioc_verified
from app.intel.graph import build_graph

router = APIRouter(prefix="/api", tags=["intel"])

#: Verification sources accepted by ``POST /api/iocs/{id}/verify``.
VERIFY_SOURCES = (
    "url_reputation",
    "operator_confirmation",
    "bank_confirmation",
    "exchange_confirmation",
)

#: Sources that count towards the triple-source promotion rule.
COUNTED_SOURCES = (
    "bot_capture",
    "url_reputation",
    "operator_confirmation",
    "bank_confirmation",
    "exchange_confirmation",
)

#: A promoting IOC needs this many *distinct* counted sources.
PROMOTION_THRESHOLD = 2

#: The authorised scope of each verification source.  The technical proposal
#: requires every piece of network intelligence to record the scope it was
#: obtained under, so a reader can tell what the source may and may not be
#: used to conclude.
SOURCE_DATA_SCOPES = {
    "bot_capture": "decoy_conversation",
    "url_reputation": "public_reputation",
    "operator_confirmation": "operator_supplied",
    "bank_confirmation": "authorised_partner",
    "exchange_confirmation": "authorised_partner",
}


def _not_found(message: str) -> JSONResponse:
    """Build the contract's 404 error envelope."""
    return JSONResponse(
        status_code=404,
        content={"error": {"code": "not_found", "message": message}},
    )


def _bad_request(code: str, message: str) -> JSONResponse:
    """Build a 400 error envelope."""
    return JSONResponse(
        status_code=400,
        content={"error": {"code": code, "message": message}},
    )


# ----------------------------------------------------------------------
# IOCs
# ----------------------------------------------------------------------


@router.get("/iocs", response_model=list[IOCOut])
def list_iocs(
    status: Optional[str] = Query(default=None),
    type: Optional[str] = Query(default=None),
    campaign_id: Optional[str] = Query(default=None),
    db: OrmSession = Depends(get_db),
) -> list[IOC]:
    """List IOCs filtered by status, type and campaign."""
    return repo.list_iocs(db, status=status, type=type, campaign_id=campaign_id)


@router.post("/iocs/{ioc_id}/verify", response_model=IOCVerifyResponse)
def verify_ioc(
    ioc_id: str,
    body: dict[str, Any],
    db: OrmSession = Depends(get_db),
) -> Any:
    """Register a verification source and promote under the triple-source rule."""
    ioc = repo.get_ioc(db, ioc_id)
    if ioc is None:
        return _not_found(f"IOC {ioc_id} not found")

    source = str(body.get("source") or "")
    if source not in VERIFY_SOURCES:
        return _bad_request(
            "invalid_source", f"source must be one of {', '.join(VERIFY_SOURCES)}"
        )

    sources = list(ioc.sources or [])
    if source not in sources:
        sources.append(source)
        ioc.sources = sources
    # The provenance fields record the *latest* supporting query: when was it
    # run, and under what authorised scope.  ``observed_at`` stays as the time
    # the indicator was seen in the wild.
    ioc.source = source
    ioc.query_time = utcnow()
    ioc.data_scope = SOURCE_DATA_SCOPES.get(source, ioc.data_scope or "operator_supplied")
    ioc.last_seen_at = utcnow()
    db.commit()
    db.refresh(ioc)

    counted = {s for s in sources if s in COUNTED_SOURCES}
    promoted = False
    alert: Optional[Alert] = None

    if ioc.status in ("captured", "verifying"):
        if len(counted) >= PROMOTION_THRESHOLD:
            promoted = True
            ioc.status = "verified"
            ioc.confidence = min(1.0, float(ioc.confidence or 0.0) + 0.2)
            db.commit()
            db.refresh(ioc)
            alert = repo.create_alert(
                db,
                level="L1",
                kind="ioc_verified",
                title=f"IOC 已核實：{ioc.label or ioc.value}",
                body=(
                    f"{ioc.type} `{ioc.value}` 已由 {len(counted)} 個獨立來源核實"
                    f"（{'、'.join(sorted(counted))}）。"
                ),
                ioc_id=ioc.id,
                entity_id=ioc.entity_id,
                campaign_id=ioc.campaign_id,
                session_id=ioc.session_id,
            )
            if ioc.session_id:
                session = db.get(Session, ioc.session_id)
                if session is not None:
                    session.verified_iocs = int(session.verified_iocs or 0) + 1
                    db.commit()
        else:
            ioc.status = "verifying"
            db.commit()
            db.refresh(ioc)

    log_ioc_verified(
        db,
        ioc_id=ioc.id,
        source=source,
        promoted=promoted,
        sources=sorted(counted),
        status=ioc.status,
    )

    return {
        "ioc": IOCOut.model_validate(ioc).model_dump(),
        "promoted": promoted,
        "alert": AlertOut.model_validate(alert).model_dump() if alert else None,
    }


# ----------------------------------------------------------------------
# entities
# ----------------------------------------------------------------------


@router.get("/entities", response_model=list[EntityOut])
def list_entities(
    type: Optional[str] = Query(default=None),
    campaign_id: Optional[str] = Query(default=None),
    db: OrmSession = Depends(get_db),
) -> list[Entity]:
    """List resolved entities."""
    return repo.list_entities(db, type=type, campaign_id=campaign_id)


@router.get("/entities/graph", response_model=GraphOut)
def entities_graph(db: OrmSession = Depends(get_db)) -> dict[str, Any]:
    """Return the force-directed entity graph."""
    return build_graph(db)


# ----------------------------------------------------------------------
# campaigns
# ----------------------------------------------------------------------


@router.get("/campaigns", response_model=list[CampaignOut])
def list_campaigns(
    status: Optional[str] = Query(default=None),
    typology: Optional[str] = Query(default=None),
    db: OrmSession = Depends(get_db),
) -> list[Campaign]:
    """List campaign dossiers."""
    return repo.list_campaigns(db, status=status, typology=typology)


@router.get("/campaigns/{campaign_id}", response_model=CampaignDetailResponse)
def get_campaign(
    campaign_id: str, db: OrmSession = Depends(get_db)
) -> Any:
    """Return a full campaign dossier."""
    try:
        payload = CampaignService(db).dossier(campaign_id)
    except KeyError:
        return _not_found(f"Campaign {campaign_id} not found")
    return {
        "campaign": CampaignOut.model_validate(payload["campaign"]).model_dump(),
        "entities": [
            EntityOut.model_validate(e).model_dump() for e in payload["entities"]
        ],
        "iocs": [IOCOut.model_validate(i).model_dump() for i in payload["iocs"]],
        "sessions": [
            SessionOut.model_validate(s).model_dump() for s in payload["sessions"]
        ],
        "evidence": [
            EvidenceOut.model_validate(e).model_dump() for e in payload["evidence"]
        ],
    }


@router.post("/campaigns/{campaign_id}/signoff")
def signoff_campaign(
    campaign_id: str,
    body: dict[str, Any],
    db: OrmSession = Depends(get_db),
) -> Any:
    """Record an analyst sign-off on a dossier."""
    analyst = str(body.get("analyst") or "").strip()
    if not analyst:
        return _bad_request("invalid_analyst", "analyst is required")
    try:
        campaign = CampaignService(db).signoff(campaign_id, analyst)
    except KeyError:
        return _not_found(f"Campaign {campaign_id} not found")
    return {"campaign": CampaignOut.model_validate(campaign).model_dump()}


# ----------------------------------------------------------------------
# alerts
# ----------------------------------------------------------------------


@router.get("/alerts", response_model=list[AlertOut])
def list_alerts(
    level: Optional[str] = Query(default=None),
    acknowledged: Optional[bool] = Query(default=None),
    db: OrmSession = Depends(get_db),
) -> list[Alert]:
    """List alerts newest first."""
    return repo.list_alerts(db, level=level, acknowledged=acknowledged)


@router.post("/alerts/{alert_id}/acknowledge")
def acknowledge_alert(alert_id: str, db: OrmSession = Depends(get_db)) -> Any:
    """Acknowledge an alert."""
    alert = repo.get_alert(db, alert_id)
    if alert is None:
        return _not_found(f"Alert {alert_id} not found")
    alert.acknowledged = True
    db.commit()
    db.refresh(alert)
    return {"alert": AlertOut.model_validate(alert).model_dump()}


# ----------------------------------------------------------------------
# evidence
# ----------------------------------------------------------------------


@router.get("/evidence", response_model=list[EvidenceOut])
def list_evidence(
    event_type: Optional[str] = Query(default=None),
    limit: Optional[int] = Query(default=None, ge=1, le=1000),
    db: OrmSession = Depends(get_db),
) -> list[dict[str, Any]]:
    """List evidence records newest first."""
    rows = repo.list_evidence(db, event_type=event_type, limit=limit)
    return [EvidenceOut.model_validate(row).model_dump() for row in rows]


@router.get("/evidence/verify", response_model=ChainVerification)
def verify_evidence(db: OrmSession = Depends(get_db)) -> dict[str, Any]:
    """Verify the integrity of the evidence hash chain."""
    return EvidenceChain(db).verify_chain()


# ----------------------------------------------------------------------
# dashboard
# ----------------------------------------------------------------------


@router.get("/dashboard/stats", response_model=DashboardStats)
def dashboard_stats(db: OrmSession = Depends(get_db)) -> dict[str, Any]:
    """Aggregate operational statistics for the dashboard."""
    total_sessions = _count(db, Session)
    active_sessions = int(
        db.execute(
            select(func.count()).select_from(Session).where(Session.status == "active")
        ).scalar_one()
    )
    total_iocs = _count(db, IOC)
    verified_iocs = int(
        db.execute(
            select(func.count()).select_from(IOC).where(IOC.status == "verified")
        ).scalar_one()
    )
    total_entities = _count(db, Entity)
    active_campaigns = int(
        db.execute(
            select(func.count())
            .select_from(Campaign)
            .where(Campaign.status.in_(("active", "monitoring")))
        ).scalar_one()
    )

    time_burned = float(
        db.execute(
            select(func.coalesce(func.sum(Campaign.time_burned_minutes), 0.0))
        ).scalar_one()
    )

    latencies = [
        int(m.latency_ms)
        for m in db.execute(select(Message)).scalars().all()
        if m.latency_ms is not None
    ]
    avg_latency = int(round(sum(latencies) / len(latencies))) if latencies else 0

    risk_distribution: dict[str, int] = {"low": 0, "medium": 0, "high": 0}
    for row in db.execute(
        select(Session.risk_level, func.count()).group_by(Session.risk_level)
    ).all():
        key = str(row[0] or "low")
        risk_distribution[key] = risk_distribution.get(key, 0) + int(row[1])

    typology_distribution: dict[str, int] = {}
    for row in db.execute(
        select(Session.typology, func.count()).group_by(Session.typology)
    ).all():
        key = str(row[0] or "other")
        typology_distribution[key] = typology_distribution.get(key, 0) + int(row[1])

    ioc_type_distribution: dict[str, int] = {}
    for row in db.execute(select(IOC.type, func.count()).group_by(IOC.type)).all():
        key = str(row[0] or "unknown")
        ioc_type_distribution[key] = ioc_type_distribution.get(key, 0) + int(row[1])

    timeline: list[TimelinePoint] = []
    session_days: dict[str, int] = {}
    for session in db.execute(select(Session)).scalars().all():
        if session.created_at is not None:
            key = session.created_at.strftime("%Y-%m-%d")
            session_days[key] = session_days.get(key, 0) + 1
    ioc_days: dict[str, int] = {}
    for ioc in db.execute(select(IOC)).scalars().all():
        if ioc.first_seen_at is not None:
            key = ioc.first_seen_at.strftime("%Y-%m-%d")
            ioc_days[key] = ioc_days.get(key, 0) + 1
    for date in sorted(set(session_days) | set(ioc_days)):
        timeline.append(
            TimelinePoint(
                date=date,
                sessions=session_days.get(date, 0),
                iocs=ioc_days.get(date, 0),
            )
        )

    return {
        "total_sessions": total_sessions,
        "active_sessions": active_sessions,
        "total_iocs": total_iocs,
        "verified_iocs": verified_iocs,
        "total_entities": total_entities,
        "active_campaigns": active_campaigns,
        "time_burned_minutes": round(time_burned, 1),
        "avg_response_latency_ms": avg_latency,
        "risk_distribution": risk_distribution,
        "typology_distribution": typology_distribution,
        "ioc_type_distribution": ioc_type_distribution,
        "timeline": [p.model_dump() for p in timeline],
    }


def _count(db: OrmSession, model: type) -> int:
    """Count rows of ``model``."""
    return int(db.execute(select(func.count()).select_from(model)).scalar_one())
