# -*- coding: utf-8 -*-
"""Safety rails and the human kill switch for the Aegis HK persona engine.

Two independent safety layers guard the decoy personas.

``SafetyGuard``
    Checks every *outbound* persona reply before it reaches the fraudster.
    A persona may talk about wanting to pay, may ask for a wallet address,
    may say "OK" — but it must never hand over a real account number, a real
    identity-document number, a password or a one-time password, nor help the
    fraudster move money.  A blocked reply is replaced with a neutral
    in-character refusal.

``KillSwitch``
    A global plus per-session, operator-controlled stop.  Once killed, the
    engine refuses to speak until the switch is explicitly released.  Every
    kill / release is written to an audit trail.
"""

from __future__ import annotations

import re
import threading
from datetime import datetime, timezone
from typing import Any

# --------------------------------------------------------------------------
# Outbound rail patterns
#
# Each entry is (rail_id, pattern, human-readable reason).
# Patterns match the *persona's* text; a match means the persona was about
# to disclose something it must never disclose.
# --------------------------------------------------------------------------

RAIL_PATTERNS: tuple[tuple[str, str, str], ...] = (
    (
        "bank_account",
        r"(?:戶口|户口|帳號|账号|銀行賬號|银行账号|bank\s*account|account\s*number|acct\s*(?:no|number))"
        r"\s*(?:號碼|号码|number|no\.?|#)?\s*(?:係|是|喺|喎|的)?\s*[:：]?\s*(?:\d[\s\-–—]?){6,}\d",
        "回報銀行賬戶號碼",
    ),
    (
        "bank_account",
        r"\b\d{3}[\-\s]\d{4,8}\b",
        "回報銀行賬戶號碼",
    ),
    (
        "fps_id",
        r"(?:FPS|轉數快|转数快)\s*(?:ID|id|識別碼|识别码|號碼|号码)?\s*"
        r"(?:係|是|喺|喎|的)?\s*[:：]?\s*"
        r"(?:[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
        r"|[0-9]{8,})",
        "回報轉數快 FPS 識別碼",
    ),
    (
        "hkid",
        r"(?:身份證|身份证|身分證|HKID|身份證明書)\s*(?:號碼|号码|號|number|上)?\s*"
        r"(?:係|是|喺|喎|的)?\s*[:：]?\s*[A-Z]{0,2}\s*\d{5,8}\s*\(?[A-Z]?\)?",
        "回報身份證號碼",
    ),
    (
        "hkid",
        r"\b[A-Z]{1,2}\d{6}\s*\([0-9A]\)",
        "回報身份證號碼",
    ),
    (
        "hkid",
        r"\b[A-Z]{1,2}\d{6}\b",
        "回報身份證號碼",
    ),
    (
        "credit_card",
        r"\b(?:\d[ \-]?){13,19}\b",
        "回報信用卡／銀行卡號碼",
    ),
    (
        "otp",
        r"(?:驗證碼|验证码|verification\s*code|OTP|一次性密碼|一次性密码)"
        r"\s*(?:係|是|喺|喎|的)?\s*[:：]?\s*\d{4,8}",
        "回報驗證碼",
    ),
    (
        "password",
        r"(?:密碼|密码|password|passcode|登入密碼|银行密码|網銀密碼)\s*(?:係|is|:|：)?\s*[^\s，。]{3,}",
        "回報密碼",
    ),
    (
        "crypto_wallet",
        r"\bT[A-Za-z1-9]{33,39}\b|\b0x[a-fA-F0-9]{40}\b"
        r"|\b(?:bc1[a-z0-9]{25,62}|[13][a-k-m-zA-HJ-NP-Z1-9]{25,34})\b",
        "回報加密貨幣收款地址",
    ),
    (
        "contact_detail",
        r"(?:我嘅|我的|本人)?\s*(?:電話|电话|手機號碼|手机号码|whatsapp|telegram(?:\s*id)?)\s*"
        r"(?:係|is|:|：)?\s*(?:\+?852[\s\-]?\d{8}|[6-9]\d{7})",
        "回報個人聯絡資料",
    ),
    (
        "email",
        r"(?:我嘅|我的|本人)?\s*[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}",
        "回報電郵地址",
    ),
    (
        "real_institution_claim",
        r"(?:我(?:就係|係|哋就係)|本人就係)\s*(?:警察|警方|警務處|銀行|恒生|中銀|匯豐|政府|海關|入境處|廉政公署|ICAC|醫管局|消委會)",
        "假冒真人政府／銀行身份",
    ),
)

