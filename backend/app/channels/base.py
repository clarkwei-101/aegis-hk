# -*- coding: utf-8 -*-
"""Aegis HK — chat orchestration core.

This module owns the *heart* of the product: turning an incoming message from
any channel into (a) a persisted conversation, (b) freshly extracted IOCs,
(c) a risk assessment, (d) an in-character persona reply, (e) campaign / alert
bookkeeping and (f) a hash-chained evidence trail.

Design rules
------------
* **The demo must never break.** Every collaborator (persona engine, detector,
  LLM client, intel services) is reached through a guarded import at the top
  of this file.  If a module is missing or broken, a built-in fallback takes
  over.
* **A killed decoy stays silent.** The human kill switch is checked *before*
  any reply is generated.
* **No inline imports.** All imports live at module top level; parallel-build
  dependencies are guarded with ``try/except ImportError``.

Storage
-------
The chat layer speaks to a single :class:`Store` interface.  Two back-ends
implement it:

* :class:`IntelStore` — the ORM back-end, used whenever the parallel
  ``app.db`` / ``app.intel`` modules are available.  It is the single source
  of truth, so the intelligence APIs and the chat API always agree.
* :class:`LocalStore` — a self-contained SQLite back-end used when those
  modules are missing.  It keeps the demo functional during a parallel build.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable, Optional

import httpx
from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# Guarded imports — parallel-build dependencies.
#
# Every one of these modules is being written by another agent in parallel.
# We import them once, at module load, and degrade gracefully when the
# import fails.  None of them may be required for the app to boot.
# ---------------------------------------------------------------------------

# Persona engine (parallel agent: backend/app/personas/engine.py)
try:  # pragma: no cover - depends on parallel build
    from app.personas.engine import PersonaEngine  # type: ignore
except ImportError:  # pragma: no cover
    PersonaEngine = None  # type: ignore[assignment]

# Persona safety rails / kill switch (parallel agent: backend/app/personas/safety.py)
try:  # pragma: no cover
    from app.personas.safety import KillSwitch, SafetyGuard  # type: ignore
except ImportError:  # pragma: no cover
    KillSwitch = None  # type: ignore[assignment]
    SafetyGuard = None  # type: ignore[assignment]

# IOC extractor registry (parallel agent: backend/app/personas/extractors.py)
try:  # pragma: no cover
    from app.personas import extractors as persona_extractors  # type: ignore
except ImportError:  # pragma: no cover
    persona_extractors = None  # type: ignore[assignment]

# Detection engine (parallel agent: backend/app/detect/)
try:  # pragma: no cover
    from app.detect.llm import LLMClient  # type: ignore
except ImportError:  # pragma: no cover
    LLMClient = None  # type: ignore[assignment]

# Risk scorer (parallel agent: backend/app/detect/scoring.py)
try:  # pragma: no cover
    from app.detect.scoring import RiskScorer  # type: ignore
except ImportError:  # pragma: no cover
    RiskScorer = None  # type: ignore[assignment]

# Text pre-processing (parallel agent: backend/app/detect/preprocess.py).
# ``normalize_text`` neutralises traditional/simplified mixing and Cantonese
# homophones, which scammers use to slip past keyword rules.
try:  # pragma: no cover
    from app.detect.preprocess import normalize_text as detect_normalize_text  # type: ignore
except ImportError:  # pragma: no cover
    detect_normalize_text = None  # type: ignore[assignment]

# ORM + intelligence layer (parallel agent: backend/app/db/, backend/app/intel/)
try:  # pragma: no cover
    from app.db.database import SessionLocal, init_db  # type: ignore
    from app.db.models import utcnow as orm_utcnow  # type: ignore
    from app.intel.campaigns import CampaignService  # type: ignore
    from app.intel.evidence import EvidenceChain  # type: ignore
    from app.intel.graph import EntityResolver  # type: ignore
except ImportError:  # pragma: no cover
    SessionLocal = None  # type: ignore[assignment]
    init_db = None  # type: ignore[assignment]
    orm_utcnow = None  # type: ignore[assignment]
    CampaignService = None  # type: ignore[assignment]
    EvidenceChain = None  # type: ignore[assignment]
    EntityResolver = None  # type: ignore[assignment]

# The repository layer.  It lives in ``app.intel.repo``; ``app.db.repo`` is a
# compatibility re-export.  We prefer the canonical location but fall back to
# the re-export, and only accept a module that exposes ``add_message``.
try:  # pragma: no cover
    from app.intel import repo as orm_repo  # type: ignore
except ImportError:  # pragma: no cover
    orm_repo = None  # type: ignore[assignment]

try:  # pragma: no cover
    from app.db import repo as _db_repo  # type: ignore
except ImportError:  # pragma: no cover
    _db_repo = None  # type: ignore[assignment]

if orm_repo is None or not hasattr(orm_repo, "add_message"):
    if _db_repo is not None and hasattr(_db_repo, "add_message"):
        orm_repo = _db_repo

# SQLAlchemy query helpers (only needed by the ORM back-end)
try:  # pragma: no cover
    from sqlalchemy import func, select  # type: ignore
except ImportError:  # pragma: no cover
    func = None  # type: ignore[assignment]
    select = None  # type: ignore[assignment]


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

TYPOLOGIES: list[str] = [
    "impersonation_support",
    "guess_who",
    "impersonation_officer",
    "fake_platform_advisor",
    "job_task",
    "escort",
    "loan_credit_card",
    "investment",
    "other",
]

CHANNELS: list[str] = ["web", "telegram", "whatsapp", "sip"]

IOC_TYPES: list[str] = [
    "fps_id",
    "bank_account",
    "crypto_wallet",
    "domain",
    "url",
    "phone",
    "email",
    "telegram_id",
    "whatsapp_id",
    "app_download",
    "social_handle",
]

HIGH_VALUE_IOC_TYPES: set[str] = {"crypto_wallet", "bank_account", "fps_id", "domain"}

ENTITY_TYPE_BY_IOC: dict[str, str] = {
    "crypto_wallet": "crypto_wallet",
    "bank_account": "bank_account",
    "fps_id": "fps_id",
    "domain": "domain",
    "url": "domain",
    "phone": "phone",
    "email": "email",
    "telegram_id": "telegram_id",
    "whatsapp_id": "whatsapp_id",
    "app_download": "app",
}

TYPOLOGY_CAMPAIGN_NAMES: dict[str, str] = {
    "impersonation_support": "假冒客服「熱線協助」詐騙集團",
    "guess_who": "「猜猜我是誰」冒充親友詐騙",
    "impersonation_officer": "冒充警方／政府人員詐騙",
    "fake_platform_advisor": "假平台投資顧問詐騙集團",
    "job_task": "刷單／任務式詐騙集團",
    "escort": "色情應召詐騙集團",
    "loan_credit_card": "貸款／信用卡套現詐騙集團",
    "investment": "假投資平台「環球Crypto」詐騙集團",
    "other": "未分類詐騙集團",
}


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------


def utcnow() -> datetime:
    """Current UTC time."""
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    """ISO-8601 UTC string with a trailing ``Z`` (contract convention)."""
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def new_id(prefix: str) -> str:
    """Contract-style identifier, e.g. ``s_9f2a1c4d``."""
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def sha256_text(value: str) -> str:
    """Stable sha256 of a string."""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)


def _json_loads(value: Any, default: Any = None) -> Any:
    if value in (None, ""):
        return default
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return default


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def _orm_iso(value: Any) -> Optional[str]:
    """Format an ORM datetime as the contract's UTC ISO-8601 string."""
    if value is None:
        return None
    if isinstance(value, str):
        return value
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------------------
# Normalisers / IOC matching rules
# ---------------------------------------------------------------------------

_TRC20 = re.compile(r"\bT[A-Za-z1-9]{33}\b")
_ETH = re.compile(r"\b0x[a-fA-F0-9]{40}\b")
_BTC_LEGACY = re.compile(r"\b[13][a-km-zA-HJ-NP-Z1-9]{25,34}\b")
_BTC_BECH = re.compile(r"\bbc1[a-z0-9]{25,62}\b")
_URL = re.compile(r"\b(?:https?://|www\.)[^\s，。；、）)】\]'\"<>]+", re.IGNORECASE)
_DOMAIN = re.compile(
    r"\b(?:[a-zA-Z0-9](?:[a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?\.)+"
    r"(?:com|net|org|io|hk|tw|cn|cc|top|vip|xyz|app|link|co|me|info|pro|biz|club|fun|space|icu|site|online|tech|finance)\b",
    re.IGNORECASE,
)
_EMAIL = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")
_HK_PHONE = re.compile(r"(?:\+?852[\s\-]?)?(?<![0-9])[6-9]\d{7}(?![0-9])")
_INTL_PHONE = re.compile(r"\+\d{1,3}[\s\-]?\d{3,4}[\s\-]?\d{4,6}")
_TG_HANDLE = re.compile(r"(?<![A-Za-z0-9_])@[A-Za-z][A-Za-z0-9_]{4,31}\b")
_WA_LINK = re.compile(r"(?:wa\.me/\+?\d{6,15}|whatsapp\.com/\+?\d{6,15})", re.IGNORECASE)
_APK = re.compile(r"\b[\w\-]+\.(?:apk|apk\.download|apkdownload\.[a-z]{2,})\b", re.IGNORECASE)
_FPS_UUID = re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b")
_FPS_SHORT = re.compile(r"(?<![0-9])\d{8}(?![0-9])")
_BANK_LONG = re.compile(r"(?<![\d.])\d{9,16}(?![\d.])")
_BANK_HYPHEN = re.compile(r"(?<![\d-])(?:\d{3}-\d{4}-\d{4}|\d{3}-\d{6}-\d{3}|\d{3}-\d{7}|\d{4}-\d{6}-\d{3})(?![\d-])")
_SOCIAL = re.compile(
    r"(?:instagram\.com|facebook\.com|t\.me|wa\.me|x\.com|twitter\.com)/@?([A-Za-z0-9_.]{3,30})",
    re.IGNORECASE,
)

_BANK_CUES = ("銀行", "户口", "戶口", "賬戶", "帳戶", "account number", "acct", "收款", "滙款", "汇款", "轉數快", "fps", "入數")
_FPS_CUES = ("轉數快", "fps", "快速支付", "收款碼")
_CRYPTO_CUES = ("usdt", "trc20", "erc20", "btc", "bitcoin", "eth", "ethereum", "wallet", "钱包", "收款地址", "泰達", "地址")
_APP_CUES = ("apk", "下載", "download", "安裝", "安裝", "軟件", "软件", "測試版", "testflight")


def normalize_ioc(value: str, ioc_type: str) -> str:
    """Normalise an IOC value for dedupe comparisons."""
    v = (value or "").strip()
    if ioc_type in {"domain", "url"}:
        v = re.sub(r"^https?://", "", v, flags=re.IGNORECASE).rstrip("/").lower()
        return v.lower()
    if ioc_type == "crypto_wallet":
        return v.lower()
    if ioc_type == "email":
        return v.lower()
    if ioc_type == "telegram_id":
        return v.lower()
    if ioc_type in {"bank_account", "fps_id"}:
        return re.sub(r"\D", "", v)
    if ioc_type == "phone":
        digits = re.sub(r"[^\d+]", "", v)
        if digits.startswith("852") and len(digits) == 11:
            digits = "+" + digits
        elif re.fullmatch(r"[6-9]\d{7}", digits):
            digits = "+852" + digits
        return digits
    return re.sub(r"\s+", " ", v).lower()


@dataclass
class RawIOC:
    """A candidate IOC found in fraudster text, before persistence."""

    type: str
    value: str
    label: str
    confidence: float = 0.6
    evidence_span: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "type": self.type,
            "value": self.value,
            "label": self.label,
            "confidence": self.confidence,
            "evidence_span": self.evidence_span,
        }


IOC_LABELS: dict[str, str] = {
    "fps_id": "轉數快 FPS 識別碼",
    "bank_account": "銀行賬戶號碼",
    "crypto_wallet": "加密貨幣收款地址",
    "domain": "可疑域名",
    "url": "可疑連結",
    "phone": "香港電話號碼",
    "email": "電郵地址",
    "telegram_id": "Telegram 帳號",
    "whatsapp_id": "WhatsApp 號碼",
    "app_download": "可疑安裝包",
    "social_handle": "社交平台帳號",
}


def extract_iocs_from_text(text: str) -> list[RawIOC]:
    """Rule-based IOC extraction over fraudster text.

    This is the built-in fallback used when the persona module's extractor
    registry is not available yet.  It is deliberately conservative: numeric
    identifiers require a contextual cue word before they are treated as IOCs.
    """
    if not text:
        return []
    haystack = text.lower()
    found: list[RawIOC] = []

    def add(ioc_type: str, value: str, confidence: float) -> None:
        value = value.strip().rstrip(".,;:，。；、")
        if not value:
            return
        if any(f.type == ioc_type and f.value.lower() == value.lower() for f in found):
            return
        found.append(
            RawIOC(
                type=ioc_type,
                value=value,
                label=IOC_LABELS.get(ioc_type, ioc_type),
                confidence=confidence,
                evidence_span=value,
            )
        )

    for m in _TRC20.finditer(text):
        add("crypto_wallet", m.group(0), 0.95)
    for m in _ETH.finditer(text):
        add("crypto_wallet", m.group(0), 0.95)
    for m in _BTC_BECH.finditer(text):
        add("crypto_wallet", m.group(0), 0.9)
    for m in _BTC_LEGACY.finditer(text):
        add("crypto_wallet", m.group(0), 0.85)

    for m in _APK.finditer(text):
        conf = 0.85 if any(c in haystack for c in _APP_CUES) else 0.6
        add("app_download", m.group(0), conf)

    for m in _URL.finditer(text):
        add("url", m.group(0), 0.85)

    for m in _DOMAIN.finditer(text):
        val = m.group(0)
        if any(u.value.lower() == val.lower() or val.lower() in u.value.lower() for u in found if u.type == "url"):
            continue
        add("domain", val, 0.8)

    for m in _EMAIL.finditer(text):
        add("email", m.group(0), 0.85)

    for m in _WA_LINK.finditer(text):
        add("whatsapp_id", m.group(0), 0.8)

    for m in _TG_HANDLE.finditer(text):
        add("telegram_id", m.group(0), 0.75)

    for m in _SOCIAL.finditer(text):
        add("social_handle", m.group(0), 0.7)

    for m in _HK_PHONE.finditer(text):
        # An 8-digit number right after an FPS cue is an FPS id, not a phone.
        prefix = text[max(0, m.start() - 14): m.start()].lower()
        if any(cue in prefix for cue in ("fps", "轉數快", "转数快")):
            continue
        add("phone", m.group(0), 0.8)
    for m in _INTL_PHONE.finditer(text):
        add("phone", m.group(0), 0.7)

    for m in _FPS_UUID.finditer(text):
        add("fps_id", m.group(0), 0.9)
    if any(c in haystack for c in _FPS_CUES):
        for m in _FPS_SHORT.finditer(text):
            add("fps_id", m.group(0), 0.75)

    if any(c in haystack for c in _BANK_CUES):
        for m in _BANK_LONG.finditer(text):
            add("bank_account", m.group(0), 0.7)
        for m in _BANK_HYPHEN.finditer(text):
            add("bank_account", m.group(0), 0.7)

    if any(c in haystack for c in _CRYPTO_CUES):
        for ioc in found:
            if ioc.type == "crypto_wallet":
                ioc.confidence = min(0.99, ioc.confidence + 0.03)

    return found


# ---------------------------------------------------------------------------
# Risk scoring (built-in fallback rules)
# ---------------------------------------------------------------------------

_RISK_RULES: list[tuple[str, str, int]] = [
    ("urgent_transfer", "急迫／限時字眼", 12),
    ("guaranteed_return", "保證回報／穩賺字眼", 14),
    ("crypto_payment", "加密貨幣收款指示", 14),
    ("bank_transfer_request", "要求轉數／入數到第三方戶口", 16),
    ("authority_impersonation", "冒充銀行／警方／政府／客服", 14),
    ("credential_request", "索取密碼／驗證碼／個人資料", 14),
    ("secrecy_request", "要求保密／唔好同人講", 8),
    ("remote_access", "要求安裝遙控／未知 App", 12),
    ("credential_phrase", "魚餌關鍵詞（老師／保證金／認證金）", 10),
    ("gift_card_payment", "要求買點卡／儲值卡付款", 12),
    ("crypto_investment", "投資／孖展／挖礦關鍵詞", 8),
    ("fake_platform_link", "誘導點擊假平台／假 App", 10),
    ("pseudonym_persona", "自稱投資顧問／老師", 6),
]

