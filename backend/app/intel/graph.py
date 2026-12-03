"""L2 entity graph — resolution, correlation and graph construction.

An *entity* is the real-world thing behind one or more IOCs (a domain,
a crypto wallet, a phone number).  The resolver folds IOCs into entities,
correlates entities that appear together in a session or campaign, and
the graph builder renders the whole thing for a D3 force layout.
"""

from __future__ import annotations

from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession

from app.db.models import Campaign, Entity, IOC, Session, utcnow
from app.intel import repo

#: Entity types that are financially / identity critical.
HIGH_RISK_TYPES = ("crypto_wallet", "bank_account", "fps_id", "domain")

#: IOC types that collapse onto a shared entity type.
ENTITY_TYPE_BY_IOC_TYPE = {
    "app_download": "app",
    "url": "domain",
    "social_handle": "phone",
}


def normalize(value: str) -> str:
    """Case-fold and trim a value for comparison purposes.

    URL-ish values additionally lose their scheme, ``www.`` prefix, any
    path and any trailing slash, so that ``https://www.Example.com/x`` and
    ``example.com`` resolve to the same entity.
    """
    text = (value or "").strip().lower()
    for scheme in ("https://", "http://", "ftp://", "tg://"):
        if text.startswith(scheme):
            text = text[len(scheme) :]
            break
    if text.startswith("www."):
        text = text[4:]
    text = text.split("/", 1)[0]
    text = text.rstrip(".")
    return text.strip()


def entity_type_for(ioc_type: str) -> str:
    """Map an IOC type onto the entity taxonomy used by the contract."""
    return ENTITY_TYPE_BY_IOC_TYPE.get(ioc_type, ioc_type)


def derive_threat_level(iocs: list[IOC]) -> str:
    """Derive an entity threat level from the IOCs attached to it.

    High when a *verified* IOC of a financially critical type exists,
    otherwise medium when any IOC exists, otherwise low.
    """
    if not iocs:
        return "low"
    for ioc in iocs:
        if ioc.status == "verified" and ioc.type in HIGH_RISK_TYPES:
            return "high"
    return "medium"


