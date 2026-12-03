"""Tamper-evident evidence chain.

Every meaningful state change in the platform appends a row to a
hash-chained ledger.  Each row hashes its predecessor, so any edit to
historical evidence is detectable by :meth:`EvidenceChain.verify_chain`.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session as OrmSession

from app.db.models import Evidence, utcnow

GENESIS_HASH = "0" * 64


def canonical_json(payload: Any) -> str:
    """Serialise ``payload`` deterministically for hashing."""
    return json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)


def compute_hash(
    previous_hash: str,
    payload: Any,
    seq: int,
    created_at: datetime | str,
) -> str:
    """Compute the chain hash for one evidence record."""
    created = (
        created_at
        if isinstance(created_at, str)
        else created_at.strftime("%Y-%m-%dT%H:%M:%SZ")
    )
    material = f"{previous_hash}{canonical_json(payload)}{seq}{created}"
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


class EvidenceChain:
    """Append-only hash chain over the ``evidence`` table."""

    def __init__(self, db: OrmSession) -> None:
        self.db = db

    # ------------------------------------------------------------------
    # internals
    # ------------------------------------------------------------------
    def _tail(self) -> tuple[int, str]:
        """Return ``(next_seq, previous_hash)`` for the newest record."""
        stmt = select(Evidence).order_by(Evidence.seq.desc()).limit(1)
        last = self.db.execute(stmt).scalar_one_or_none()
        if last is None:
            return 0, GENESIS_HASH
        return int(last.seq) + 1, last.hash

    @staticmethod
    def _now_iso(created_at: datetime) -> str:
        """Format a stored timestamp as UTC ISO-8601 with a ``Z`` suffix."""
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)
        return created_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # ------------------------------------------------------------------
    # public API
    # ------------------------------------------------------------------
    def append(
        self,
        event_type: str,
        entity_ref_type: str,
        entity_ref_id: str,
        payload: Optional[dict[str, Any]] = None,
    ) -> Evidence:
        """Append one evidence record and return the persisted row."""
        body: dict[str, Any] = payload or {}
        seq, previous_hash = self._tail()
        created_at = utcnow()
        digest = compute_hash(previous_hash, body, seq, created_at)
        record = Evidence(
            id=f"ev_{uuid.uuid4().hex[:12]}",
            seq=seq,
            event_type=event_type,
            entity_ref_type=entity_ref_type,
            entity_ref_id=entity_ref_id or "",
            payload=body,
            previous_hash=previous_hash,
            hash=digest,
            created_at=created_at,
        )
        self.db.add(record)
        self.db.commit()
        self.db.refresh(record)
        return record

    def verify_chain(self) -> dict[str, Any]:
        """Recompute the whole chain and report the first broken link."""
        records = list(
            self.db.execute(select(Evidence).order_by(Evidence.seq.asc())).scalars().all()
        )
        previous_hash = GENESIS_HASH
        expected_seq = 0
        for record in records:
            if int(record.seq) != expected_seq:
                return {
                    "valid": False,
                    "broken_at": record.id,
                    "checked": expected_seq,
                }
            if record.previous_hash != previous_hash:
                return {
                    "valid": False,
                    "broken_at": record.id,
                    "checked": expected_seq,
                }
            created_iso = self._now_iso(record.created_at)
            expected = compute_hash(
                record.previous_hash, record.payload or {}, int(record.seq), created_iso
            )
            if expected != record.hash:
                return {
                    "valid": False,
                    "broken_at": record.id,
                    "checked": expected_seq,
                }
            previous_hash = record.hash
            expected_seq += 1
        return {"valid": True, "broken_at": None, "checked": len(records)}

    def count(self) -> int:
        """Number of records currently in the chain."""
        return int(
            self.db.execute(select(func.count()).select_from(Evidence)).scalar_one()
        )


# ----------------------------------------------------------------------
# canonical event helpers — one per meaningful state change
# ----------------------------------------------------------------------


def log_message_captured(
    db: OrmSession, session_id: str, message_id: str, **extra: Any
) -> Evidence:
    """Record that a chat message was captured."""
    return EvidenceChain(db).append(
        "message_captured",
        "session",
        session_id,
        {"message_id": message_id, **extra},
    )


def log_ioc_extracted(db: OrmSession, ioc_id: str, **extra: Any) -> Evidence:
    """Record that an IOC was extracted from a conversation."""
    return EvidenceChain(db).append("ioc_extracted", "ioc", ioc_id, dict(extra))


def log_ioc_verified(
    db: OrmSession, ioc_id: str, source: str, promoted: bool, **extra: Any
) -> Evidence:
    """Record a verification source against an IOC."""
    return EvidenceChain(db).append(
        "ioc_verified",
        "ioc",
        ioc_id,
        {"source": source, "promoted": promoted, **extra},
    )


def log_kill_switch(db: OrmSession, session_id: str, **extra: Any) -> Evidence:
    """Record that a human operator pulled the kill switch."""
    return EvidenceChain(db).append("kill_switch", "session", session_id, dict(extra))


def log_detection(db: OrmSession, **extra: Any) -> Evidence:
    """Record that a user-facing scan was performed."""
    return EvidenceChain(db).append("detection", "session", "", dict(extra))