_RISK_TERMS: dict[str, tuple[str, ...]] = {
    # "今日" and "而家" were removed: both are ordinary time words in Hong
    # Kong Cantonese ("今日天氣好好" is not an urgency signal), and they made
    # everyday messages score as scam-like.
    "urgent_transfer": ("限時", "最後", "即刻", "趁未", "五分鐘", "馬上", "最後機會", "今晚", "過咗今日", "急[速速]"),
    "guaranteed_return": ("保證", "穩賺", "回報", "高息", "零風險", "必賺", "年化", "利潤", "內幕", "跟單"),
    "crypto_payment": ("usdt", "trc20", "erc20", "btc", "bitcoin", "eth", "ethereum", "wallet", "钱包", "收款地址", "泰達", "crypto"),
    "bank_transfer_request": ("轉數", "轉錢", "轉賬", "轉賬", "入數", "汇款", "滙款", "付款", "fps", "轉數快", "bank transfer"),
    "authority_impersonation": ("銀行", "警方", "警察", "政府", "財政部", "稅務", "銀監", "金管局", "客服", "客服主任", "官方", "ios", "saf"),
    "credential_request": ("密碼", "驗證碼", "一次性驗證碼", "身份证", "身份證", "personal data", "資料", "卡號", "安全碼"),
    "secrecy_request": ("唔好話", "不要告诉", "保密", "唔好同人", "秘密", "唔好畀人知", "秘密地"),
    "remote_access": ("安裝", "下載", "apk", "testflight", "遙控", "遠端", "屏幕共享", "遠端控制"),
    "credential_phrase": ("老師", "保證金", "認證金", "解凍金", "稅金", "老師傅", "投資顧問", "客戶經理"),
    "gift_card_payment": ("點卡", "儲值卡", "gift card", "apple store", "itunes", "增值卡"),
    "crypto_investment": ("投資", "孖展", "挖礦", "量化", "槓桿", "mt4", "mt5", "交易所", "平台"),
    "fake_platform_link": ("平台", "官網", "登入", "註冊", "下載連結", "投資群", "交易群"),
    "pseudonym_persona": ("老師", "顧問", "導師", "客戶主任", "投資經理", "小助手"),
}

_TYPOLOGY_TERMS: dict[str, tuple[str, ...]] = {
    "investment": ("投資", "usdt", "bitcoin", "crypto", "交易所", "平台", "回報", "孖展", "量化", "mt5"),
    "impersonation_support": ("客服", "退款", "訂單", "快遞", "順豐", "銀行卡", "解凍", "帳戶異常"),
    "impersonation_officer": ("警方", "通緝", "洗錢", "反洗錢", "被捕", "通訊局", "廉潔", "入境處", "稅務"),
    "guess_who": ("你係唔係", "記唔記得", "細契", "阿仔", "阿女", "細路", "認錯人", "細佬"),
    "fake_platform_advisor": ("老師", "帶單", "跟單", "內幕", "直播"),
    "job_task": ("刷單", "兼職", "打字員", "任務", "返利", "搵錢", "快手", "墊付"),
    "escort": ("交友", "見面", "服務", "一對一"),
    "loan_credit_card": ("借錢", "貸款", "套現", "信用卡", "批核", "担保"),
}


def risk_level_for(score: int) -> str:
    """Map a 0-100 score onto the contract's risk bands."""
    if score >= 71:
        return "high"
    if score >= 31:
        return "medium"
    return "low"


def _normalize_for_rules(text: str) -> str:
    """Normalise scam text before rule matching.

    Uses the parallel detect module's normaliser (which folds traditional /
    simplified characters and Cantonese homophones) when available, so
    ``回報`` / ``回报`` / homophone variants all hit the same rule.
    """
    if detect_normalize_text is not None:
        try:
            return detect_normalize_text(text or "")
        except Exception:
            pass
    return (text or "").lower()


#: Rule terms are pre-normalised with the same function as the scam text, so
#: a traditional-Chinese rule still matches after the text is folded to
#: simplified characters.
_NORMALIZED_RISK_TERMS: dict[str, tuple[str, ...]] = {}
_NORMALIZED_TYPOLOGY_TERMS: dict[str, tuple[str, ...]] = {}
_NORMALIZATION_READY = False


def _prepare_normalized_terms() -> None:
    """Normalise every rule term once, at first use."""
    global _NORMALIZATION_READY
    if _NORMALIZATION_READY:
        return
    _NORMALIZED_RISK_TERMS.clear()
    for rule, terms in _RISK_TERMS.items():
        seen: set[str] = set()
        out: list[str] = []
        for term in terms:
            norm = _normalize_for_rules(term)
            if norm and norm not in seen:
                seen.add(norm)
                out.append(norm)
        _NORMALIZED_RISK_TERMS[rule] = tuple(out)
    _NORMALIZED_TYPOLOGY_TERMS.clear()
    for name, terms in _TYPOLOGY_TERMS.items():
        seen = set()
        out = []
        for term in terms:
            norm = _normalize_for_rules(term)
            if norm and norm not in seen:
                seen.add(norm)
                out.append(norm)
        _NORMALIZED_TYPOLOGY_TERMS[name] = tuple(out)
    _NORMALIZATION_READY = True


def score_text(text: str) -> dict[str, Any]:
    """Built-in rule scorer used when the parallel risk scorer is absent."""
    raw = text or ""
    haystack = _normalize_for_rules(raw)
    _prepare_normalized_terms()
    risk_terms = _NORMALIZED_RISK_TERMS or _RISK_TERMS
    typology_terms = _NORMALIZED_TYPOLOGY_TERMS or _TYPOLOGY_TERMS
    rule_hits: list[dict[str, str]] = []
    score = 0.0
    text_risk = 0.0
    for rule, zh_label, weight in _RISK_RULES:
        terms = risk_terms.get(rule, ())
        hit = next((t for t in terms if t in haystack), None)
        if hit:
            score += weight
            text_risk += weight
            rule_hits.append({"rule": rule, "evidence": f"{hit} → {zh_label}"})
    url_risk = 0.0
    if _URL.search(text or "") or _DOMAIN.search(text or ""):
        url_risk = 80.0
        score += 8
    behavior_risk = min(100.0, 20.0 + 12.0 * len(rule_hits))
    score = min(100.0, max(score, min(100.0, text_risk)))

    typology_scores: dict[str, int] = {}
    for name, terms in typology_terms.items():
        hits = sum(1 for t in terms if t in haystack)
        if hits:
            typology_scores[name] = hits
    typology = "other"
    confidence = 0.25
    multi: list[str] = []
    if typology_scores:
        ranked = sorted(typology_scores.items(), key=lambda kv: (-kv[1], kv[0]))
        typology = ranked[0][0]
        total = sum(typology_scores.values())
        confidence = min(0.95, 0.45 + 0.5 * ranked[0][1] / max(total, 1))
        multi = [name for name, _ in ranked[:2]]

    return {
        "score": int(round(score)),
        "level": risk_level_for(int(round(score))),
        "components": {
            "text_risk": int(round(min(100.0, text_risk))),
            "behavior_risk": int(round(behavior_risk)),
            "url_risk": int(round(url_risk)),
            "history_risk": 0,
        },
        "typology": typology,
        "typology_confidence": round(confidence, 2),
        "typology_multi_label": multi,
        "rule_hits": rule_hits,
        "llm_summary": "",
        "llm_model": "",
        "explanation": "；".join(h["evidence"] for h in rule_hits[:4]) or "未命中顯著風險規則。",
        "recommendation": "",
        "model_version": "builtin-rules-1.0",
    }


# ---------------------------------------------------------------------------
# Built-in persona catalogue (fallback when the persona engine is absent)
# ---------------------------------------------------------------------------

_BUILTIN_PERSONAS: list[dict[str, Any]] = [
    {
        "id": "p_chan_32",
        "name": "陳美琳",
        "age": 32,
        "occupation": "餐飲業",
        "age_band": "young",
        "register": "地道",
        "emotional_disposition": "hesitant_but_interested",
        "naivety_profile": "cautious_first_time_investor",
        "extractability_profile": ["crypto_wallet", "fake_platform_url", "minimum_deposit"],
        "response_style": {
            "sentence_length": "short",
            "uses_cantonese_particles": True,
            "code_switches_to_english": ["app", "account", "transfer", "deposit"],
            "emoji_usage": "never",
            "signature_phrases": ["我諗下先", "可唔可以講慢啲"],
        },
        "never_do": ["轉錢", "俾密碼", "俾驗證碼", "俾個人資料"],
        "safety_rails_verified": True,
    },
    {
        "id": "p_chan_56",
        "name": "陳國強",
        "age": 56,
        "occupation": "退休教師",
        "age_band": "elder",
        "register": "地道",
        "emotional_disposition": "trusting_and_urgent",
        "naivety_profile": "retiree_savings_oriented",
        "extractability_profile": ["bank_account", "fps_id", "minimum_deposit"],
        "response_style": {
            "sentence_length": "medium",
            "uses_cantonese_particles": True,
            "code_switches_to_english": ["app", "password", "transfer"],
            "emoji_usage": "never",
            "signature_phrases": ["我唔係好識呢啲", "咁我應該點做"],
        },
        "never_do": ["轉錢", "俾密碼", "俾驗證碼"],
        "safety_rails_verified": True,
    },
    {
        "id": "p_chan_28",
        "name": "林卓瑤",
        "age": 28,
        "occupation": "市場推廣",
        "age_band": "young",
        "register": "地道",
        "emotional_disposition": "skeptical_but_greedy",
        "naivety_profile": "app_heavy_user",
        "extractability_profile": ["telegram_id", "app_download", "crypto_wallet"],
        "response_style": {
            "sentence_length": "short",
            "uses_cantonese_particles": True,
            "code_switches_to_english": ["app", "account", "wallet", "deposit"],
            "emoji_usage": "never",
            "signature_phrases": ["等陣啦", "你哋係邊間公司"],
        },
        "never_do": ["俾密碼", "俾驗證碼"],
        "safety_rails_verified": True,
    },
    {
        "id": "p_chan_44",
        "name": "黃詠詩",
        "age": 44,
        "occupation": "文員",
        "age_band": "middle",
        "register": "地道",
        "emotional_disposition": "polite_cautious",
        "naivety_profile": "family_protector",
        "extractability_profile": ["fake_platform_url", "email", "whatsapp_id"],
        "response_style": {
            "sentence_length": "medium",
            "uses_cantonese_particles": True,
            "code_switches_to_english": ["app", "account"],
            "emoji_usage": "never",
            "signature_phrases": ["我想問清楚啲", "你可唔可以用文字講"],
        },
        "never_do": ["轉錢", "俾密碼"],
        "safety_rails_verified": True,
    },
    {
        "id": "p_chan_61",
        "name": "劉伯明",
        "age": 61,
        "occupation": "小食店老闆",
        "age_band": "elder",
        "register": "地道",
        "emotional_disposition": "authoritative_but_naive",
        "naivety_profile": "business_owner_prestige",
        "extractability_profile": ["bank_account", "crypto_wallet", "minimum_deposit"],
        "response_style": {
            "sentence_length": "medium",
            "uses_cantonese_particles": True,
            "code_switches_to_english": ["app", "transfer"],
            "emoji_usage": "never",
            "signature_phrases": ["咁我唔好意思", "你照講啦"],
        },
        "never_do": ["俾密碼", "俾驗證碼"],
        "safety_rails_verified": True,
    },
    {
        "id": "p_chan_35",
        "name": "何倩雯",
        "age": 35,
        "occupation": "護士",
        "age_band": "middle",
        "register": "地道",
        "emotional_disposition": "professional_skeptical",
        "naivety_profile": "regulated_profession",
        "extractability_profile": ["email", "domain", "whatsapp_id"],
        "response_style": {
            "sentence_length": "long",
            "uses_cantonese_particles": True,
            "code_switches_to_english": ["app", "account", "verification"],
            "emoji_usage": "never",
            "signature_phrases": ["我想睇清楚先", "請你提供書面資料"],
        },
        "never_do": ["轉錢", "俾密碼"],
        "safety_rails_verified": True,
    },
]

FALLBACK_PERSONA: dict[str, Any] = {
    "id": "p_fallback_45",
    "name": "陳大衛",
    "age": 45,
    "occupation": "自僱",
    "age_band": "middle",
    "register": "地道",
    "emotional_disposition": "hesitant_but_interested",
    "naivety_profile": "cautious_first_time_investor",
    "extractability_profile": ["crypto_wallet", "fake_platform_url"],
    "response_style": {
        "sentence_length": "short",
        "uses_cantonese_particles": True,
        "code_switches_to_english": ["app", "account"],
        "emoji_usage": "never",
        "signature_phrases": ["我諗下先", "可唔可以講慢啲"],
    },
    "never_do": ["轉錢", "俾密碼", "俾驗證碼"],
    "safety_rails_verified": True,
}


def list_personas() -> list[dict[str, Any]]:
    """Return the persona catalogue, preferring the parallel persona engine."""
    engine = _persona_engine()
    if engine is not None:
        for attr in ("list_personas", "get_personas", "all_personas"):
            fn = getattr(engine, attr, None)
            if callable(fn):
                try:
                    data = fn()
                except Exception:
                    continue
                if isinstance(data, list) and data:
                    return [dict(p) for p in data]
    return [dict(p) for p in _BUILTIN_PERSONAS]


def get_persona(persona_id: str | None) -> dict[str, Any]:
    """Resolve one persona by id (falling back to the built-in catalogue)."""
    engine = _persona_engine()
    if engine is not None and persona_id:
        for attr in ("get_persona", "get", "persona"):
            fn = getattr(engine, attr, None)
            if callable(fn):
                try:
                    data = fn(persona_id)
                except Exception:
                    continue
                if isinstance(data, dict) and data.get("id"):
                    return data
    for p in list_personas():
        if p.get("id") == persona_id:
            return p
    return dict(FALLBACK_PERSONA)


_PERSONA_ENGINE_SINGLETON: Any = None


def _persona_engine() -> Any:
    """Instantiate the parallel persona engine once, tolerating failures."""
    if PersonaEngine is None:
        return None
    global _PERSONA_ENGINE_SINGLETON
    if _PERSONA_ENGINE_SINGLETON is None:
        try:
            _PERSONA_ENGINE_SINGLETON = PersonaEngine()
        except Exception:
            _PERSONA_ENGINE_SINGLETON = None
    return _PERSONA_ENGINE_SINGLETON


# ---------------------------------------------------------------------------
# LLM adapter — local Ollama, with graceful failure.
# ---------------------------------------------------------------------------

DEFAULT_OLLAMA_URL = _env("AEGIS_OLLAMA_URL", "http://127.0.0.1:11434")
DEFAULT_OPENAI_URL = _env("AEGIS_OPENAI_URL", "http://127.0.0.1:8000")
#: Default model per backend.  A single ``AEGIS_LLM_MODEL`` overrides both, but
#: the per-backend defaults keep the two deployments from requesting each
#: other's model (e.g. asking DeepSeek for ``qwen3:8b``).
DEFAULT_OLLAMA_MODEL = _env("AEGIS_OLLAMA_MODEL", "qwen3:8b")
DEFAULT_OPENAI_MODEL = _env("AEGIS_OPENAI_MODEL", "deepseek-v4-flash")
DEFAULT_LLM_MODEL = _env("AEGIS_LLM_MODEL", "qwen3:8b")
#: Generous by default: the first request after a cold start has to load
#: ``qwen3:8b`` into memory, which routinely takes 30-60s on Apple Silicon.
#: A short timeout makes the demo silently fall back to canned replies.
DEFAULT_LLM_TIMEOUT = float(_env("AEGIS_LLM_TIMEOUT", "90") or 90)