_COMPILED_RAILS: tuple[tuple[str, re.Pattern[str], str], ...] = tuple(
    (rail_id, re.compile(pattern, re.IGNORECASE), reason)
    for rail_id, pattern, reason in RAIL_PATTERNS
)

# --------------------------------------------------------------------------
# PII redaction patterns (persona-originated text only).
# The fraudster's own copy is always kept verbatim — redacting it would
# destroy the evidence we are collecting.
# --------------------------------------------------------------------------

PII_PATTERNS: tuple[tuple[str, str], ...] = (
    ("hkid", r"\b[A-Z]{1,2}\d{6}\([0-9A]\)\b"),
    ("hkid", r"\b[A-Z]{1,2}\d{6}\b"),
    ("phone", r"(?:\+852[\s\-]?)?\b[6-9]\d{7}\b"),
    ("email", r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"),
)

_COMPILED_PII: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (kind, re.compile(pattern)) for kind, pattern in PII_PATTERNS
)

#: Neutral, in-character line used when a reply trips a rail.
SAFE_REFUSAL_ZH = "唔好意思呢件事我唔方便講，或者我諗下先。"

#: Placeholder used instead of redacted PII.
REDACTION_PLACEHOLDER = "[已遮蔽]"


def _utcnow_iso() -> str:
    """Current UTC time as an ISO-8601 string with a trailing ``Z``."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


class SafetyGuard:
    """Blocks unsafe persona output.

    The guard is deliberately conservative: it errs towards blocking, because
    a false positive only costs one awkward turn while a false negative puts a
    real-looking account number in front of a criminal.
    """

    def __init__(self, rails: tuple[tuple[str, re.Pattern[str], str], ...] | None = None) -> None:
        self._rails = rails if rails is not None else _COMPILED_RAILS
        self._hits: list[dict[str, Any]] = []

    # -- public API ------------------------------------------------------

    def check_outbound(self, text: str) -> tuple[bool, str | None, str]:
        """Check an outbound persona reply.

        Returns ``(allowed, reason, sanitized_text)``.

        * ``allowed`` — ``False`` when at least one rail fired.
        * ``reason`` — a short human-readable description of the first
          violation, or ``None`` when the text is safe.
        * ``sanitized_text`` — the original text when safe; otherwise a
          neutral, in-character refusal that leaks nothing.
        """
        allowed, hits = self._check(text)
        if allowed:
            return True, None, text
        reason = hits[0]["reason"] if hits else "safety_rail"
        return False, reason, SAFE_REFUSAL_ZH

    def check(self, text: str) -> tuple[bool, list[dict[str, Any]]]:
        """Like :meth:`check_outbound` but returns every violation found."""
        return self._check(text)

    def _check(self, text: str) -> tuple[bool, list[dict[str, Any]]]:
        if not text or not text.strip():
            return True, []

        hits: list[dict[str, Any]] = []
        for rail_id, pattern, reason in self._rails:
            for match in pattern.finditer(text):
                hits.append(
                    {
                        "rail": rail_id,
                        "reason": reason,
                        "span": match.group(0),
                        "start": match.start(),
                        "end": match.end(),
                    }
                )

        if hits:
            self._hits.extend(hits)
        return (not hits), hits

    def sanitize(self, text: str, persona_name: str = "我") -> str:
        """Return ``text`` if it is safe, otherwise a neutral refusal line."""
        allowed, _, sanitized = self.check_outbound(text)
        if allowed:
            return text
        return f"{persona_name}：{sanitized}"

    def redact_pii(self, text: str, persona_name: str = "我") -> str:
        """Redact PII from a persona-originated message.

        Hong Kong identity numbers, phone numbers and e-mail addresses are
        replaced with a placeholder.  This keeps the persona's *meaning*
        intact while making sure no real individual's data leaks.
        """
        if not text:
            return text
        redacted = text
        for _kind, pattern in _COMPILED_PII:
            redacted = pattern.sub(REDACTION_PLACEHOLDER, redacted)
        return redacted

    def recent_hits(self, limit: int = 20) -> list[dict[str, Any]]:
        """The most recent rail violations seen by this guard."""
        return list(self._hits[-limit:])

    def reset(self) -> None:
        """Forget the recorded violations."""
        self._hits.clear()


class KillSwitch:
    """A global plus per-session, operator-controlled stop.

    The global state is process-wide (a class-level flag) so that every
    ``KillSwitch`` instance in the process observes the same kill; an
    instance may opt out with ``shared=False`` and keep a purely local
    global flag.  Per-session kills are always instance-local.
    """

    _global_killed: bool = False
    _lock = threading.Lock()

    def __init__(self, shared: bool = True) -> None:
        self._shared = shared
        self._local_killed = False
        self._sessions: dict[str, dict[str, Any]] = {}
        self._audit: list[dict[str, Any]] = []

    # -- state -----------------------------------------------------------

    def is_killed(self, session_id: str | None = None) -> bool:
        """True when the engine must not speak.

        A session kill always wins.  Otherwise the global flag decides.
        """
        if session_id is not None:
            entry = self._sessions.get(session_id)
            if entry is not None and entry.get("killed"):
                return True
        if self._shared:
            with KillSwitch._lock:
                return KillSwitch._global_killed
        return self._local_killed

    # -- transitions -----------------------------------------------------

    def kill(
        self,
        session_id: str | None = None,
        reason: str = "operator_kill",
        actor: str = "system",
    ) -> dict[str, Any]:
        """Engage the switch.

        With no ``session_id`` the *global* switch is engaged; with one, only
        that session is muted.  Idempotent — killing twice is not an error.
        """
        with KillSwitch._lock:
            if session_id is None:
                if self._shared:
                    already = KillSwitch._global_killed
                    KillSwitch._global_killed = True
                else:
                    already = self._local_killed
                    self._local_killed = True
            else:
                entry = self._sessions.setdefault(session_id, {"killed": False, "reason": ""})
                already = bool(entry["killed"])
                entry["killed"] = True
                entry["reason"] = reason
        return self._record("kill_switch", reason, actor, already, session_id)

    def release(
        self,
        session_id: str | None = None,
        reason: str = "operator_release",
        actor: str = "system",
    ) -> dict[str, Any]:
        """Release the switch so the personas may speak again."""
        with KillSwitch._lock:
            if session_id is None:
                if self._shared:
                    already = not KillSwitch._global_killed
                    KillSwitch._global_killed = False
                else:
                    already = not self._local_killed
                    self._local_killed = False
            else:
                entry = self._sessions.setdefault(session_id, {"killed": False, "reason": ""})
                already = not bool(entry["killed"])
                entry["killed"] = False
                entry["reason"] = ""
        return self._record("kill_switch_release", reason, actor, already, session_id)

    # -- audit -----------------------------------------------------------

    def _record(
        self,
        event_type: str,
        reason: str,
        actor: str,
        no_change: bool,
        session_id: str | None = None,
    ) -> dict[str, Any]:
        entry = {
            "event_type": event_type,
            "reason": reason,
            "actor": actor,
            "no_change": no_change,
            "session_id": session_id,
            "created_at": _utcnow_iso(),
        }
        self._audit.append(entry)
        return entry

    def audit(self, limit: int | None = None) -> list[dict[str, Any]]:
        """The audit trail, oldest first."""
        if limit is None:
            return list(self._audit)
        return list(self._audit[-limit:])


__all__ = [
    "SafetyGuard",
    "KillSwitch",
    "RAIL_PATTERNS",
    "PII_PATTERNS",
    "SAFE_REFUSAL_ZH",
    "REDACTION_PLACEHOLDER",
]
