"""L3 campaign dossiers — grouping sessions into scam campaigns.

A *campaign* is the investigator-facing unit of work: it bundles the
sessions that shared a typology and overlapping entities, the entities
and IOCs behind them, and the evidence trail that proves it.
"""

from __future__ import annotations

import hashlib
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession

from app.db.models import Campaign, Entity, IOC, Session, utcnow
from app.intel import repo

#: Human readable labels for the contract's typology enum.
TYPOLOGY_LABELS = {
    "impersonation_support": "冒充客服",
    "guess_who": "猜心好友",
    "impersonation_officer": "冒充執法人員",
    "fake_platform_advisor": "假投資平台顧問",
    "job_task": "兼職刷單",
    "escort": "應召",
    "loan_credit_card": "貸款/信用卡",
    "investment": "投資",
    "other": "其他",
}


def typology_label(typology: Optional[str]) -> str:
    """Return the Chinese label for a typology key."""
    if not typology:
        return "未知"
    return TYPOLOGY_LABELS.get(typology, typology)


def _session_duration_minutes(session: Session) -> float:
    """Minutes elapsed between the first and last message of a session."""
    if session.created_at is None:
        return 0.0
    end = session.last_message_at or session.created_at
    delta = (end - session.created_at).total_seconds()
    return max(0.0, round(delta / 60.0, 2))