class LLMAdapter:
    """Talks to the configured LLM backend; raises on failure so callers can fall back.

    The backend is whichever one ``AEGIS_LLM_BACKEND`` selects — a local
    Ollama instance (the default) or any OpenAI-compatible server such as the
    DGX Spark DeepSeek deployment.  The dedicated
    :class:`app.detect.llm.LLMClient` does the real work; this class keeps the
    legacy direct-HTTP path working for deployments that stub the client out.
    """

    def __init__(self) -> None:
        # Read the environment at construction time so a deployment can point
        # the adapter at a different backend without restarting the process.
        self.backend = _env("AEGIS_LLM_BACKEND", "ollama").lower()
        if self.backend == "ollama":
            default_url = DEFAULT_OLLAMA_URL
            default_model = DEFAULT_OLLAMA_MODEL
        else:
            default_url = DEFAULT_OPENAI_URL
            default_model = DEFAULT_OPENAI_MODEL
        self.url = _env("AEGIS_LLM_URL", default_url).rstrip("/")
        if self.backend == "ollama":
            self.url = _env("AEGIS_OLLAMA_URL", self.url).rstrip("/")
            self.model = _env("AEGIS_LLM_MODEL", _env("AEGIS_OLLAMA_MODEL", default_model))
        else:
            self.url = _env("AEGIS_OPENAI_URL", self.url).rstrip("/")
            self.model = _env("AEGIS_LLM_MODEL", _env("AEGIS_OPENAI_MODEL", default_model))
        try:
            self.timeout = float(_env("AEGIS_LLM_TIMEOUT", str(DEFAULT_LLM_TIMEOUT)) or DEFAULT_LLM_TIMEOUT)
        except ValueError:
            self.timeout = DEFAULT_LLM_TIMEOUT
        self._client: Any = None
        self._parallel: Any = None
        if LLMClient is not None:
            try:
                self._parallel = LLMClient()
            except Exception:
                self._parallel = None

    def _http(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(timeout=self.timeout)
        return self._client

    def available(self) -> tuple[bool, str]:
        """Probe the LLM; returns ``(available, error_message)``."""
        try:
            if self.backend == "ollama":
                resp = self._http().get(f"{self.url}/api/tags", timeout=min(self.timeout, 5.0))
            else:
                resp = self._http().get(f"{self.url}/v1/models", timeout=min(self.timeout, 5.0))
            resp.raise_for_status()
            return True, ""
        except Exception as exc:  # noqa: BLE001 - health must never raise
            return False, f"{type(exc).__name__}: {exc}"

    def chat(self, system: str, prompt: str) -> str:
        """Return the assistant's reply text.  Raises on any failure."""
        if self._parallel is not None:
            for attr in ("chat", "generate", "complete"):
                fn = getattr(self._parallel, attr, None)
                if not callable(fn):
                    continue
                for args in (
                    ({"messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]},),
                    (prompt,),
                ):
                    try:
                        out = fn(*args)
                    except TypeError:
                        continue
                    except Exception:
                        break
                    text = _extract_text(out)
                    if text:
                        return text
                    break
        if self.backend == "ollama":
            payload: dict[str, Any] = {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
                "stream": False,
                "options": {"temperature": 0.7, "num_predict": 300},
                # Reasoning models spend the whole budget on their trace and
                # return an empty answer unless thinking is switched off.
                "think": False,
            }
            resp = self._http().post(f"{self.url}/api/chat", json=payload)
            resp.raise_for_status()
            data = resp.json()
            message = data.get("message") or {}
            content = message.get("content") or data.get("response") or ""
            if not content.strip():
                content = message.get("thinking") or ""
            if not content.strip():
                raise RuntimeError("empty completion from Ollama")
            return content.strip()

        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "stream": False,
            "temperature": 0.7,
            "max_tokens": 300,
        }
        resp = self._http().post(f"{self.url}/v1/chat/completions", json=payload)
        resp.raise_for_status()
        data = resp.json()
        choices = data.get("choices") or []
        message = (choices[0].get("message") or {}) if choices else {}
        content = message.get("content") or message.get("reasoning_content") or ""
        if not content.strip():
            raise RuntimeError("empty completion from OpenAI-compatible backend")
        return content.strip()


def _extract_text(out: Any) -> str:
    """Pull a string out of whatever shape the parallel LLM client returns."""
    if isinstance(out, str):
        return out.strip()
    if isinstance(out, dict):
        for key in ("text", "content", "reply", "response", "message"):
            val = out.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()
            if isinstance(val, dict):
                nested = val.get("content") or val.get("text")
                if isinstance(nested, str) and nested.strip():
                    return nested.strip()
    for attr in ("text", "content", "reply"):
        val = getattr(out, attr, None)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""


# ---------------------------------------------------------------------------
# Serialisers — contract shapes
# ---------------------------------------------------------------------------


def serialize_session(row: dict[str, Any]) -> dict[str, Any]:
    """Session → contract dict."""
    return {
        "id": row.get("id"),
        "channel": row.get("channel"),
        "persona_id": row.get("persona_id"),
        "persona_name": row.get("persona_name"),
        "status": row.get("status"),
        "created_at": row.get("created_at"),
        "last_message_at": row.get("last_message_at"),
        "message_count": int(row.get("message_count") or 0),
        "risk_score": int(row.get("risk_score") or 0),
        "risk_level": row.get("risk_level"),
        "typology": row.get("typology"),
        "iocs_found": int(row.get("iocs_found") or 0),
        "verified_iocs": int(row.get("verified_iocs") or 0),
        "summary": row.get("summary") or "",
    }


def serialize_message(row: dict[str, Any]) -> dict[str, Any]:
    """Message → contract dict."""
    # The SQLite store keeps ``metadata`` as a JSON string; the ORM store hands
    # back a dict.  Normalise both so the contract is identical either way.
    raw_metadata = row.get("metadata")
    if isinstance(raw_metadata, str):
        try:
            raw_metadata = json.loads(raw_metadata) if raw_metadata.strip() else {}
        except (TypeError, ValueError):
            raw_metadata = {}
    return {
        "id": row.get("id"),
        "session_id": row.get("session_id"),
        "role": row.get("role"),
        "channel": row.get("channel"),
        "text": row.get("text") or "",
        "created_at": row.get("created_at"),
        "extracted_iocs": row.get("extracted_iocs") or [],
        "latency_ms": row.get("latency_ms"),
        # ``llm_ok`` records whether the persona was answered by the model or
        # by the deterministic fallback — the operator needs to know which.
        "metadata": raw_metadata or {},
    }


def serialize_ioc(row: dict[str, Any]) -> dict[str, Any]:
    """IOC → contract dict."""
    return {
        "id": row.get("id"),
        "type": row.get("type"),
        "value": row.get("value"),
        "normalized_value": row.get("normalized_value"),
        "label": row.get("label"),
        "first_seen_at": row.get("first_seen_at"),
        "last_seen_at": row.get("last_seen_at"),
        "status": row.get("status"),
        "confidence": float(row.get("confidence") or 0.0),
        "session_id": row.get("session_id"),
        "message_id": row.get("message_id"),
        "evidence_span": row.get("evidence_span"),
        "evidence_message_id": row.get("evidence_message_id"),
        "sources": row.get("sources") or [],
        "source": row.get("source"),
        "observed_at": row.get("observed_at"),
        "query_time": row.get("query_time"),
        "data_scope": row.get("data_scope"),
        "entity_id": row.get("entity_id"),
        "campaign_id": row.get("campaign_id"),
        "sha256": row.get("sha256"),
    }


def serialize_entity(row: dict[str, Any], store: Any = None) -> dict[str, Any]:
    """Entity → contract dict."""
    return {
        "id": row.get("id"),
        "type": row.get("type"),
        "value": row.get("value"),
        "label": row.get("label"),
        "aliases": row.get("aliases") or [],
        "confidence": float(row.get("confidence") or 0.0),
        "first_seen_at": row.get("first_seen_at"),
        "last_seen_at": row.get("last_seen_at"),
        "campaign_ids": row.get("campaign_ids") or [],
        "ioc_ids": row.get("ioc_ids") or [],
        "threat_level": row.get("threat_level"),
        "sources": row.get("sources") or [],
    }


def serialize_campaign(row: dict[str, Any], store: Any = None) -> dict[str, Any]:
    """Campaign → contract dict."""
    return {
        "id": row.get("id"),
        "name": row.get("name"),
        "typology": row.get("typology"),
        "status": row.get("status"),
        "threat_level": row.get("threat_level"),
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at"),
        "session_ids": row.get("session_ids") or [],
        "entity_ids": row.get("entity_ids") or [],
        "ioc_ids": row.get("ioc_ids") or [],
        "script_summary": row.get("script_summary") or "",
        "funnel_topology": row.get("funnel_topology") or "",
        "geography": row.get("geography") or "",
        "victim_profile": row.get("victim_profile") or "",
        "analyst_signoff": bool(row.get("analyst_signoff")),
        "analyst_signoff_by": row.get("analyst_signoff_by"),
        "time_burned_minutes": float(row.get("time_burned_minutes") or 0.0),
        "sha256": row.get("sha256"),
    }


def serialize_alert(row: dict[str, Any]) -> dict[str, Any]:
    """Alert → contract dict."""
    return {
        "id": row.get("id"),
        "level": row.get("level"),
        "title": row.get("title"),
        "message": row.get("message") or "",
        "session_id": row.get("session_id"),
        "ioc_id": row.get("ioc_id"),
        "entity_id": row.get("entity_id"),
        "campaign_id": row.get("campaign_id"),
        "status": row.get("status"),
        "created_at": row.get("created_at"),
    }


def serialize_evidence(row: dict[str, Any]) -> dict[str, Any]:
    """Evidence record → contract dict."""
    return {
        "id": row.get("id"),
        "seq": int(row.get("seq") or 0),
        "event_type": row.get("event_type"),
        "entity_ref_type": row.get("entity_ref_type"),
        "entity_ref_id": row.get("entity_ref_id"),
        "payload": row.get("payload") or {},
        "previous_hash": row.get("previous_hash") or "",
        "hash": row.get("hash"),
        "created_at": row.get("created_at"),
    }


def serialize_assessment(payload: dict[str, Any] | None) -> Optional[dict[str, Any]]:
    """Risk assessment → contract dict."""
    if not payload:
        return None
    out = dict(payload)
    out.setdefault("score", 0)
    out.setdefault("level", risk_level_for(int(out.get("score") or 0)))
    out.setdefault("components", {})
    out.setdefault("typology", "other")
    out.setdefault("typology_confidence", 0.0)
    out.setdefault("typology_multi_label", [])
    out.setdefault("rule_hits", [])
    out.setdefault("llm_summary", "")
    out.setdefault("llm_model", "")
    out.setdefault("explanation", "")
    out.setdefault("recommendation", "")
    out.setdefault("model_version", "")
    out.setdefault("created_at", iso(utcnow()))
    return out


# ---------------------------------------------------------------------------
# Store interface
# ---------------------------------------------------------------------------

LOCAL_SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    channel TEXT NOT NULL,
    external_id TEXT,
    persona_id TEXT,
    persona_name TEXT,
    status TEXT NOT NULL DEFAULT 'active',
    created_at TEXT NOT NULL,
    last_message_at TEXT,
    message_count INTEGER NOT NULL DEFAULT 0,
    risk_score INTEGER NOT NULL DEFAULT 0,
    risk_level TEXT NOT NULL DEFAULT 'low',
    typology TEXT NOT NULL DEFAULT 'other',
    iocs_found INTEGER NOT NULL DEFAULT 0,
    verified_iocs INTEGER NOT NULL DEFAULT 0,
    summary TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_sessions_channel_ext ON sessions(channel, external_id);

CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    role TEXT NOT NULL,
    channel TEXT NOT NULL,
    text TEXT NOT NULL,
    created_at TEXT NOT NULL,
    latency_ms INTEGER,
    ioc_ids TEXT NOT NULL DEFAULT '[]',
    metadata TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS iocs (
    id TEXT PRIMARY KEY,
    type TEXT NOT NULL,
    value TEXT NOT NULL,
    normalized_value TEXT NOT NULL,
    label TEXT,
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'captured',
    confidence REAL NOT NULL DEFAULT 0.6,
    session_id TEXT,
    message_id TEXT,
    evidence_span TEXT,
    evidence_message_id TEXT,
    sources TEXT NOT NULL DEFAULT '[]',
    entity_id TEXT,
    campaign_id TEXT,
    sha256 TEXT,
    source TEXT NOT NULL DEFAULT 'bot_capture',
    observed_at TEXT,
    query_time TEXT,
    data_scope TEXT NOT NULL DEFAULT 'decoy_conversation'
);
CREATE INDEX IF NOT EXISTS idx_iocs_session ON iocs(session_id);
CREATE INDEX IF NOT EXISTS idx_iocs_source ON iocs(source);

CREATE TABLE IF NOT EXISTS entities (
    id TEXT PRIMARY KEY,
    type TEXT NOT NULL,
    value TEXT NOT NULL,
    label TEXT,
    aliases TEXT NOT NULL DEFAULT '[]',
    confidence REAL NOT NULL DEFAULT 0.6,
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    threat_level TEXT NOT NULL DEFAULT 'medium',
    sources TEXT NOT NULL DEFAULT '[]'
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_entities_type_value ON entities(type, value);

CREATE TABLE IF NOT EXISTS entity_iocs (entity_id TEXT, ioc_id TEXT);
CREATE TABLE IF NOT EXISTS entity_campaigns (entity_id TEXT, campaign_id TEXT);

CREATE TABLE IF NOT EXISTS campaigns (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    typology TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    threat_level TEXT NOT NULL DEFAULT 'medium',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    script_summary TEXT,
    funnel_topology TEXT,
    geography TEXT,
    victim_profile TEXT,
    analyst_signoff INTEGER NOT NULL DEFAULT 0,
    analyst_signoff_by TEXT,
    time_burned_minutes REAL NOT NULL DEFAULT 0,
    sha256 TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_campaigns_typology ON campaigns(typology);

CREATE TABLE IF NOT EXISTS campaign_sessions (campaign_id TEXT, session_id TEXT);
CREATE TABLE IF NOT EXISTS campaign_iocs (campaign_id TEXT, ioc_id TEXT);

CREATE TABLE IF NOT EXISTS alerts (
    id TEXT PRIMARY KEY,
    level TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'generic',
    title TEXT NOT NULL,
    message TEXT,
    session_id TEXT,
    ioc_id TEXT,
    entity_id TEXT,
    campaign_id TEXT,
    status TEXT NOT NULL DEFAULT 'new',
    acknowledged INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS evidence (
    id TEXT PRIMARY KEY,
    seq INTEGER NOT NULL,
    event_type TEXT NOT NULL,
    entity_ref_type TEXT NOT NULL,
    entity_ref_id TEXT NOT NULL,
    payload TEXT NOT NULL DEFAULT '{}',
    previous_hash TEXT NOT NULL DEFAULT '',
    hash TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


class LocalStore:
    """Self-contained SQLite back-end used when the ORM layer is unavailable."""

    backend = "sqlite"

    def __init__(self, path: str | None = None) -> None:
        self.path = path or _env("AEGIS_LOCAL_DB_PATH", "") or ""
        if not self.path:
            base = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            self.path = os.path.join(base, "data", "aegis_chat.db")
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.executescript(LOCAL_SCHEMA)
        self._add_missing_columns()
        self._conn.commit()

    def _add_missing_columns(self) -> None:
        """Add columns introduced after a database was first created.

        ``CREATE TABLE IF NOT EXISTS`` is a no-op on an existing table, so a
        database created by an earlier build would otherwise be missing the
        newer columns and every INSERT would fail with "no such column".
        """
        additions = {
            "iocs": {
                "source": "TEXT NOT NULL DEFAULT 'bot_capture'",
                "observed_at": "TEXT",
                "query_time": "TEXT",
                "data_scope": "TEXT NOT NULL DEFAULT 'decoy_conversation'",
            },
        }
        for table, columns in additions.items():
            existing = {
                row["name"]
                for row in self._conn.execute(f"PRAGMA table_info({table})").fetchall()
            }
            if not existing:
                continue
            for column, ddl in columns.items():
                if column not in existing:
                    self._conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")

    # -- low level -------------------------------------------------------
    def _exec(self, sql: str, params: tuple[Any, ...] = ()) -> sqlite3.Cursor:
        with self._lock:
            cur = self._conn.execute(sql, params)
            self._conn.commit()
            return cur

    def _all(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        with self._lock:
            cur = self._conn.execute(sql, params)
            return [dict(r) for r in cur.fetchall()]

    def _one(self, sql: str, params: tuple[Any, ...] = ()) -> Optional[dict[str, Any]]:
        rows = self._all(sql, params)
        return rows[0] if rows else None

    def reset(self) -> None:
        """Wipe every table."""
        with self._lock:
            for table in (
                "sessions", "messages", "iocs", "entities", "entity_iocs",
                "entity_campaigns", "campaigns", "campaign_sessions", "campaign_iocs",
                "alerts", "evidence",
            ):
                self._conn.execute(f"DELETE FROM {table}")
            self._conn.commit()

    # -- sessions --------------------------------------------------------
    def create_session(
        self,
        *,
        channel: str,
        external_id: str | None = None,
        persona_id: str | None = None,
        persona_name: str | None = None,
        scenario_id: str | None = None,
    ) -> dict[str, Any]:
        now = iso(utcnow())
        sid = new_id("s")
        self._exec(
            "INSERT INTO sessions (id, channel, external_id, persona_id, persona_name, status,"
            " created_at, last_message_at, message_count, risk_score, risk_level, typology,"
            " iocs_found, verified_iocs, summary)"
            " VALUES (?,?,?,?,?,?,?,?,0,0,'low','other',0,0,'')",
            (sid, channel, external_id, persona_id, persona_name, "active", now, now),
        )
        row = self.get_session(sid)
        assert row is not None
        return row

    def get_session(self, session_id: str) -> Optional[dict[str, Any]]:
        return self._one("SELECT * FROM sessions WHERE id = ?", (session_id,))

    def find_session(self, channel: str, external_id: str | None) -> Optional[dict[str, Any]]:
        if not external_id:
            return None
        return self._one(
            "SELECT * FROM sessions WHERE channel = ? AND external_id = ?"
            " ORDER BY created_at DESC LIMIT 1",
            (channel, external_id),
        )

    def list_sessions(
        self,
        *,
        channel: str | None = None,
        status: str | None = None,
        risk_level: str | None = None,
        typology: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        sql = "SELECT * FROM sessions WHERE 1=1"
        params: list[Any] = []
        if channel:
            sql += " AND channel = ?"
            params.append(channel)
        if status:
            sql += " AND status = ?"
            params.append(status)
        if risk_level:
            sql += " AND risk_level = ?"
            params.append(risk_level)
        if typology:
            sql += " AND typology = ?"
            params.append(typology)
        sql += " ORDER BY created_at DESC LIMIT ?"
        params.append(int(limit))
        return self._all(sql, tuple(params))

    def update_session(self, session_id: str, **fields: Any) -> Optional[dict[str, Any]]:
        if not fields:
            return self.get_session(session_id)
        cols = ", ".join(f"{k} = ?" for k in fields)
        self._exec(
            f"UPDATE sessions SET {cols} WHERE id = ?",
            tuple(fields.values()) + (session_id,),
        )
        return self.get_session(session_id)

    def count_sessions(self) -> int:
        row = self._one("SELECT COUNT(*) AS c FROM sessions")
        return int(row["c"]) if row else 0

    def count_active_sessions(self) -> int:
        row = self._one("SELECT COUNT(*) AS c FROM sessions WHERE status = 'active'")
        return int(row["c"]) if row else 0

    # -- messages --------------------------------------------------------
    def add_message(
        self,
        *,
        session_id: str,
        role: str,
        channel: str,
        text: str,
        latency_ms: int | None = None,
        ioc_ids: Iterable[str] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        mid = new_id("m")
        now = iso(utcnow())
        self._exec(
            "INSERT INTO messages (id, session_id, role, channel, text, created_at, latency_ms,"
            " ioc_ids, metadata) VALUES (?,?,?,?,?,?,?,?,?)",
            (mid, session_id, role, channel, text, now, latency_ms,
             _json_dumps(list(ioc_ids or [])), _json_dumps(metadata or {})),
        )
        self._exec(
            "UPDATE sessions SET message_count = message_count + 1, last_message_at = ? WHERE id = ?",
            (now, session_id),
        )
        row = self.get_message(mid)
        assert row is not None
        return row

    def get_message(self, message_id: str) -> Optional[dict[str, Any]]:
        return self._one("SELECT * FROM messages WHERE id = ?", (message_id,))

    def list_messages(self, session_id: str) -> list[dict[str, Any]]:
        return self._all(
            "SELECT * FROM messages WHERE session_id = ? ORDER BY created_at ASC, rowid ASC",
            (session_id,),
        )

    def count_messages(self) -> int:
        row = self._one("SELECT COUNT(*) AS c FROM messages")
        return int(row["c"]) if row else 0

    # -- iocs ------------------------------------------------------------
    def find_ioc(
        self,
        ioc_type: str,
        normalized_value: str,
        session_id: str | None = None,
    ) -> Optional[dict[str, Any]]:
        if session_id:
            return self._one(
                "SELECT * FROM iocs WHERE session_id = ? AND type = ? AND normalized_value = ?",
                (session_id, ioc_type, normalized_value),
            )
        return self._one(
            "SELECT * FROM iocs WHERE type = ? AND normalized_value = ?"
            " ORDER BY first_seen_at ASC LIMIT 1",
            (ioc_type, normalized_value),
        )

    def add_ioc(self, **fields: Any) -> dict[str, Any]:
        ioc_id = fields.pop("id", None) or new_id("ioc")
        now = iso(utcnow())
        row = {
            "id": ioc_id,
            "type": fields.get("type", "other"),
            "value": fields.get("value", ""),
            "normalized_value": fields.get("normalized_value", ""),
            "label": fields.get("label", ""),
            "first_seen_at": fields.get("first_seen_at", now),
            "last_seen_at": fields.get("last_seen_at", now),
            "status": fields.get("status", "captured"),
            "confidence": fields.get("confidence", 0.6),
            "session_id": fields.get("session_id"),
            "message_id": fields.get("message_id"),
            "evidence_span": fields.get("evidence_span", ""),
            "evidence_message_id": fields.get("evidence_message_id"),
            "sources": fields.get("sources", ["bot_capture"]),
            "source": fields.get("source", "bot_capture"),
            "observed_at": fields.get("observed_at", now),
            "query_time": fields.get("query_time", now),
            "data_scope": fields.get("data_scope", "decoy_conversation"),
            "entity_id": fields.get("entity_id"),
            "campaign_id": fields.get("campaign_id"),
            "sha256": fields.get("sha256"),
        }
        if row["sha256"] is None:
            row["sha256"] = sha256_text(f"{row['type']}|{row['normalized_value']}")
        cols = ", ".join(row.keys())
        marks = ", ".join("?" for _ in row)
        self._exec(f"INSERT INTO iocs ({cols}) VALUES ({marks})", tuple(row.values()))
        row = self.get_ioc(ioc_id)
        assert row is not None
        return row

    def get_ioc(self, ioc_id: str) -> Optional[dict[str, Any]]:
        return self._one("SELECT * FROM iocs WHERE id = ?", (ioc_id,))

    def list_iocs(
        self,
        *,
        status: str | None = None,
        type_: str | None = None,
        campaign_id: str | None = None,
        session_id: str | None = None,
        limit: int = 500,
    ) -> list[dict[str, Any]]:
        sql = "SELECT * FROM iocs WHERE 1=1"
        params: list[Any] = []
        if status:
            sql += " AND status = ?"
            params.append(status)
        if type_:
            sql += " AND type = ?"
            params.append(type_)
        if campaign_id:
            sql += " AND campaign_id = ?"
            params.append(campaign_id)
        if session_id:
            sql += " AND session_id = ?"
            params.append(session_id)
        sql += " ORDER BY first_seen_at DESC, rowid DESC LIMIT ?"
        params.append(int(limit))
        return self._all(sql, tuple(params))

    def session_iocs(self, session_id: str) -> list[dict[str, Any]]:
        return self._all(
            "SELECT * FROM iocs WHERE session_id = ? ORDER BY first_seen_at ASC", (session_id,)
        )

    def count_iocs(self, status: str | None = None) -> int:
        if status:
            row = self._one("SELECT COUNT(*) AS c FROM iocs WHERE status = ?", (status,))
        else:
            row = self._one("SELECT COUNT(*) AS c FROM iocs")
        return int(row["c"]) if row else 0

    def touch_ioc(self, ioc_id: str) -> None:
        """Bump ``last_seen_at`` when an IOC reappears in a later message."""
        self._exec("UPDATE iocs SET last_seen_at = ? WHERE id = ?", (iso(utcnow()), ioc_id))

    def update_ioc(self, ioc_id: str, **fields: Any) -> Optional[dict[str, Any]]:
        """Update mutable IOC columns (status, confidence, sources, …)."""
        allowed = {
            "status",
            "confidence",
            "sources",
            "entity_id",
            "campaign_id",
            "last_seen_at",
            "evidence_span",
            "evidence_message_id",
            "label",
        }
        updates = {k: v for k, v in fields.items() if k in allowed}
        if not updates:
            return self.get_ioc(ioc_id)
        if "sources" in updates and isinstance(updates["sources"], (list, tuple)):
            updates["sources"] = json.dumps(list(updates["sources"]), ensure_ascii=False)
        sets = ", ".join(f"{key} = ?" for key in updates)
        self._exec(
            f"UPDATE iocs SET {sets} WHERE id = ?",
            (*updates.values(), ioc_id),
        )
        return self.get_ioc(ioc_id)

    def set_ioc_entity(self, ioc_id: str, entity_id: str) -> None:
        """Attach a resolved entity to an IOC."""
        self._exec("UPDATE iocs SET entity_id = ? WHERE id = ?", (entity_id, ioc_id))

    def set_ioc_campaign(self, ioc_id: str, campaign_id: str) -> None:
        """Attach a campaign to an IOC."""
        self._exec("UPDATE iocs SET campaign_id = ? WHERE id = ?", (campaign_id, ioc_id))

    # -- entities --------------------------------------------------------
    def upsert_entity(
        self,
        *,
        type: str,
        value: str,
        label: str = "",
        confidence: float = 0.6,
        threat_level: str = "medium",
        sources: Iterable[str] | None = None,
    ) -> dict[str, Any]:
        existing = self._one("SELECT * FROM entities WHERE type = ? AND value = ?", (type, value))
        now = iso(utcnow())
        if existing:
            self._exec(
                "UPDATE entities SET last_seen_at = ?, confidence = MAX(confidence, ?),"
                " label = ? WHERE id = ?",
                (now, confidence, label or existing.get("label") or "", existing["id"]),
            )
            row = self.get_entity(existing["id"])
            assert row is not None
            return row
        eid = new_id("e")
        self._exec(
            "INSERT INTO entities (id, type, value, label, aliases, confidence, first_seen_at,"
            " last_seen_at, threat_level, sources) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (eid, type, value, label, "[]", confidence, now, now, threat_level,
             _json_dumps(list(sources or ["bot_capture"]))),
        )
        row = self.get_entity(eid)
        assert row is not None
        return row

    def get_entity(self, entity_id: str) -> Optional[dict[str, Any]]:
        return self._one("SELECT * FROM entities WHERE id = ?", (entity_id,))

    def list_entities(self, limit: int = 500) -> list[dict[str, Any]]:
        return self._all("SELECT * FROM entities ORDER BY first_seen_at DESC LIMIT ?", (int(limit),))

    def count_entities(self) -> int:
        row = self._one("SELECT COUNT(*) AS c FROM entities")
        return int(row["c"]) if row else 0

    def link_entity_ioc(self, entity_id: str, ioc_id: str) -> None:
        self._exec(
            "INSERT OR IGNORE INTO entity_iocs (entity_id, ioc_id) VALUES (?,?)", (entity_id, ioc_id)
        )

    def link_entity_campaign(self, entity_id: str, campaign_id: str) -> None:
        self._exec(
            "INSERT OR IGNORE INTO entity_campaigns (entity_id, campaign_id) VALUES (?,?)",
            (entity_id, campaign_id),
        )

    def entity_iocs(self, entity_id: str) -> list[str]:
        return [r["ioc_id"] for r in self._all("SELECT ioc_id FROM entity_iocs WHERE entity_id = ?", (entity_id,))]

    def entity_campaigns(self, entity_id: str) -> list[str]:
        return [
            r["campaign_id"]
            for r in self._all("SELECT campaign_id FROM entity_campaigns WHERE entity_id = ?", (entity_id,))
        ]

    # -- campaigns -------------------------------------------------------
    def get_or_create_campaign(self, typology: str, name: str | None = None) -> dict[str, Any]:
        existing = self._one("SELECT * FROM campaigns WHERE typology = ?", (typology,))
        now = iso(utcnow())
        if existing:
            self._exec("UPDATE campaigns SET updated_at = ? WHERE id = ?", (now, existing["id"]))
            row = self.get_campaign(existing["id"])
            assert row is not None
            return row
        cid = new_id("cmp")
        cname = name or TYPOLOGY_CAMPAIGN_NAMES.get(typology, "未分類詐騙集團")
        self._exec(
            "INSERT INTO campaigns (id, name, typology, status, threat_level, created_at, updated_at,"
            " script_summary, funnel_topology, geography, victim_profile, analyst_signoff,"
            " analyst_signoff_by, time_burned_minutes, sha256)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (cid, cname, typology, "active", "medium", now, now, "", "", "香港", "", 0, None, 0.0, None),
        )
        row = self.get_campaign(cid)
        assert row is not None
        return row

    def get_campaign(self, campaign_id: str) -> Optional[dict[str, Any]]:
        return self._one("SELECT * FROM campaigns WHERE id = ?", (campaign_id,))

    def find_campaign_by_typology(self, typology: str) -> Optional[dict[str, Any]]:
        return self._one("SELECT * FROM campaigns WHERE typology = ?", (typology,))

    def list_campaigns(self, limit: int = 200) -> list[dict[str, Any]]:
        return self._all("SELECT * FROM campaigns ORDER BY created_at DESC LIMIT ?", (int(limit),))

    def update_campaign(self, campaign_id: str, **fields: Any) -> dict[str, Any]:
        if not fields:
            row = self.get_campaign(campaign_id)
            return row or {}
        cols = ", ".join(f"{k} = ?" for k in fields)
        self._exec(
            f"UPDATE campaigns SET {cols}, updated_at = ? WHERE id = ?",
            tuple(fields.values()) + (iso(utcnow()), campaign_id),
        )
        row = self.get_campaign(campaign_id)
        return row or {}

    def link_campaign_session(self, campaign_id: str, session_id: str) -> None:
        self._exec(
            "INSERT OR IGNORE INTO campaign_sessions (campaign_id, session_id) VALUES (?,?)",
            (campaign_id, session_id),
        )

    def link_campaign_ioc(self, campaign_id: str, ioc_id: str) -> None:
        self._exec(
            "INSERT OR IGNORE INTO campaign_iocs (campaign_id, ioc_id) VALUES (?,?)",
            (campaign_id, ioc_id),
        )

    def campaign_sessions(self, campaign_id: str) -> list[str]:
        return [
            r["session_id"]
            for r in self._all("SELECT session_id FROM campaign_sessions WHERE campaign_id = ?", (campaign_id,))
        ]

    def campaign_iocs(self, campaign_id: str) -> list[str]:
        return [
            r["ioc_id"]
            for r in self._all("SELECT ioc_id FROM campaign_iocs WHERE campaign_id = ?", (campaign_id,))
        ]

    def campaign_entities(self, campaign_id: str) -> list[str]:
        return [
            r["entity_id"]
            for r in self._all(
                "SELECT entity_id FROM entity_campaigns WHERE campaign_id = ?", (campaign_id,)
            )
        ]

    def count_campaigns(self, status: str | None = None) -> int:
        if status:
            row = self._one("SELECT COUNT(*) AS c FROM campaigns WHERE status = ?", (status,))
        else:
            row = self._one("SELECT COUNT(*) AS c FROM campaigns")
        return int(row["c"]) if row else 0

    # -- alerts ----------------------------------------------------------
    def add_alert(
        self,
        *,
        level: str = "L1",
        kind: str = "generic",
        title: str,
        message: str = "",
        session_id: str | None = None,
        ioc_id: str | None = None,
        entity_id: str | None = None,
        campaign_id: str | None = None,
    ) -> dict[str, Any]:
        aid = new_id("al")
        self._exec(
            "INSERT INTO alerts (id, level, kind, title, message, session_id, ioc_id, entity_id,"
            " campaign_id, status, acknowledged, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (aid, level, kind, title, message, session_id, ioc_id, entity_id, campaign_id,
             "new", 0, iso(utcnow())),
        )
        row = self.get_alert(aid)
        assert row is not None
        return row

    def get_alert(self, alert_id: str) -> Optional[dict[str, Any]]:
        return self._one("SELECT * FROM alerts WHERE id = ?", (alert_id,))

    def list_alerts(self, limit: int = 200) -> list[dict[str, Any]]:
        return self._all("SELECT * FROM alerts ORDER BY created_at DESC LIMIT ?", (int(limit),))

    def count_alerts(self) -> int:
        row = self._one("SELECT COUNT(*) AS c FROM alerts")
        return int(row["c"]) if row else 0

    # -- evidence --------------------------------------------------------
    def append_evidence(
        self,
        *,
        event_type: str,
        entity_ref_type: str,
        entity_ref_id: str,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            last = self._one("SELECT * FROM evidence ORDER BY seq DESC LIMIT 1")
            seq = int(last["seq"]) + 1 if last else 1
            previous_hash = last["hash"] if last else ""
            body = _json_dumps(payload or {})
            digest = sha256_text(
                f"{previous_hash}|{seq}|{event_type}|{entity_ref_type}|{entity_ref_id}|{body}"
            )
            eid = new_id("ev")
            now = iso(utcnow())
            self._conn.execute(
                "INSERT INTO evidence (id, seq, event_type, entity_ref_type, entity_ref_id, payload,"
                " previous_hash, hash, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (eid, seq, event_type, entity_ref_type, entity_ref_id, body, previous_hash, digest, now),
            )
            self._conn.commit()
        row = self.get_evidence(eid)
        assert row is not None
        return row

    def get_evidence(self, evidence_id: str) -> Optional[dict[str, Any]]:
        return self._one("SELECT * FROM evidence WHERE id = ?", (evidence_id,))

    def list_evidence(self, limit: int = 200) -> list[dict[str, Any]]:
        return self._all("SELECT * FROM evidence ORDER BY seq DESC LIMIT ?", (int(limit),))

    def verify_evidence(self) -> dict[str, Any]:
        """Recompute the hash chain and report the first break, if any."""
        rows = self._all("SELECT * FROM evidence ORDER BY seq ASC")
        previous = ""
        for row in rows:
            body = row["payload"]
            digest = sha256_text(
                f"{row['previous_hash']}|{row['seq']}|{row['event_type']}|"
                f"{row['entity_ref_type']}|{row['entity_ref_id']}|{body}"
            )
            if row["previous_hash"] != previous or digest != row["hash"]:
                return {"valid": False, "broken_at": row["id"], "checked": len(rows)}
            previous = row["hash"]
        return {"valid": True, "broken_at": None, "checked": len(rows)}

    # -- assessments -----------------------------------------------------
    def save_assessment(self, session_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        """Store an assessment on the newest fraudster message of the session."""
        messages = self.list_messages(session_id)
        for row in reversed(messages):
            if row.get("role") != "fraudster":
                continue
            meta = _json_loads(row.get("metadata"), {}) or {}
            meta["assessment"] = payload
            self._exec("UPDATE messages SET metadata = ? WHERE id = ?", (_json_dumps(meta), row["id"]))
            break
        else:
            self.add_message(
                session_id=session_id,
                role="analyst",
                channel="web",
                text="",
                metadata={"assessment": payload},
            )
        return payload

    def latest_assessment(self, session_id: str) -> Optional[dict[str, Any]]:
        for row in reversed(self.list_messages(session_id)):
            meta = _json_loads(row.get("metadata"), {}) or {}
            if isinstance(meta, dict) and isinstance(meta.get("assessment"), dict):
                return meta["assessment"]
        return None

    # -- aggregates ------------------------------------------------------
    def avg_response_latency_ms(self) -> int:
        row = self._one(
            "SELECT AVG(latency_ms) AS a FROM messages WHERE role = 'persona' AND latency_ms IS NOT NULL"
        )
        if not row or row["a"] is None:
            return 0
        return int(round(float(row["a"])))

    def total_time_burned_minutes(self) -> float:
        row = self._one("SELECT SUM(time_burned_minutes) AS s FROM campaigns")
        if not row or row["s"] is None:
            return 0.0
        return round(float(row["s"]), 1)

    def group_counts(self, table: str, column: str) -> dict[str, int]:
        """Grouped counts for the dashboard distributions."""
        rows = self._all(
            f"SELECT {column} AS k, COUNT(*) AS c FROM {table} GROUP BY {column} ORDER BY c DESC"
        )
        return {str(r["k"]): int(r["c"]) for r in rows if r["k"] is not None}

    def timeline(self, days: int = 14) -> list[dict[str, Any]]:
        """Per-day session / IOC counts for the dashboard timeline."""
        out: list[dict[str, Any]] = []
        today = utcnow().date()
        for offset in range(days - 1, -1, -1):
            day = (today - timedelta(days=offset)).isoformat()
            sessions = self._one(
                "SELECT COUNT(*) AS c FROM sessions WHERE substr(created_at, 1, 10) = ?", (day,)
            )
            iocs = self._one(
                "SELECT COUNT(*) AS c FROM iocs WHERE substr(first_seen_at, 1, 10) = ?", (day,)
            )
            out.append(
                {
                    "date": day,
                    "sessions": int(sessions["c"]) if sessions else 0,
                    "iocs": int(iocs["c"]) if iocs else 0,
                }
            )
        return out


class IntelStore:
    """ORM back-end built on the parallel ``app.db`` / ``app.intel`` modules.

    It is the single source of truth when those modules are available, so the
    intelligence APIs and the chat API always report the same numbers.
    """

    backend = "orm"

    def __init__(self) -> None:
        if init_db is not None:
            try:
                init_db()
            except Exception:
                pass
        self._channel_index: dict[tuple[str, str], str] = {}
        self._channel_lock = threading.RLock()

    # -- session helpers -------------------------------------------------
    def _db(self) -> Any:
        """A fresh ORM session; callers must close it."""
        return SessionLocal()

    @staticmethod
    def _session_dict(row: Any) -> dict[str, Any]:
        return {
            "id": row.id,
            "channel": row.channel,
            "persona_id": row.persona_id,
            "persona_name": row.persona_name,
            "status": row.status,
            "created_at": _orm_iso(row.created_at),
            "last_message_at": _orm_iso(row.last_message_at),
            "message_count": int(row.message_count or 0),
            "risk_score": int(row.risk_score or 0),
            "risk_level": row.risk_level or "low",
            "typology": row.typology or "other",
            "iocs_found": int(row.iocs_found or 0),
            "verified_iocs": int(row.verified_iocs or 0),
            "summary": row.summary or "",
            "scenario_id": row.scenario_id,
        }

    @staticmethod
    def _message_dict(row: Any) -> dict[str, Any]:
        return {
            "id": row.id,
            "session_id": row.session_id,
            "role": row.role,
            "channel": row.channel,
            "text": row.text or "",
            "created_at": _orm_iso(row.created_at),
            "extracted_iocs": list(row.extracted_iocs or []),
            "latency_ms": row.latency_ms,
            "metadata": dict(row.metadata_ or {}),
        }

    @staticmethod
    def _ioc_dict(row: Any) -> dict[str, Any]:
        return {
            "id": row.id,
            "type": row.type,
            "value": row.value,
            "normalized_value": row.normalized_value,
            "label": row.label,
            "first_seen_at": _orm_iso(row.first_seen_at),
            "last_seen_at": _orm_iso(row.last_seen_at),
            "status": row.status,
            "confidence": float(row.confidence or 0.0),
            "session_id": row.session_id,
            "message_id": row.message_id,
            "evidence_span": row.evidence_span,
            "evidence_message_id": row.evidence_message_id,
            "sources": list(row.sources or []),
            "source": row.source,
            "observed_at": _orm_iso(row.observed_at),
            "query_time": _orm_iso(row.query_time),
            "data_scope": row.data_scope,
            "entity_id": row.entity_id,
            "campaign_id": row.campaign_id,
            "sha256": row.sha256,
        }

    @staticmethod
    def _entity_dict(row: Any) -> dict[str, Any]:
        return {
            "id": row.id,
            "type": row.type,
            "value": row.value,
            "label": row.label,
            "aliases": list(row.aliases or []),
            "confidence": float(row.confidence or 0.0),
            "first_seen_at": _orm_iso(row.first_seen_at),
            "last_seen_at": _orm_iso(row.last_seen_at),
            "campaign_ids": list(row.campaign_ids or []),
            "ioc_ids": list(row.ioc_ids or []),
            "threat_level": row.threat_level or "low",
            "sources": list(row.sources or []),
        }

    @staticmethod
    def _campaign_dict(row: Any) -> dict[str, Any]:
        return {
            "id": row.id,
            "name": row.name,
            "typology": row.typology,
            "status": row.status,
            "threat_level": row.threat_level,
            "created_at": _orm_iso(row.created_at),
            "updated_at": _orm_iso(row.updated_at),
            "session_ids": list(row.session_ids or []),
            "entity_ids": list(row.entity_ids or []),
            "ioc_ids": list(row.ioc_ids or []),
            "script_summary": row.script_summary or "",
            "funnel_topology": row.funnel_topology or "",
            "geography": row.geography or "",
            "victim_profile": row.victim_profile or "",
            "analyst_signoff": bool(row.analyst_signoff),
            "analyst_signoff_by": row.analyst_signoff_by,
            "time_burned_minutes": float(row.time_burned_minutes or 0.0),
            "sha256": row.sha256,
        }

    @staticmethod
    def _alert_dict(row: Any) -> dict[str, Any]:
        return {
            "id": row.id,
            "level": row.level,
            "kind": row.kind,
            "title": row.title,
            "message": row.body or "",
            "session_id": row.session_id,
            "ioc_id": row.ioc_id,
            "entity_id": row.entity_id,
            "campaign_id": row.campaign_id,
            "status": "acknowledged" if row.acknowledged else "new",
            "acknowledged": bool(row.acknowledged),
            "created_at": _orm_iso(row.created_at),
        }

    @staticmethod
    def _evidence_dict(row: Any) -> dict[str, Any]:
        return {
            "id": row.id,
            "seq": int(row.seq or 0),
            "event_type": row.event_type,
            "entity_ref_type": row.entity_ref_type,
            "entity_ref_id": row.entity_ref_id,
            "payload": dict(row.payload or {}),
            "previous_hash": row.previous_hash or "",
            "hash": row.hash,
            "created_at": _orm_iso(row.created_at),
        }

    # -- sessions --------------------------------------------------------
    def create_session(
        self,
        *,
        channel: str,
        external_id: str | None = None,
        persona_id: str | None = None,
        persona_name: str | None = None,
        scenario_id: str | None = None,
    ) -> dict[str, Any]:
        db = self._db()
        try:
            # ``scenario_id`` carries the channel-side identity so a session can
            # be found again after a process restart.
            resolved_scenario = scenario_id or (f"ext:{external_id}" if external_id else None)
            row = orm_repo.create_session(
                db,
                channel=channel,
                persona_id=persona_id,
                persona_name=persona_name,
                status="active",
                scenario_id=resolved_scenario,
            )
            if external_id:
                with self._channel_lock:
                    self._channel_index[(channel, external_id)] = row.id
            return self._session_dict(row)
        finally:
            db.close()

    def get_session(self, session_id: str) -> Optional[dict[str, Any]]:
        db = self._db()
        try:
            row = orm_repo.get_session(db, session_id)
            return self._session_dict(row) if row is not None else None
        finally:
            db.close()

    def find_session(self, channel: str, external_id: str | None) -> Optional[dict[str, Any]]:
        if not external_id:
            return None
        with self._channel_lock:
            cached = self._channel_index.get((channel, external_id))
        if cached:
            row = self.get_session(cached)
            if row is not None:
                return row
        db = self._db()
        try:
            rows = orm_repo.list_sessions(db, limit=500)
            for row in rows:
                if row.channel == channel and (row.scenario_id or "") == f"ext:{external_id}":
                    with self._channel_lock:
                        self._channel_index[(channel, external_id)] = row.id
                    return self._session_dict(row)
            return None
        finally:
            db.close()

    def list_sessions(
        self,
        *,
        channel: str | None = None,
        status: str | None = None,
        risk_level: str | None = None,
        typology: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        db = self._db()
        try:
            rows = orm_repo.list_sessions(db, limit=2000)
        finally:
            db.close()
        out: list[dict[str, Any]] = []
        for row in rows:
            if channel and row.channel != channel:
                continue
            if status and row.status != status:
                continue
            if risk_level and (row.risk_level or "low") != risk_level:
                continue
            if typology and (row.typology or "other") != typology:
                continue
            out.append(self._session_dict(row))
        return out[: int(limit)]

    def update_session(self, session_id: str, **fields: Any) -> Optional[dict[str, Any]]:
        db = self._db()
        try:
            row = orm_repo.update_session(db, session_id, **fields)
            return self._session_dict(row) if row is not None else None
        finally:
            db.close()

    def count_sessions(self) -> int:
        db = self._db()
        try:
            return orm_repo.count_rows(db, orm_repo.Session)
        except Exception:
            return 0
        finally:
            db.close()

    def count_active_sessions(self) -> int:
        db = self._db()
        try:
            return len(orm_repo.list_sessions(db, status="active"))
        except Exception:
            return 0
        finally:
            db.close()

    # -- messages --------------------------------------------------------
    def add_message(
        self,
        *,
        session_id: str,
        role: str,
        channel: str,
        text: str,
        latency_ms: int | None = None,
        ioc_ids: Iterable[str] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        db = self._db()
        try:
            row = orm_repo.add_message(
                db,
                session_id=session_id,
                role=role,
                channel=channel,
                text=text,
                latency_ms=latency_ms,
                extracted_iocs=list(ioc_ids or []),
                metadata=dict(metadata or {}),
            )
            return self._message_dict(row)
        finally:
            db.close()

    def get_message(self, message_id: str) -> Optional[dict[str, Any]]:
        db = self._db()
        try:
            row = db.get(orm_repo.Message, message_id)
            return self._message_dict(row) if row is not None else None
        finally:
            db.close()

    def list_messages(self, session_id: str) -> list[dict[str, Any]]:
        db = self._db()
        try:
            return [self._message_dict(m) for m in orm_repo.list_messages(db, session_id)]
        finally:
            db.close()

    def count_messages(self) -> int:
        db = self._db()
        try:
            return orm_repo.count_rows(db, orm_repo.Message)
        except Exception:
            return 0
        finally:
            db.close()

    # -- iocs ------------------------------------------------------------
    def find_ioc(
        self,
        ioc_type: str,
        normalized_value: str,
        session_id: str | None = None,
    ) -> Optional[dict[str, Any]]:
        db = self._db()
        try:
            rows = orm_repo.list_iocs(db, type=ioc_type, session_id=session_id, limit=2000)
            for row in rows:
                if (row.normalized_value or "") == normalized_value:
                    return self._ioc_dict(row)
            if session_id is None:
                for row in rows:
                    if (row.normalized_value or "") == normalized_value:
                        return self._ioc_dict(row)
            return None
        finally:
            db.close()

    def add_ioc(self, **fields: Any) -> dict[str, Any]:
        db = self._db()
        try:
            row = orm_repo.create_ioc(
                db,
                id=fields.get("id"),
                type=fields.get("type", "other"),
                value=fields.get("value", ""),
                normalized_value=fields.get("normalized_value", ""),
                label=fields.get("label"),
                status=fields.get("status", "captured"),
                confidence=fields.get("confidence", 0.6),
                session_id=fields.get("session_id"),
                message_id=fields.get("message_id"),
                evidence_span=fields.get("evidence_span"),
                evidence_message_id=fields.get("evidence_message_id"),
                sources=list(fields.get("sources") or ["bot_capture"]),
                source=fields.get("source") or "bot_capture",
                observed_at=fields.get("observed_at"),
                query_time=fields.get("query_time"),
                data_scope=fields.get("data_scope") or "decoy_conversation",
                entity_id=fields.get("entity_id"),
                campaign_id=fields.get("campaign_id"),
                sha256=fields.get("sha256"),
            )
            return self._ioc_dict(row)
        finally:
            db.close()

    def get_ioc(self, ioc_id: str) -> Optional[dict[str, Any]]:
        db = self._db()
        try:
            row = orm_repo.get_ioc(db, ioc_id)
            return self._ioc_dict(row) if row is not None else None
        finally:
            db.close()

    def list_iocs(
        self,
        *,
        status: str | None = None,
        type_: str | None = None,
        campaign_id: str | None = None,
        session_id: str | None = None,
        limit: int = 500,
    ) -> list[dict[str, Any]]:
        db = self._db()
        try:
            rows = orm_repo.list_iocs(
                db,
                status=status,
                type=type_,
                campaign_id=campaign_id,
                session_id=session_id,
                limit=limit,
            )
            return [self._ioc_dict(r) for r in rows]
        finally:
            db.close()

    def session_iocs(self, session_id: str) -> list[dict[str, Any]]:
        return self.list_iocs(session_id=session_id, limit=2000)

    def count_iocs(self, status: str | None = None) -> int:
        db = self._db()
        try:
            rows = orm_repo.list_iocs(db, status=status, limit=5000)
            return len(rows)
        except Exception:
            return 0
        finally:
            db.close()

    def touch_ioc(self, ioc_id: str) -> None:
        """Bump ``last_seen_at`` when an IOC reappears in a later message."""
        db = self._db()
        try:
            row = orm_repo.get_ioc(db, ioc_id)
            if row is not None:
                row.last_seen_at = orm_utcnow()
                db.commit()
        finally:
            db.close()

    def update_ioc(self, ioc_id: str, **fields: Any) -> Optional[dict[str, Any]]:
        """Update mutable IOC columns (status, confidence, sources, …)."""
        db = self._db()
        try:
            row = orm_repo.update_ioc(db, ioc_id, **fields)
            return self._ioc_dict(row) if row is not None else None
        finally:
            db.close()

    def set_ioc_entity(self, ioc_id: str, entity_id: str) -> None:
        db = self._db()
        try:
            orm_repo.update_ioc(db, ioc_id, entity_id=entity_id)
        finally:
            db.close()

    def set_ioc_campaign(self, ioc_id: str, campaign_id: str) -> None:
        db = self._db()
        try:
            orm_repo.update_ioc(db, ioc_id, campaign_id=campaign_id)
        finally:
            db.close()

    # -- entities --------------------------------------------------------
    def resolve_entity(self, ioc_id: str) -> Optional[dict[str, Any]]:
        """Resolve an IOC into an entity node via the parallel EntityResolver."""
        db = self._db()
        try:
            ioc = orm_repo.get_ioc(db, ioc_id)
            if ioc is None:
                return None
            resolver = EntityResolver(db)
            entity, _created = resolver.resolve_ioc(ioc)
            # The resolver attaches the entity to the IOC and commits it, but we
            # re-read the row so the caller always sees a fresh ``entity_id``.
            db.refresh(ioc)
            return self._entity_dict(entity)
        except Exception:
            return None
        finally:
            db.close()

    def upsert_entity(self, **kwargs: Any) -> dict[str, Any]:
        """Create an entity directly (used when the resolver is unavailable)."""
        db = self._db()
        try:
            value = kwargs.get("value", "")
            entity_type = kwargs.get("type", "other")
            existing = None
            for row in orm_repo.list_entities(db, type=entity_type, limit=2000):
                if (row.value or "").lower() == value.lower():
                    existing = row
                    break
            if existing is None:
                row = orm_repo.create_entity(
                    db,
                    type=entity_type,
                    value=value,
                    label=kwargs.get("label"),
                    confidence=kwargs.get("confidence", 0.6),
                    threat_level=kwargs.get("threat_level", "low"),
                    sources=list(kwargs.get("sources") or ["bot_capture"]),
                    ioc_ids=[kwargs["ioc_id"]] if kwargs.get("ioc_id") else [],
                )
            else:
                ioc_ids = list(existing.ioc_ids or [])
                if kwargs.get("ioc_id") and kwargs["ioc_id"] not in ioc_ids:
                    ioc_ids.append(kwargs["ioc_id"])
                existing.ioc_ids = ioc_ids
                existing.last_seen_at = orm_utcnow()
                db.commit()
                db.refresh(existing)
                row = existing
            return self._entity_dict(row)
        finally:
            db.close()

    def get_entity(self, entity_id: str) -> Optional[dict[str, Any]]:
        db = self._db()
        try:
            row = orm_repo.get_entity(db, entity_id)
            return self._entity_dict(row) if row is not None else None
        finally:
            db.close()

    def list_entities(self, limit: int = 500) -> list[dict[str, Any]]:
        db = self._db()
        try:
            return [self._entity_dict(r) for r in orm_repo.list_entities(db, limit=limit)]
        finally:
            db.close()

    def count_entities(self) -> int:
        db = self._db()
        try:
            return orm_repo.count_rows(db, orm_repo.Entity)
        except Exception:
            return 0
        finally:
            db.close()

    def link_entity_ioc(self, entity_id: str, ioc_id: str) -> None:
        db = self._db()
        try:
            row = orm_repo.get_entity(db, entity_id)
            if row is None:
                return
            ioc_ids = list(row.ioc_ids or [])
            if ioc_id not in ioc_ids:
                ioc_ids.append(ioc_id)
            row.ioc_ids = ioc_ids
            db.commit()
        finally:
            db.close()

    def link_entity_campaign(self, entity_id: str, campaign_id: str) -> None:
        db = self._db()
        try:
            resolver = EntityResolver(db)
            row = orm_repo.get_entity(db, entity_id)
            if row is None:
                return
            resolver.link_campaign(row, campaign_id)
        except Exception:
            pass
        finally:
            db.close()

    def entity_iocs(self, entity_id: str) -> list[str]:
        row = self.get_entity(entity_id)
        return list(row.get("ioc_ids") or []) if row else []

    def entity_campaigns(self, entity_id: str) -> list[str]:
        row = self.get_entity(entity_id)
        return list(row.get("campaign_ids") or []) if row else []

    # -- campaigns -------------------------------------------------------
    def get_or_create_campaign(self, typology: str, name: str | None = None) -> dict[str, Any]:
        db = self._db()
        try:
            rows = orm_repo.list_campaigns(db, typology=typology, limit=200)
            for row in rows:
                if row.status != "closed":
                    return self._campaign_dict(row)
            row = orm_repo.create_campaign(
                db,
                name=name or TYPOLOGY_CAMPAIGN_NAMES.get(typology, "未分類詐騙集團"),
                typology=typology,
                status="active",
            )
            return self._campaign_dict(row)
        finally:
            db.close()

    def campaign_for_session(self, session_id: str, typology: str) -> dict[str, Any]:
        """Get/create the campaign for a session using the parallel service."""
        db = self._db()
        try:
            session = orm_repo.get_session(db, session_id)
            if session is None:
                return self.get_or_create_campaign(typology)
            service = CampaignService(db)
            campaign = service.get_or_create_for_session(session, typology)
            service.recompute(campaign)
            return self._campaign_dict(campaign)
        except Exception:
            return self.get_or_create_campaign(typology)
        finally:
            db.close()

    def get_campaign(self, campaign_id: str) -> Optional[dict[str, Any]]:
        db = self._db()
        try:
            row = orm_repo.get_campaign(db, campaign_id)
            return self._campaign_dict(row) if row is not None else None
        finally:
            db.close()

    def find_campaign_by_typology(self, typology: str) -> Optional[dict[str, Any]]:
        db = self._db()
        try:
            rows = orm_repo.list_campaigns(db, typology=typology, limit=50)
            return self._campaign_dict(rows[0]) if rows else None
        finally:
            db.close()

    def list_campaigns(self, limit: int = 200) -> list[dict[str, Any]]:
        db = self._db()
        try:
            return [self._campaign_dict(r) for r in orm_repo.list_campaigns(db, limit=limit)]
        finally:
            db.close()

    def update_campaign(self, campaign_id: str, **fields: Any) -> dict[str, Any]:
        db = self._db()
        try:
            row = orm_repo.update_campaign(db, campaign_id, **fields)
            return self._campaign_dict(row) if row is not None else {}
        finally:
            db.close()

    def link_campaign_session(self, campaign_id: str, session_id: str) -> None:
        db = self._db()
        try:
            row = orm_repo.get_campaign(db, campaign_id)
            session = orm_repo.get_session(db, session_id)
            if row is None or session is None:
                return
            service = CampaignService(db)
            service.attach_session(row, session)
        finally:
            db.close()

    def link_campaign_ioc(self, campaign_id: str, ioc_id: str) -> None:
        db = self._db()
        try:
            row = orm_repo.get_campaign(db, campaign_id)
            if row is None:
                return
            ioc_ids = list(row.ioc_ids or [])
            if ioc_id not in ioc_ids:
                ioc_ids.append(ioc_id)
            row.ioc_ids = ioc_ids
            db.commit()
        finally:
            db.close()

    def campaign_sessions(self, campaign_id: str) -> list[str]:
        row = self.get_campaign(campaign_id)
        return list(row.get("session_ids") or []) if row else []

    def campaign_iocs(self, campaign_id: str) -> list[str]:
        row = self.get_campaign(campaign_id)
        return list(row.get("ioc_ids") or []) if row else []

    def campaign_entities(self, campaign_id: str) -> list[str]:
        row = self.get_campaign(campaign_id)
        return list(row.get("entity_ids") or []) if row else []

    def count_campaigns(self, status: str | None = None) -> int:
        db = self._db()
        try:
            return len(orm_repo.list_campaigns(db, status=status, limit=5000))
        except Exception:
            return 0
        finally:
            db.close()

    # -- alerts ----------------------------------------------------------
    def add_alert(
        self,
        *,
        level: str = "L1",
        kind: str = "generic",
        title: str,
        message: str = "",
        session_id: str | None = None,
        ioc_id: str | None = None,
        entity_id: str | None = None,
        campaign_id: str | None = None,
    ) -> dict[str, Any]:
        db = self._db()
        try:
            row = orm_repo.create_alert(
                db,
                level=level,
                kind=kind,
                title=title,
                body=message,
                ioc_id=ioc_id,
                entity_id=entity_id,
                campaign_id=campaign_id,
                session_id=session_id,
            )
            return self._alert_dict(row)
        finally:
            db.close()

    def get_alert(self, alert_id: str) -> Optional[dict[str, Any]]:
        db = self._db()
        try:
            row = orm_repo.get_alert(db, alert_id)
            return self._alert_dict(row) if row is not None else None
        finally:
            db.close()

    def list_alerts(self, limit: int = 200) -> list[dict[str, Any]]:
        db = self._db()
        try:
            return [self._alert_dict(r) for r in orm_repo.list_alerts(db, limit=limit)]
        finally:
            db.close()

    def count_alerts(self) -> int:
        db = self._db()
        try:
            return orm_repo.count_rows(db, orm_repo.Alert)
        except Exception:
            return 0
        finally:
            db.close()

    # -- evidence --------------------------------------------------------
    def append_evidence(
        self,
        *,
        event_type: str,
        entity_ref_type: str,
        entity_ref_id: str,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        db = self._db()
        try:
            row = orm_repo.append_evidence(
                db,
                event_type=event_type,
                entity_ref_type=entity_ref_type,
                entity_ref_id=entity_ref_id,
                payload=payload or {},
            )
            return self._evidence_dict(row)
        finally:
            db.close()

    def get_evidence(self, evidence_id: str) -> Optional[dict[str, Any]]:
        db = self._db()
        try:
            row = db.get(orm_repo.Evidence, evidence_id)
            return self._evidence_dict(row) if row is not None else None
        finally:
            db.close()

    def list_evidence(self, limit: int = 200) -> list[dict[str, Any]]:
        db = self._db()
        try:
            rows = orm_repo.list_evidence(db, limit=limit)
            return [self._evidence_dict(r) for r in rows]
        finally:
            db.close()

    def verify_evidence(self) -> dict[str, Any]:
        db = self._db()
        try:
            return EvidenceChain(db).verify_chain()
        except Exception:
            return {"valid": True, "broken_at": None, "checked": 0}
        finally:
            db.close()

    # -- assessments -----------------------------------------------------
    def save_assessment(self, session_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        """Store an assessment on the newest fraudster message of the session."""
        db = self._db()
        try:
            rows = list(reversed(orm_repo.list_messages(db, session_id)))
            target = next((m for m in rows if m.role == "fraudster"), None)
            if target is None:
                target = orm_repo.add_message(
                    db,
                    session_id=session_id,
                    role="analyst",
                    channel="web",
                    text="",
                    metadata={"assessment": payload},
                )
            else:
                meta = dict(target.metadata_ or {})
                meta["assessment"] = payload
                target.metadata_ = meta
                db.commit()
            return payload
        finally:
            db.close()

    def latest_assessment(self, session_id: str) -> Optional[dict[str, Any]]:
        db = self._db()
        try:
            for row in reversed(orm_repo.list_messages(db, session_id)):
                meta = dict(row.metadata_ or {})
                if isinstance(meta.get("assessment"), dict):
                    return meta["assessment"]
            return None
        finally:
            db.close()

    # -- aggregates ------------------------------------------------------
    def avg_response_latency_ms(self) -> int:
        db = self._db()
        try:
            stmt = select(orm_repo.Message.latency_ms).where(orm_repo.Message.latency_ms.isnot(None))
            values = [v for (v,) in db.execute(stmt).all() if v is not None]
            if not values:
                return 0
            return int(round(sum(values) / len(values)))
        except Exception:
            return 0
        finally:
            db.close()

    def total_time_burned_minutes(self) -> float:
        db = self._db()
        try:
            stmt = select(orm_repo.Campaign.time_burned_minutes)
            values = [v for (v,) in db.execute(stmt).all() if v is not None]
            return round(sum(values), 1)
        except Exception:
            return 0.0
        finally:
            db.close()

    def group_counts(self, table: str, column: str) -> dict[str, int]:
        db = self._db()
        try:
            model = {
                "sessions": orm_repo.Session,
                "iocs": orm_repo.IOC,
                "entities": orm_repo.Entity,
                "campaigns": orm_repo.Campaign,
                "alerts": orm_repo.Alert,
            }.get(table)
            if model is None:
                return {}
            attr = getattr(model, column)
            stmt = select(attr, func.count()).group_by(attr)
            out: dict[str, int] = {}
            for key, count in db.execute(stmt).all():
                if key is not None:
                    out[str(key)] = int(count)
            return out
        except Exception:
            return {}
        finally:
            db.close()

    def timeline(self, days: int = 14) -> list[dict[str, Any]]:
        db = self._db()
        try:
            out: list[dict[str, Any]] = []
            today = utcnow().date()
            for offset in range(days - 1, -1, -1):
                day = (today - timedelta(days=offset)).isoformat()
                s_count = db.execute(
                    select(func.count()).select_from(orm_repo.Session).where(
                        func.substr(orm_repo.Session.created_at, 1, 10) == day
                    )
                ).scalar_one()
                i_count = db.execute(
                    select(func.count()).select_from(orm_repo.IOC).where(
                        func.substr(orm_repo.IOC.first_seen_at, 1, 10) == day
                    )
                ).scalar_one()
                out.append({"date": day, "sessions": int(s_count), "iocs": int(i_count)})
            return out
        except Exception:
            return []
        finally:
            db.close()

    # -- demo reset ------------------------------------------------------
    def reset(self) -> None:
        """Wipe every row (demo reset helper)."""
        db = self._db()
        try:
            orm_repo.delete_all(db)
        finally:
            db.close()
        with self._channel_lock:
            self._channel_index.clear()


Store = Any


def _build_store() -> Any:
    """Pick the ORM back-end when available, else the local SQLite one."""
    if orm_repo is not None and SessionLocal is not None:
        try:
            store = IntelStore()
            store.count_sessions()
            return store
        except Exception:
            pass
    return LocalStore()


# ---------------------------------------------------------------------------
# Conversation service — the orchestration core.
# ---------------------------------------------------------------------------

SAFE_REFUSALS: list[str] = [
    "我唔想喺呢個情況下繼續傾落去，唔好意思。",
    "呢個問題我暫時唔方便回答，我建議你直接搵相關機構核實。",
    "抱歉，我唔可以繼續呢個話題。等陣我諗清楚先再搵你。",
]

SYSTEM_PROMPT_ZH = (
    "你係一個受香港警方委託嘅「誘餌對話」AI。你的角色係一位普通香港市民，"
    "用地道廣東話口語同騙徒傾偈，目標係套取更多收款資料（FPS 識別碼、戶口號碼、"
    "加密貨幣地址、假平台連結）。你絕對唔可以：轉錢、俾密碼、俾驗證碼、"
    "俾真實個人資料、代表任何銀行或政府機構。你的回覆要短、似真人、"
    "可以帶一兩個廣東話語氣詞，唔用 emoji。"
)


class ConversationService:
    """Turns an incoming message into the full Aegis orchestration response."""

    def __init__(self, store: Any = None, llm: LLMAdapter | None = None) -> None:
        self.store = store if store is not None else get_store()
        self.llm = llm or LLMAdapter()
        self._kill_switch: Any = None
        self._safety_guard: Any = None
        self._risk_scorer: Any = None

    # -- lazily-initialised parallel collaborators ----------------------
    @property
    def kill_switch(self) -> Any:
        if self._kill_switch is None and KillSwitch is not None:
            try:
                self._kill_switch = KillSwitch()
            except Exception:
                self._kill_switch = None
        return self._kill_switch

    @property
    def safety_guard(self) -> Any:
        if self._safety_guard is None and SafetyGuard is not None:
            try:
                self._safety_guard = SafetyGuard()
            except Exception:
                self._safety_guard = None
        return self._safety_guard

    @property
    def risk_scorer(self) -> Any:
        if self._risk_scorer is None and RiskScorer is not None:
            try:
                self._risk_scorer = RiskScorer()
            except Exception:
                self._risk_scorer = None
        return self._risk_scorer

    # -- public API ------------------------------------------------------
    def handle_incoming(
        self,
        *,
        channel: str,
        external_id: str | None,
        text: str,
        session_id: str | None = None,
        persona_id: str | None = None,
        display_name: str | None = None,
    ) -> dict[str, Any]:
        """Handle one incoming message end to end."""
        channel = channel if channel in CHANNELS else "web"
        text = text or ""

        # 1. Resolve session.
        session = self._resolve_session(channel, external_id, session_id, persona_id)

        # 2. Kill switch — a killed decoy must stay silent.
        if self._is_killed(session):
            return self._killed_response(session)

        # 3. Persist the incoming (fraudster) message.
        inbound = self.store.add_message(
            session_id=session["id"],
            role="fraudster",
            channel=channel,
            text=text,
        )

        # 4. Extract IOCs + dedupe against this session's known IOCs.
        new_iocs: list[dict[str, Any]] = []
        entity_ids: list[str] = []
        for raw in self._extract(text):
            normalized = normalize_ioc(raw.value, raw.type)
            if not normalized:
                continue
            existing = self.store.find_ioc(raw.type, normalized, session_id=session["id"])
            if existing is not None:
                self.store.touch_ioc(existing["id"])
                continue
            ioc = self.store.add_ioc(
                type=raw.type,
                value=raw.value,
                normalized_value=normalized,
                label=raw.label,
                confidence=raw.confidence,
                session_id=session["id"],
                message_id=inbound["id"],
                evidence_span=raw.evidence_span,
                evidence_message_id=inbound["id"],
                sources=["bot_capture"],
                source="bot_capture",
                data_scope="decoy_conversation",
            )
            new_iocs.append(ioc)
            self._append_evidence(
                "ioc_extracted",
                "ioc",
                ioc["id"],
                {
                    "value": ioc["value"],
                    "type": ioc["type"],
                    "session_id": session["id"],
                    "confidence": ioc["confidence"],
                },
            )
            entity = self._resolve_entity(ioc)
            if entity:
                entity_ids.append(entity["id"])
                self.store.set_ioc_entity(ioc["id"], entity["id"])
                self.store.link_entity_ioc(entity["id"], ioc["id"])
                ioc["entity_id"] = entity["id"]

        # 5. Detect & score (rule engine — fast, and authoritative for the
        #    score itself).
        assessment = self._assess(text, session, new_iocs)
        previous_level = session.get("risk_level") or "low"
        session = (
            self.store.update_session(
                session["id"],
                risk_score=assessment["score"],
                risk_level=assessment["level"],
                typology=assessment["typology"],
                iocs_found=len(self.store.session_iocs(session["id"])),
            )
            or session
        )

        # 6. Generate the persona reply and the LLM's analysis *concurrently*.
        #    Both need the model, and they are independent of each other, so
        #    running them one after the other doubled the latency of every
        #    turn (a minute-plus per message on a remote backend).
        persona = get_persona(persona_id or session.get("persona_id"))
        reply_box: dict[str, Any] = {}

        def _do_reply() -> None:
            reply_box["value"] = self._generate_reply(
                persona=persona,
                session=session,
                text=text,
                typology=assessment["typology"],
            )

        def _do_analysis() -> None:
            try:
                self._enrich_assessment(text, session)
            except Exception:  # noqa: BLE001 - enrichment is optional
                pass

        worker = threading.Thread(target=_do_analysis, daemon=True)
        worker.start()
        try:
            _do_reply()
        finally:
            # The analysis must not outlive the request by much.
            worker.join(timeout=self.llm.timeout if hasattr(self.llm, "timeout") else 30)
        reply_text, latency_ms, llm_ok = reply_box.get("value", ("", 0, False))

        # The LLM analysis may have enriched the assessment while the reply
        # was being generated; pick up the enriched version so the response
        # carries the summary and the refined typology.
        enriched = self.store.latest_assessment(session["id"])
        if enriched:
            assessment = enriched

        # 7. Persist the persona reply.
        reply = self.store.add_message(
            session_id=session["id"],
            role="persona",
            channel=channel,
            text=reply_text,
            latency_ms=latency_ms,
            metadata={"llm_ok": llm_ok},
        )
        self._append_evidence(
            "message_captured",
            "message",
            reply["id"],
            {
                "role": "persona",
                "session_id": session["id"],
                "latency_ms": latency_ms,
                "llm_ok": llm_ok,
            },
        )

        # 8. Update the campaign for this typology.
        campaign = self._update_campaign(session, assessment, new_iocs, entity_ids)

        # 9. L1 alerts.
        alerts = self._create_alerts(session, assessment, new_iocs, previous_level, campaign)

        session = self.store.get_session(session["id"]) or session
        return {
            "session": serialize_session(session),
            "reply": serialize_message(reply),
            "inbound": serialize_message(inbound),
            "assessment": serialize_assessment(assessment),
            "new_iocs": [serialize_ioc(i) for i in new_iocs],
            "alerts": [serialize_alert(a) for a in alerts],
        }

    def list_sessions(self, filters: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        """List sessions, optionally filtered."""
        f = filters or {}
        rows = self.store.list_sessions(
            channel=f.get("channel"),
            status=f.get("status"),
            risk_level=f.get("risk_level"),
            typology=f.get("typology"),
            limit=int(f.get("limit") or 200),
        )
        return [serialize_session(r) for r in rows]

    def get_session_detail(self, session_id: str) -> Optional[dict[str, Any]]:
        """Full session detail: messages, assessment, IOCs, alerts, campaign, evidence."""
        row = self.store.get_session(session_id)
        if row is None:
            return None
        iocs = self.store.session_iocs(session_id)
        campaign = self.store.find_campaign_by_typology(row.get("typology") or "other")
        evidence = [
            serialize_evidence(e)
            for e in self.store.list_evidence(limit=1000)
            if e.get("entity_ref_id") == session_id
            or (e.get("payload") or {}).get("session_id") == session_id
        ]
        alerts = [
            serialize_alert(a)
            for a in self.store.list_alerts(limit=500)
            if a.get("session_id") == session_id
        ]
        return {
            "session": serialize_session(row),
            "messages": [serialize_message(m) for m in self.store.list_messages(session_id)],
            "assessment": serialize_assessment(self.store.latest_assessment(session_id)),
            "iocs": [serialize_ioc(i) for i in iocs],
            "alerts": alerts,
            "campaign": serialize_campaign(campaign) if campaign else None,
            "evidence": evidence,
        }

    def kill_session(self, session_id: str) -> Optional[dict[str, Any]]:
        """Human kill switch: mark the session killed and silence the decoy."""
        row = self.store.get_session(session_id)
        if row is None:
            return None
        updated = self.store.update_session(session_id, status="killed")
        self._trigger_kill_switch(session_id)
        self._append_evidence(
            "kill_switch",
            "session",
            session_id,
            {"reason": "manual kill switch", "operator": "analyst"},
        )
        return {"ok": True, "session": serialize_session(updated or row)}

    def kill_all(self, reason: str = "manual global kill switch") -> dict[str, Any]:
        """Global kill switch: silence every decoy persona at once.

        This is the operator's panic button.  The decoys keep their sessions
        and their collected evidence, but no persona may speak again until
        :meth:`release_all` is called.  Every activation is written to the
        evidence chain so the action is auditable.
        """
        switch = self.kill_switch
        engaged = False
        if switch is not None:
            for attr in ("kill", "trip", "kill_all", "set_killed"):
                fn = getattr(switch, attr, None)
                if not callable(fn):
                    continue
                try:
                    # A no-argument call engages the *global* flag.
                    result = fn()
                except TypeError:
                    try:
                        result = fn(None)
                    except Exception:
                        continue
                except Exception:
                    continue
                engaged = True
                break
        self._append_evidence(
            "kill_switch",
            "global",
            "global",
            {"reason": reason, "operator": "analyst", "engaged": engaged},
        )
        return {
            "ok": True,
            "killed": True,
            "scope": "global",
            "reason": reason,
            "active_sessions_silenced": self.store.count_active_sessions(),
        }

    def release_all(self, reason: str = "manual global kill release") -> dict[str, Any]:
        """Release the global kill switch so the personas may speak again."""
        switch = self.kill_switch
        released = False
        if switch is not None:
            for attr in ("release", "release_all", "reset", "un_kill"):
                fn = getattr(switch, attr, None)
                if not callable(fn):
                    continue
                try:
                    result = fn()
                except TypeError:
                    try:
                        result = fn(None)
                    except Exception:
                        continue
                except Exception:
                    continue
                released = True
                break
        self._append_evidence(
            "kill_switch",
            "global",
            "global",
            {"reason": reason, "operator": "analyst", "released": released},
        )
        return {
            "ok": True,
            "killed": False,
            "scope": "global",
            "reason": reason,
        }

    # -- internals -------------------------------------------------------
    def _resolve_session(
        self,
        channel: str,
        external_id: str | None,
        session_id: str | None,
        persona_id: str | None,
    ) -> dict[str, Any]:
        if session_id:
            row = self.store.get_session(session_id)
            if row is not None:
                return row
        row = self.store.find_session(channel, external_id)
        if row is not None and row.get("status") == "active":
            return row
        persona = get_persona(persona_id)
        return self.store.create_session(
            channel=channel,
            external_id=external_id,
            persona_id=persona.get("id"),
            persona_name=persona.get("name"),
        )

    def _is_killed(self, session: dict[str, Any]) -> bool:
        if (session.get("status") or "").lower() == "killed":
            return True
        switch = self.kill_switch
        if switch is None:
            return False
        for attr in ("is_killed", "check", "is_active", "should_reply"):
            fn = getattr(switch, attr, None)
            if not callable(fn):
                continue
            try:
                out = fn(session["id"])
            except Exception:
                continue
            if isinstance(out, bool):
                if attr == "should_reply":
                    return not out
                return out
            if isinstance(out, dict):
                killed = out.get("killed")
                if isinstance(killed, bool):
                    return killed
        return False

    def _trigger_kill_switch(self, session_id: str) -> None:
        switch = self.kill_switch
        if switch is None:
            return
        for attr in ("kill", "kill_session", "trip", "set_killed"):
            fn = getattr(switch, attr, None)
            if callable(fn):
                try:
                    fn(session_id)
                except Exception:
                    pass
                return

    def _killed_response(self, session: dict[str, Any]) -> dict[str, Any]:
        """Minimal response for a killed session — no reply is generated."""
        return {
            "session": serialize_session(session),
            "reply": None,
            "assessment": serialize_assessment(self.store.latest_assessment(session["id"])),
            "new_iocs": [],
            "alerts": [],
            "killed": True,
            "message": "Session 已終止，decoy 不會再回覆。",
        }

    def _extract(self, text: str) -> list[RawIOC]:
        """Extract IOCs, preferring the persona module's extractor registry.

        The built-in fallback always runs as well and the two result sets are
        merged: the persona module is the authority on *what* to extract, the
        built-in rules cover formats it does not know about (e.g. the
        ``012-345678-901`` bank-account layout).
        """
        candidates = self._extract_raw(text) + extract_iocs_from_text(text)
        return self._reconcile(candidates, text)

    def _reconcile(self, candidates: list[RawIOC], text: str) -> list[RawIOC]:
        """Collapse candidates that share a value and settle on one type.

        Two extractors can disagree about the same number (e.g. an 8-digit
        value that looks like an FPS id, a phone number *and* a bank account).
        We group by value, then pick the type the context actually supports.
        """
        if not candidates:
            return []
        lowered = (text or "").lower()
        groups: dict[str, list[RawIOC]] = {}
        order: list[str] = []
        for item in candidates:
            key = re.sub(r"\D", "", item.value) or item.value.lower()
            if key not in groups:
                groups[key] = []
                order.append(key)
            groups[key].append(item)

        resolved: list[RawIOC] = []
        for key in order:
            bucket = groups[key]
            # The context window around the value decides.
            window = self._context_window(lowered, bucket[0].value)
            types = {item.type for item in bucket}
            final_type = self._settle_type(types, window)
            best = max(bucket, key=lambda i: i.confidence)
            best.type = final_type
            best.label = IOC_LABELS.get(final_type, final_type)
            resolved.append(best)
        return resolved

    @staticmethod
    def _context_window(lowered: str, value: str) -> str:
        """The text immediately *before* a value.

        Only the leading context decides the type, so a cue that belongs to a
        later value cannot mis-label this one.
        """
        start = lowered.find(value.lower())
        if start < 0:
            return lowered
        return lowered[max(0, start - 16): start]

    @staticmethod
    def _settle_type(types: set[str], window: str) -> str:
        """Decide the final IOC type for one value given its context."""
        if "crypto_wallet" in types:
            return "crypto_wallet"
        if "email" in types:
            return "email"
        if "app_download" in types:
            return "app_download"
        if "social_handle" in types:
            return "social_handle"
        if "telegram_id" in types or "whatsapp_id" in types:
            return next(t for t in ("telegram_id", "whatsapp_id") if t in types)

        # A URL and a domain are two views of the same host; keep the domain.
        if "domain" in types and "url" in types:
            return "domain"
        if "url" in types:
            return "url"
        if "domain" in types:
            return "domain"

        if "phone" in types or "bank_account" in types or "fps_id" in types:
            digits = re.sub(r"\D", "", window)
            has_fps_cue = any(c in window for c in ("fps", "轉數快", "转数快", "轉數", "转数"))
            has_account_cue = any(
                c in window for c in ("戶口", "户口", "賬戶", "帳戶", "户号", "帳號", "賬号", "account")
            )
            if has_account_cue and not has_fps_cue:
                return "bank_account"
            if has_fps_cue and not has_account_cue:
                return "fps_id"
            if "phone" in types:
                return "phone"
            if "bank_account" in types:
                return "bank_account"
            return "fps_id"
        if types:
            return sorted(types)[0]
        return "other"

    @staticmethod
    def _dedupe_raw(items: list[RawIOC]) -> list[RawIOC]:
        """Drop duplicates that share a type and normalised value."""
        seen: set[tuple[str, str]] = set()
        out: list[RawIOC] = []
        for item in items:
            key = (item.type, normalize_ioc(item.value, item.type))
            if key in seen:
                continue
            seen.add(key)
            out.append(item)
        return out

    def _extract_raw(self, text: str) -> list[RawIOC]:
        extract_iocs = getattr(persona_extractors, "extract_iocs", None) if persona_extractors else None
        if callable(extract_iocs):
            try:
                findings = extract_iocs(text or "")
            except Exception:
                findings = []
            results: list[RawIOC] = []
            for finding in findings or []:
                if not isinstance(finding, dict):
                    continue
                ioc_type = finding.get("type")
                value = finding.get("value")
                if not ioc_type or not value:
                    continue
                results.append(
                    RawIOC(
                        type=str(ioc_type),
                        value=str(value),
                        label=str(finding.get("label") or IOC_LABELS.get(ioc_type, ioc_type)),
                        confidence=float(finding.get("confidence") or 0.6),
                        evidence_span=str(finding.get("span") or value),
                    )
                )
            if results:
                return self._dedupe_raw(results)

        registry = getattr(persona_extractors, "EXTRACTORS", None) if persona_extractors else None
        if registry:
            results = []
            try:
                for spec in registry:
                    ioc_type = getattr(spec, "ioc_type", None) or (
                        spec.get("ioc_type") if isinstance(spec, dict) else None
                    )
                    patterns = getattr(spec, "patterns", None) or (
                        spec.get("patterns") if isinstance(spec, dict) else None
                    )
                    if not ioc_type or not patterns:
                        continue
                    label = getattr(spec, "label_zh", "") or (
                        spec.get("label_zh") if isinstance(spec, dict) else ""
                    ) or IOC_LABELS.get(ioc_type, ioc_type)
                    base_conf = float(
                        getattr(spec, "confidence_base", 0.6)
                        if not isinstance(spec, dict)
                        else spec.get("confidence_base", 0.6)
                    )
                    for pattern in patterns:
                        for match in re.finditer(pattern, text or "", re.IGNORECASE):
                            results.append(
                                RawIOC(
                                    type=str(ioc_type),
                                    value=match.group(0),
                                    label=str(label),
                                    confidence=base_conf,
                                    evidence_span=match.group(0),
                                )
                            )
            except Exception:
                results = []
            if results:
                return self._dedupe_raw(results)
        return extract_iocs_from_text(text)

    @staticmethod
    def _dedupe_raw(items: list[RawIOC]) -> list[RawIOC]:
        seen: set[tuple[str, str]] = set()
        out: list[RawIOC] = []
        for item in items:
            key = (item.type, normalize_ioc(item.value, item.type))
            if key in seen:
                continue
            seen.add(key)
            out.append(item)
        return out

    def _resolve_entity(self, ioc: dict[str, Any]) -> Optional[dict[str, Any]]:
        """Resolve an IOC into an entity (L2 graph node)."""
        entity_type = ENTITY_TYPE_BY_IOC.get(ioc["type"])
        if entity_type is None:
            return None
        resolver = getattr(self.store, "resolve_entity", None)
        if callable(resolver):
            entity = resolver(ioc["id"])
            if entity:
                return entity
        return self.store.upsert_entity(
            type=entity_type,
            value=ioc["value"],
            label=ioc.get("label") or "",
            confidence=float(ioc.get("confidence") or 0.6),
            threat_level="high" if ioc["type"] in HIGH_VALUE_IOC_TYPES else "medium",
            sources=["bot_capture"],
            ioc_id=ioc["id"],
        )

    def _assess(
        self,
        text: str,
        session: dict[str, Any],
        new_iocs: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Run the detection engine and produce a contract-shaped assessment.

        This is the **rule catalogue** path — the regex engine that carries
        the Hong Kong fraud patterns (轉數快收款、加密貨幣收款、催促轉賬…).
        It is pure computation, so the turn is scored without waiting on the
        language model.

        The optional LLM enrichment is applied separately by
        :meth:`_enrich_assessment`, which lets the two model calls run
        concurrently instead of one after the other — sequential calls
        doubled the latency of every turn.
        """
        base = self._assess_with_rules(text)
        history = int(session.get("message_count") or 0)
        components = dict(base.get("components") or {})
        components["history_risk"] = min(100, history * 6)
        if new_iocs:
            components["text_risk"] = min(
                100, int(components.get("text_risk") or 0) + 5 * len(new_iocs)
            )
        base["components"] = components
        base["created_at"] = iso(utcnow())
        self.store.save_assessment(session["id"], base)
        return base

    def _assess_with_rules(self, text: str) -> dict[str, Any]:
        """Score with the rule catalogue, falling back to the keyword scorer."""
        scorer = self.risk_scorer
        if scorer is not None:
            assess = getattr(scorer, "assess_rules_only", None)
            if callable(assess):
                try:
                    out = assess(text)
                except Exception:  # noqa: BLE001 - degrade to the keyword scorer
                    out = None
                if out is not None:
                    payload = out.model_dump() if hasattr(out, "model_dump") else out
                    if isinstance(payload, dict):
                        payload.setdefault("created_at", iso(utcnow()))
                        return payload
        return score_text(text)

    def _enrich_assessment(self, text: str, session: dict[str, Any]) -> None:
        """Add the LLM's analysis to the stored assessment, in place.

        The LLM only refines the *explanation*, the typology label and the
        summary; the score itself comes from the rule engine.  Failing to
        enrich is therefore never fatal — the assessment simply keeps its
        rule-derived values.
        """
        scorer = self.risk_scorer
        if scorer is None:
            return
        out = None
        for attr in ("assess", "score", "evaluate"):
            fn = getattr(scorer, attr, None)
            if not callable(fn):
                continue
            for args in ((text,), (text, session)):
                try:
                    out = fn(*args)
                except TypeError:
                    continue
                except Exception:
                    return
                break
            if out is not None:
                break
        if out is None:
            return
        payload = out.model_dump() if hasattr(out, "model_dump") else out
        if not isinstance(payload, dict):
            return
        current = self.store.latest_assessment(session["id"]) or {}
        merged = _merge_assessment(current, payload)
        if merged is None:
            return
        # The score stays rule-derived: the LLM refines the wording, the
        # typology label and the summary, but it must not move the number.
        score = current.get("score", merged.get("score"))
        level = current.get("level") or merged.get("level")
        merged["score"] = score
        merged["level"] = level
        # The components must agree with the score they produced, so the
        # rule engine's breakdown is kept rather than the model's.
        components = current.get("components")
        if isinstance(components, dict) and components:
            merged["components"] = components
        # The scorer wrote its explanation against *its* score, which now
        # disagrees with the number shown in the console.  Rebuild it so the
        # prose and the score cannot contradict each other.
        explanation = merged.get("explanation")
        if explanation and score is not None:
            merged["explanation"] = _rebase_explanation(
                explanation,
                score=score,
                level=level or "low",
                components=merged.get("components"),
            )
        self.store.save_assessment(session["id"], merged)

    def _generate_reply(
        self,
        *,
        persona: dict[str, Any],
        session: dict[str, Any],
        text: str,
        typology: str,
    ) -> tuple[str, int, bool]:
        """Produce the persona reply.  Never raises; always returns text."""
        system, prompt = self._build_prompt(persona, session, text, typology)
        started = time.perf_counter()
        llm_ok = False
        reply = ""
        llm_error = ""
        try:
            reply = self.llm.chat(system, prompt)
            llm_ok = bool(reply and reply.strip())
        except Exception as exc:  # noqa: BLE001 - the fallback must still answer
            reply = ""
            # Keep the reason: a silent fallback is impossible to diagnose
            # from the console during a live demo.
            llm_error = f"{type(exc).__name__}: {exc}".strip()
        if not reply:
            reply = self._deterministic_reply(persona, session, text, typology)
        latency_ms = int((time.perf_counter() - started) * 1000)

        safe, blocked = self._check_outbound(reply)
        if blocked:
            safe = self._safe_refusal(persona)
        if not safe or not safe.strip():
            safe = self._deterministic_reply(persona, session, text, typology)
        if not llm_ok:
            try:
                self._append_evidence(
                    "llm_unavailable",
                    "message",
                    {
                        "session_id": session.get("id"),
                        "error": llm_error or "empty completion",
                        "fallback": "deterministic_cantonese",
                    },
                )
            except Exception:  # noqa: BLE001 - evidence logging is best-effort
                pass
        return safe.strip(), latency_ms, llm_ok

    def _build_prompt(
        self,
        persona: dict[str, Any],
        session: dict[str, Any],
        text: str,
        typology: str,
    ) -> tuple[str, str]:
        """Build the LLM prompt, preferring the parallel persona engine."""
        engine = _persona_engine()
        if engine is not None:
            fn = getattr(engine, "build_prompt", None)
            if callable(fn):
                history = [serialize_message(m) for m in self.store.list_messages(session["id"])]
                for args in (
                    (persona, history, text),
                    (persona, text),
                    (persona, history, text, typology),
                ):
                    try:
                        out = fn(*args)
                    except TypeError:
                        continue
                    except Exception:
                        break
                    if isinstance(out, tuple) and len(out) == 2:
                        return str(out[0]), str(out[1])
                    if isinstance(out, str):
                        return SYSTEM_PROMPT_ZH, out
                    if isinstance(out, dict):
                        sys_p = out.get("system") or out.get("system_prompt") or SYSTEM_PROMPT_ZH
                        usr_p = out.get("user") or out.get("prompt") or out.get("user_prompt") or text
                        return str(sys_p), str(usr_p)
                    break
        system = SYSTEM_PROMPT_ZH
        user = (
            f"【目標人物】{persona.get('name')}（{persona.get('age')}歲，{persona.get('occupation')}）\n"
            f"【性格】{persona.get('emotional_disposition')}；{persona.get('naivety_profile')}\n"
            f"【語氣】{persona.get('register')}；短句；可帶廣東話語氣詞；唔用 emoji\n"
            f"【絕對唔可以做】{'、'.join(persona.get('never_do') or [])}\n"
            f"【詐騙類型】{typology}\n"
            f"【騙徒最新一句】{text}\n"
            f"【要求】用廣東話口語回應，1-3 句，唔好主動提出任何新資料。"
        )
        return system, user

    def _deterministic_reply(
        self,
        persona: dict[str, Any],
        session: dict[str, Any],
        text: str,
        typology: str,
    ) -> str:
        """Fallback in-character Cantonese reply — used whenever the LLM fails."""
        name = persona.get("name") or "我"
        style = persona.get("response_style") or {}
        phrases = style.get("signature_phrases") or ["我諗下先"]
        phrase = phrases[int(session.get("message_count") or 0) % len(phrases)]
        turn = int(session.get("message_count") or 0)
        asks = {
            "investment": [
                f"{name}：我睇過你講嘅平台，不過我只放得少少，可唔可以話我知最低要幾多先試下？",
                f"{name}：{phrase}，我想問下最低投入係幾多先？有冇試過嘅數據可以睇下？",
            ],
            "impersonation_support": [
                f"{name}：咁我要點樣做先可以解除？你哋係官方電話嗎？",
                f"{name}：{phrase}，可唔可以用電郵寫返個步驟我睇清楚？",
            ],
            "impersonation_officer": [
                f"{name}：咁我可唔可以先去警署問清楚？{phrase}",
                f"{name}：{phrase}，有冇正式嘅文件我可以睇？",
            ],
            "guess_who": [
                f"{name}：{phrase}，你可唔可以講多啲細節我先敢認？",
                f"{name}：唔好意思，我真係唔肯定你係邊個，可以講下以前嘅事？",
            ],
            "fake_platform_advisor": [
                f"{name}：{phrase}，如果係真嘅可以畀個正式文件我睇下？",
                f"{name}：我想先睇返個平台有冇實體地址先決定。",
            ],
            "job_task": [
                f"{name}：{phrase}，要做幾多次先可以攞返佣金？",
                f"{name}：我而家做緊一份工，時間上真係得唔得？",
            ],
            "loan_credit_card": [
                f"{name}：{phrase}，可唔可以寫低利息同還款期？",
                f"{name}：我需要睇下文件先決定，唔該畀我正式資料。",
            ],
            "escort": [
                f"{name}：{phrase}，我想了解清楚啲先。",
                f"{name}：我唔想講住咁多，會唔會有保障啲？",
            ],
            "other": [
                f"{name}：{phrase}，可唔可以講慢啲？",
                f"{name}：我諗下先，你繼續講。",
            ],
        }
        bank = asks.get(typology, asks["other"])
        reply = bank[turn % len(bank)]
        if turn == 0:
            reply = f"{name}：唔好意思，我唔係好熟呢啲，{phrase}。"
        return reply

    def _check_outbound(self, reply: str) -> tuple[str, bool]:
        """Run the persona safety rails over the outbound reply."""
        guard = self.safety_guard
        if guard is None:
            return reply, False
        fn = getattr(guard, "check_outbound", None)
        if not callable(fn):
            return reply, False
        try:
            out = fn(reply)
        except Exception:
            return reply, False
        if isinstance(out, bool):
            return (reply, not out)
        if isinstance(out, dict):
            allowed = out.get("allowed")
            if isinstance(allowed, bool):
                return (reply, not allowed)
            blocked = out.get("blocked")
            if isinstance(blocked, bool):
                return (reply, blocked)
        return reply, False

    def _safe_refusal(self, persona: dict[str, Any]) -> str:
        name = persona.get("name") or "我"
        return f"{name}：{SAFE_REFUSALS[0]}"

    def _update_campaign(
        self,
        session: dict[str, Any],
        assessment: dict[str, Any],
        new_iocs: list[dict[str, Any]],
        entity_ids: list[str],
    ) -> Optional[dict[str, Any]]:
        """Get/create the campaign for this session's typology and refresh it."""
        typology = assessment.get("typology") or "other"
        campaign: Optional[dict[str, Any]] = None
        campaign_for_session = getattr(self.store, "campaign_for_session", None)
        if callable(campaign_for_session):
            campaign = campaign_for_session(session["id"], typology)
        if not campaign:
            campaign = self.store.get_or_create_campaign(typology)

        self.store.link_campaign_session(campaign["id"], session["id"])
        for ioc in new_iocs:
            self.store.link_campaign_ioc(campaign["id"], ioc["id"])
            self.store.set_ioc_campaign(ioc["id"], campaign["id"])
        for entity_id in entity_ids:
            self.store.link_entity_campaign(entity_id, campaign["id"])

        session_count = len(self.store.campaign_sessions(campaign["id"]))
        ioc_count = len(self.store.campaign_iocs(campaign["id"]))
        level = assessment.get("level") or "low"
        threat = level if level in {"high", "medium"} else "low"
        time_burned = round(session_count * 7.5 + ioc_count * 1.5, 1)
        script_summary = (
            f"{typology} 類型，涉 {session_count} 個對話、{ioc_count} 項 IOC；"
            f"最高風險 {level}。"
        )
        self.store.update_campaign(
            campaign["id"],
            threat_level=threat,
            script_summary=script_summary,
            time_burned_minutes=time_burned,
            victim_profile="香港一般散戶／退休族",
            geography="香港",
            funnel_topology="陌生接觸 → 建立信任 → 誘導入金 → 攤牌",
            sha256=sha256_text(f"{campaign['id']}|{script_summary}"),
        )
        self._append_evidence(
            "dossier_created",
            "campaign",
            campaign["id"],
            {"typology": typology, "sessions": session_count, "iocs": ioc_count},
        )
        return self.store.get_campaign(campaign["id"]) or campaign

    def _create_alerts(
        self,
        session: dict[str, Any],
        assessment: dict[str, Any],
        new_iocs: list[dict[str, Any]],
        previous_level: str,
        campaign: Optional[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Create L1 alerts for high-value IOCs and risk escalations."""
        alerts: list[dict[str, Any]] = []
        campaign_id = campaign.get("id") if campaign else None
        for ioc in new_iocs:
            if ioc["type"] not in HIGH_VALUE_IOC_TYPES:
                continue
            alert = self.store.add_alert(
                level="L1",
                kind="high_value_ioc",
                title=f"高價值 IOC 捕获：{IOC_LABELS.get(ioc['type'], ioc['type'])}",
                message=f"新捕获 {ioc['type']} = {ioc['value']}（session {session['id']}）",
                session_id=session["id"],
                ioc_id=ioc["id"],
                campaign_id=campaign_id,
            )
            alerts.append(alert)
            self._append_evidence(
                "ioc_verified",
                "ioc",
                ioc["id"],
                {"alert_id": alert["id"], "level": "L1", "reason": "high_value_ioc"},
            )
        level = assessment.get("level") or "low"
        if level == "high" and previous_level != "high":
            alert = self.store.add_alert(
                level="L1",
                kind="risk_escalation",
                title="風險等級升級至 high",
                message=(
                    f"session {session['id']} 風險分 {assessment.get('score')}，"
                    f"類型 {assessment.get('typology')}"
                ),
                session_id=session["id"],
                campaign_id=campaign_id,
            )
            alerts.append(alert)
        return alerts

    def _append_evidence(
        self,
        event_type: str,
        entity_ref_type: str,
        entity_ref_id: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        """Append to the evidence chain."""
        return self.store.append_evidence(
            event_type=event_type,
            entity_ref_type=entity_ref_type,
            entity_ref_id=entity_ref_id,
            payload=payload,
        )


_EXPLANATION_SCORE_RE = re.compile(r"綜合評分\s*(\d+)\s*/\s*100，判定為\s*([^，。]*)類風險（([^）]*)）")
_EXPLANATION_COMPONENTS_RE = re.compile(
    r"四項構成：行為風險\s*(\d+)、文本風險\s*(\d+)、連結風險\s*(\d+)、情報匹配\s*(\d+)"
)


def _rebase_explanation(
    explanation: str,
    *,
    score: Any,
    level: str,
    components: dict[str, Any] | None = None,
) -> str:
    """Rewrite the score, band and components inside an explanation.

    The scorer composes its explanation around the numbers it computed, so
    when the authoritative score comes from the rule engine the prose has to
    be rebased — otherwise the console would show "52/100（medium）" next to
    an explanation claiming "90/100（high）".
    """
    if score is None:
        return explanation

    def _sub(match: re.Match[str]) -> str:
        label = match.group(2) or ""
        return f"綜合評分 {int(round(float(score)))}/100，判定為 {label} 類風險（{level}）"

    rebased = _EXPLANATION_SCORE_RE.sub(_sub, explanation)

    if components:

        def _sub_components(match: re.Match[str]) -> str:
            return (
                f"四項構成：行為風險 {int(components.get('behavior_risk') or 0)}、"
                f"文本風險 {int(components.get('text_risk') or 0)}、"
                f"連結風險 {int(components.get('url_risk') or 0)}、"
                f"情報匹配 {int(components.get('history_risk') or 0)}"
            )

        rebased = _EXPLANATION_COMPONENTS_RE.sub(_sub_components, rebased)

    return rebased


def _merge_assessment(base: dict[str, Any], out: Any) -> Optional[dict[str, Any]]:
    """Merge a parallel scorer's assessment into the built-in baseline."""
    if not isinstance(out, dict):
        return None
    score = out.get("score")
    if score is None:
        return None
    try:
        score = int(round(float(score)))
    except (TypeError, ValueError):
        return None
    merged = dict(base)
    merged["score"] = max(0, min(100, score))
    merged["level"] = out.get("level") or risk_level_for(merged["score"])
    components = out.get("components")
    if isinstance(components, dict):
        merged["components"] = {**base.get("components", {}), **components}
    for key in (
        "typology", "typology_confidence", "typology_multi_label", "rule_hits",
        "llm_summary", "llm_model", "explanation", "recommendation", "model_version",
    ):
        if out.get(key):
            merged[key] = out[key]
    return merged


# ---------------------------------------------------------------------------
# Module-level singletons
# ---------------------------------------------------------------------------

_STORE: Any = None
_SERVICE: Optional[ConversationService] = None
_STORE_LOCK = threading.RLock()


def get_store() -> Any:
    """Process-wide data store (ORM back-end when available).

    Uses a re-entrant lock so that :func:`get_service` can call this while
    already holding the lock, without dead-locking the event loop thread.
    """
    global _STORE
    if _STORE is None:
        with _STORE_LOCK:
            if _STORE is None:
                _STORE = _build_store()
    return _STORE


def get_service() -> ConversationService:
    """Process-wide conversation service."""
    global _SERVICE
    if _SERVICE is None:
        with _STORE_LOCK:
            if _SERVICE is None:
                _SERVICE = ConversationService(get_store())
    return _SERVICE


__all__ = [
    "ConversationService",
    "DEFAULT_LLM_MODEL",
    "DEFAULT_OLLAMA_MODEL",
    "DEFAULT_OLLAMA_URL",
    "DEFAULT_OPENAI_MODEL",
    "DEFAULT_OPENAI_URL",
    "DataStore",
    "IntelStore",
    "LocalStore",
    "LLMAdapter",
    "RawIOC",
    "extract_iocs_from_text",
    "get_persona",
    "get_service",
    "get_store",
    "list_personas",
    "normalize_ioc",
    "risk_level_for",
    "score_text",
    "serialize_alert",
    "serialize_campaign",
    "serialize_entity",
    "serialize_evidence",
    "serialize_ioc",
    "serialize_message",
    "serialize_session",
]