class EntityResolver:
    """Resolve IOCs onto entity nodes, merging duplicates."""

    def __init__(self, db: OrmSession) -> None:
        self.db = db

    # ------------------------------------------------------------------
    # lookup
    # ------------------------------------------------------------------
    def find(self, entity_type: str, normalized_value: str) -> Optional[Entity]:
        """Find an entity of ``entity_type`` with a matching normalised value."""
        target = normalize(normalized_value)
        stmt = select(Entity).where(Entity.type == entity_type)
        for entity in self.db.execute(stmt).scalars().all():
            if normalize(entity.value) == target:
                return entity
            if any(normalize(alias) == target for alias in (entity.aliases or [])):
                return entity
        return None

    # ------------------------------------------------------------------
    # resolution
    # ------------------------------------------------------------------
    def resolve_ioc(self, ioc: IOC) -> tuple[Entity, bool]:
        """Attach ``ioc`` to an entity, creating one when needed.

        Returns ``(entity, created)``.
        """
        entity_type = entity_type_for(ioc.type)
        existing = self.find(entity_type, ioc.normalized_value)
        if existing is not None:
            return self.merge_ioc(existing, ioc), False
        entity = repo.create_entity(
            self.db,
            type=entity_type,
            value=ioc.value,
            label=ioc.label,
            confidence=ioc.confidence,
            sources=list(ioc.sources or []),
            ioc_ids=[ioc.id],
            threat_level="low",
        )
        ioc.entity_id = entity.id
        self.db.commit()
        repo.append_evidence(
            self.db,
            event_type="entity_created",
            entity_ref_type="entity",
            entity_ref_id=entity.id,
            payload={
                "entity_id": entity.id,
                "type": entity.type,
                "value": entity.value,
                "ioc_id": ioc.id,
            },
        )
        self.refresh_threat(entity)
        return entity, True

    def merge_ioc(self, entity: Entity, ioc: IOC) -> Entity:
        """Merge an IOC into an existing entity (alias, recency, confidence)."""
        aliases = list(entity.aliases or [])
        if ioc.value != entity.value and ioc.value not in aliases:
            aliases.append(ioc.value)
        ioc_ids = list(entity.ioc_ids or [])
        if ioc.id not in ioc_ids:
            ioc_ids.append(ioc.id)

        sources = list(entity.sources or [])
        for source in ioc.sources or []:
            if source not in sources:
                sources.append(source)

        entity.aliases = aliases
        entity.ioc_ids = ioc_ids
        entity.sources = sources
        entity.last_seen_at = utcnow()
        entity.confidence = min(1.0, float(entity.confidence or 0.0) + 0.05)
        if ioc.label and not entity.label:
            entity.label = ioc.label
        if ioc.entity_id != entity.id:
            ioc.entity_id = entity.id
        self.db.commit()
        repo.append_evidence(
            self.db,
            event_type="entity_merged",
            entity_ref_type="entity",
            entity_ref_id=entity.id,
            payload={"entity_id": entity.id, "ioc_id": ioc.id, "value": ioc.value},
        )
        self.refresh_threat(entity)
        return entity

    # ------------------------------------------------------------------
    # threat
    # ------------------------------------------------------------------
    def refresh_threat(self, entity: Entity) -> str:
        """Recompute and store an entity's threat level."""
        iocs = self.iocs_for(entity)
        level = derive_threat_level(iocs)
        if entity.threat_level != level:
            entity.threat_level = level
            self.db.commit()
        return level

    def iocs_for(self, entity: Entity) -> list[IOC]:
        """All IOCs linked to ``entity`` (by ``ioc_ids`` or ``entity_id``)."""
        ids = set(entity.ioc_ids or [])
        rows = [
            ioc
            for ioc in self.db.execute(select(IOC)).scalars().all()
            if ioc.id in ids or ioc.entity_id == entity.id
        ]
        return rows

    # ------------------------------------------------------------------
    # correlation
    # ------------------------------------------------------------------
    def correlate(self) -> dict[str, list[str]]:
        """Link entities that co-occur in a session or a campaign.

        Returns a mapping of ``entity_id -> [related entity ids]``.
        """
        links: dict[str, set[str]] = {}

        def connect(a: str, b: str) -> None:
            if a == b or not a or not b:
                return
            links.setdefault(a, set()).add(b)
            links.setdefault(b, set()).add(a)

        # session co-occurrence
        sessions = list(self.db.execute(select(Session)).scalars().all())
        for session in sessions:
            entity_ids: list[str] = []
            stmt = select(IOC).where(IOC.session_id == session.id)
            for ioc in self.db.execute(stmt).scalars().all():
                if ioc.entity_id and ioc.entity_id not in entity_ids:
                    entity_ids.append(ioc.entity_id)
            for i in range(len(entity_ids)):
                for j in range(i + 1, len(entity_ids)):
                    connect(entity_ids[i], entity_ids[j])

        # campaign co-occurrence
        campaigns = list(self.db.execute(select(Campaign)).scalars().all())
        for campaign in campaigns:
            entity_ids = list(campaign.entity_ids or [])
            for i in range(len(entity_ids)):
                for j in range(i + 1, len(entity_ids)):
                    connect(entity_ids[i], entity_ids[j])

        return {key: sorted(value) for key, value in links.items()}

    def link_campaign(self, entity: Entity, campaign_id: str) -> None:
        """Attach an entity to a campaign (idempotent)."""
        campaign_ids = list(entity.campaign_ids or [])
        if campaign_id and campaign_id not in campaign_ids:
            campaign_ids.append(campaign_id)
            entity.campaign_ids = campaign_ids
            self.db.commit()