class CampaignService:
    """Create, recompute and sign off campaign dossiers."""

    def __init__(self, db: OrmSession) -> None:
        self.db = db

    # ------------------------------------------------------------------
    # creation
    # ------------------------------------------------------------------
    def get_or_create_for_session(
        self, session: Session, typology: Optional[str] = None
    ) -> Campaign:
        """Find (or create) the campaign that ``session`` belongs to.

        Sessions join a campaign when their typology matches and they
        share at least one entity with an existing campaign member.
        """
        resolved_typology = typology or session.typology or "other"

        candidates = repo.list_campaigns(self.db, typology=resolved_typology)
        session_entity_ids = self._entity_ids_for_session(session)

        best: Optional[Campaign] = None
        best_overlap = 0
        for campaign in candidates:
            if campaign.status == "closed":
                continue
            overlap = len(set(campaign.entity_ids or []) & session_entity_ids)
            if overlap > best_overlap:
                best = campaign
                best_overlap = overlap

        if best is not None and best_overlap > 0:
            self.attach_session(best, session)
            self.recompute(best)
            return best

        campaign = repo.create_campaign(
            self.db,
            typology=resolved_typology,
            name=self._generate_name(resolved_typology, session),
            status="active",
        )
        self.attach_session(campaign, session)
        self.recompute(campaign)
        repo.append_evidence(
            self.db,
            event_type="dossier_created",
            entity_ref_type="campaign",
            entity_ref_id=campaign.id,
            payload={
                "campaign_id": campaign.id,
                "name": campaign.name,
                "typology": campaign.typology,
                "session_id": session.id,
            },
        )
        return campaign

    def attach_session(self, campaign: Campaign, session: Session) -> Campaign:
        """Add a session to a campaign and register its entities."""
        session_ids = list(campaign.session_ids or [])
        if session.id not in session_ids:
            session_ids.append(session.id)
            campaign.session_ids = session_ids

        entity_ids = list(campaign.entity_ids or [])
        for entity_id in self._entity_ids_for_session(session):
            if entity_id not in entity_ids:
                entity_ids.append(entity_id)
        campaign.entity_ids = entity_ids
        self.db.commit()
        return campaign

    def _entity_ids_for_session(self, session: Session) -> list[str]:
        stmt = select(IOC).where(IOC.session_id == session.id)
        entity_ids: list[str] = []
        for ioc in self.db.execute(stmt).scalars().all():
            if ioc.entity_id and ioc.entity_id not in entity_ids:
                entity_ids.append(ioc.entity_id)
        return entity_ids

    def _generate_name(self, typology: str, session: Session) -> str:
        """Compose a campaign name, e.g. 假投資平台「環球Crypto」客服."""
        discriminator = ""
        for ioc in self.db.execute(
            select(IOC).where(IOC.session_id == session.id)
        ).scalars().all():
            if ioc.type in ("domain", "url") and ioc.value:
                discriminator = ioc.value.replace("https://", "").replace("http://", "")
                discriminator = discriminator.split("/")[0]
                break
            if ioc.type == "crypto_wallet" and ioc.value:
                discriminator = ioc.value[:6]
                break
        if not discriminator:
            discriminator = session.persona_name or session.scenario_id or "未知"
        prefix = {
            "investment": "假投資平台",
            "fake_platform_advisor": "假投資平台",
            "impersonation_support": "冒充客服",
            "impersonation_officer": "冒充警方",
            "guess_who": "猜心好友",
            "job_task": "兼職刷單",
            "escort": "應召廣告",
            "loan_credit_card": "貸款詐騙",
        }.get(typology, "詐騙集團")
        return f"{prefix}「{discriminator}」"

    # ------------------------------------------------------------------
    # recomputation
    # ------------------------------------------------------------------
    def recompute(self, campaign: Campaign) -> Campaign:
        """Refresh membership, timing and threat level of a campaign."""
        session_ids = list(campaign.session_ids or [])
        sessions = [self.db.get(Session, sid) for sid in session_ids]
        sessions = [s for s in sessions if s is not None]

        entity_ids: list[str] = []
        ioc_ids: list[str] = []
        burned = 0.0

        for session in sessions:
            burned += _session_duration_minutes(session)
            stmt = select(IOC).where(IOC.session_id == session.id)
            for ioc in self.db.execute(stmt).scalars().all():
                if ioc.id not in ioc_ids:
                    ioc_ids.append(ioc.id)
                if ioc.entity_id and ioc.entity_id not in entity_ids:
                    entity_ids.append(ioc.entity_id)
                if ioc.campaign_id != campaign.id:
                    ioc.campaign_id = campaign.id
                    self.db.commit()

        for entity_id in entity_ids:
            entity = self.db.get(Entity, entity_id)
            if entity is None:
                continue
            campaign_ids = list(entity.campaign_ids or [])
            if campaign.id not in campaign_ids:
                campaign_ids.append(campaign.id)
                entity.campaign_ids = campaign_ids
                self.db.commit()

        campaign.session_ids = session_ids
        campaign.entity_ids = entity_ids
        campaign.ioc_ids = ioc_ids
        campaign.time_burned_minutes = round(burned, 2)
        campaign.threat_level = self._campaign_threat(ioc_ids)
        campaign.updated_at = utcnow()
        campaign.sha256 = hashlib.sha256(
            "|".join(sorted(ioc_ids)).encode("utf-8")
        ).hexdigest()
        self.db.commit()
        self.db.refresh(campaign)
        repo.append_evidence(
            self.db,
            event_type="dossier_updated",
            entity_ref_type="campaign",
            entity_ref_id=campaign.id,
            payload={
                "campaign_id": campaign.id,
                "session_ids": session_ids,
                "entity_ids": entity_ids,
                "ioc_ids": ioc_ids,
                "time_burned_minutes": campaign.time_burned_minutes,
                "threat_level": campaign.threat_level,
                "sha256": campaign.sha256,
            },
        )
        return campaign

    def _campaign_threat(self, ioc_ids: list[str]) -> str:
        """High when a verified critical IOC exists, else medium/low."""
        if not ioc_ids:
            return "low"
        wanted = set(ioc_ids)
        rows = [
            ioc
            for ioc in self.db.execute(select(IOC)).scalars().all()
            if ioc.id in wanted
        ]
        for ioc in rows:
            if ioc.status == "verified" and ioc.type in (
                "crypto_wallet",
                "bank_account",
                "fps_id",
                "domain",
            ):
                return "high"
        if rows:
            return "medium"
        return "low"

    # ------------------------------------------------------------------
    # dossier
    # ------------------------------------------------------------------
    def dossier(self, campaign_id: str) -> dict[str, Any]:
        """Return the full dossier payload for a campaign."""
        campaign = self.db.get(Campaign, campaign_id)
        if campaign is None:
            raise KeyError(campaign_id)

        entities: list[Entity] = []
        for entity_id in campaign.entity_ids or []:
            entity = self.db.get(Entity, entity_id)
            if entity is not None:
                entities.append(entity)

        iocs: list[IOC] = []
        for ioc_id in campaign.ioc_ids or []:
            ioc = self.db.get(IOC, ioc_id)
            if ioc is not None:
                iocs.append(ioc)

        sessions: list[Session] = []
        for session_id in campaign.session_ids or []:
            session = self.db.get(Session, session_id)
            if session is not None:
                sessions.append(session)

        evidence = repo.list_evidence(
            self.db, entity_ref_type="campaign", entity_ref_id=campaign_id
        )

        return {
            "campaign": campaign,
            "entities": entities,
            "iocs": iocs,
            "sessions": sessions,
            "evidence": evidence,
        }

    # ------------------------------------------------------------------
    # sign off
    # ------------------------------------------------------------------
    def signoff(self, campaign_id: str, analyst: str) -> Campaign:
        """Mark a dossier as analyst-signed and record the evidence."""
        campaign = self.db.get(Campaign, campaign_id)
        if campaign is None:
            raise KeyError(campaign_id)
        campaign.analyst_signoff = True
        campaign.analyst_signoff_by = analyst
        campaign.updated_at = utcnow()
        self.db.commit()
        self.db.refresh(campaign)
        repo.append_evidence(
            self.db,
            event_type="dossier_signed_off",
            entity_ref_type="campaign",
            entity_ref_id=campaign.id,
            payload={
                "campaign_id": campaign.id,
                "analyst": analyst,
                "sha256": campaign.sha256,
            },
        )
        return campaign