def build_graph(db: OrmSession) -> dict[str, Any]:
    """Build the full entity graph: nodes (entities + IOCs + campaigns + sessions)."""
    entities = list(db.execute(select(Entity)).scalars().all())
    iocs = list(db.execute(select(IOC)).scalars().all())
    campaigns = list(db.execute(select(Campaign)).scalars().all())
    sessions = list(db.execute(select(Session)).scalars().all())

    resolver = EntityResolver(db)
    ioc_counts: dict[str, int] = {}
    for entity in entities:
        ioc_counts[entity.id] = len(resolver.iocs_for(entity))

    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    seen_edges: set[tuple[str, str, str]] = set()

    def add_edge(source: str, target: str, label: str, kind: str) -> None:
        key = (source, target, kind)
        if key in seen_edges:
            return
        seen_edges.add(key)
        edges.append({"source": source, "target": target, "label": label, "kind": kind})

    # --- entity nodes -------------------------------------------------
    for entity in entities:
        nodes.append(
            {
                "id": entity.id,
                "label": entity.label or entity.value,
                "type": entity.type,
                "group": "entity",
                "value": entity.value,
                "confidence": float(entity.confidence or 0.0),
                "threat_level": entity.threat_level,
                "campaign_ids": list(entity.campaign_ids or []),
                "ioc_count": ioc_counts.get(entity.id, 0),
            }
        )

    # --- ioc nodes ----------------------------------------------------
    for ioc in iocs:
        nodes.append(
            {
                "id": ioc.id,
                "label": ioc.label or ioc.value,
                "type": ioc.type,
                "group": "ioc",
                "value": ioc.value,
                "confidence": float(ioc.confidence or 0.0),
                "threat_level": "high" if ioc.status == "verified" else "low",
                "campaign_ids": [ioc.campaign_id] if ioc.campaign_id else [],
                "ioc_count": 1,
            }
        )

    # --- campaign nodes -----------------------------------------------
    for campaign in campaigns:
        nodes.append(
            {
                "id": campaign.id,
                "label": campaign.name,
                "type": campaign.typology,
                "group": "campaign",
                "value": campaign.name,
                "confidence": 1.0 if campaign.analyst_signoff else 0.6,
                "threat_level": campaign.threat_level,
                "campaign_ids": [campaign.id],
                "ioc_count": len(campaign.ioc_ids or []),
            }
        )

    # --- session nodes ------------------------------------------------
    for session in sessions:
        nodes.append(
            {
                "id": session.id,
                "label": f"Session {session.id}",
                "type": session.typology or session.channel,
                "group": "session",
                "value": session.id,
                "confidence": 1.0,
                "threat_level": session.risk_level,
                "campaign_ids": [],
                "ioc_count": int(session.iocs_found or 0),
            }
        )

    # --- edges --------------------------------------------------------
    for campaign in campaigns:
        for entity_id in campaign.entity_ids or []:
            add_edge(entity_id, campaign.id, "belongs to campaign", "same_campaign")
        for session_id in campaign.session_ids or []:
            add_edge(session_id, campaign.id, "part of campaign", "same_campaign")
        for ioc_id in campaign.ioc_ids or []:
            add_edge(ioc_id, campaign.id, "evidence in campaign", "same_campaign")

    for ioc in iocs:
        if ioc.entity_id and ioc.session_id:
            add_edge(ioc.entity_id, ioc.session_id, "seen in session", "same_session")
        if ioc.entity_id:
            add_edge(ioc.entity_id, ioc.id, "indicator", "correlated")

    # correlated neighbours
    correlations = resolver.correlate()
    for source, targets in correlations.items():
        for target in targets:
            add_edge(source, target, "correlated", "correlated")

    # alias edges between entities sharing an alias
    by_alias: dict[str, str] = {}
    for entity in entities:
        for alias in [entity.value, *(entity.aliases or [])]:
            key = normalize(alias)
            other = by_alias.get(key)
            if other and other != entity.id:
                add_edge(other, entity.id, "alias", "aliases")
            by_alias.setdefault(key, entity.id)

    return {"nodes": nodes, "edges": edges}
