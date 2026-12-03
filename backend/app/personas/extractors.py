# -*- coding: utf-8 -*-
"""IOC extractor specifications for the Aegis HK Persona Engine.

Each extractor is a *goal-directed probe*: it declares what kind of indicator
the persona is trying to coax out of the fraudster, which fraudster turn
intents make the probe natural, and the regex patterns used to detect the
indicator inside the fraudster's message.

Design notes
------------
* Detection runs against the *fraudster's* text only.  Persona text is never
  mined for IOCs (see ``app.personas.safety``).
* Patterns are intentionally strict: a false positive that turns a normal
  message into an "IOC" destroys analyst trust faster than a miss.
* ``confidence_base`` is the starting confidence; contextual cues (currency
  words, "收款", "加微信", ...) raise it, plain mention lowers it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable

# --------------------------------------------------------------------------
# Normalisers
# --------------------------------------------------------------------------


def norm_trim(value: str) -> str:
    """Strip surrounding whitespace and collapse internal whitespace runs."""
    return re.sub(r"\s+", " ", value).strip()


def norm_lowercase(value: str) -> str:
    """Lowercase the value."""
    return value.lower()


def norm_strip_separators(value: str) -> str:
    """Remove spaces, dashes, dots and parentheses used to disguise numbers."""
    return re.sub(r"[\s\-().]", "", value)


def norm_dedupe_digits(value: str) -> str:
    """Collapse runs of repeated digits (e.g. ``9999 8888 7777`` -> unchanged)."""
    return re.sub(r"(\d)\1+", r"\1", value)


def norm_url(value: str) -> str:
    """Canonicalise a URL: lowercase host, drop trailing slash, keep path."""
    v = norm_trim(value).rstrip("/")
    if "://" not in v:
        v = "http://" + v
    m = re.match(r"^(?P<scheme>[a-zA-Z][a-zA-Z0-9+.\-]*):\/\/(?P<rest>.*)$", v)
    if not m:
        return v.lower()
    rest = m.group("rest")
    host, _, tail = rest.partition("/")
    return f"{m.group('scheme').lower()}://{host.lower()}" + (f"/{tail}" if tail else "")


def norm_telegram(value: str) -> str:
    """Telegram handles are case-insensitive; keep the leading ``@``."""
    return norm_lowercase(norm_trim(value))


def norm_phone(value: str) -> str:
    """Normalise a phone number to E.164-ish form, defaulting to HK +852."""
    v = norm_strip_separators(value)
    if v.startswith("00852"):
        v = "+852" + v[5:]
    elif v.startswith("852") and not v.startswith("852"):
        v = "+852" + v[3:]
    if re.fullmatch(r"[6-9]\d{7}", v):
        v = "+852" + v
    return v


def norm_bank_account(value: str) -> str:
    """Bank account numbers keep digits only."""
    return re.sub(r"\D", "", value)


def norm_email(value: str) -> str:
    """Emails are case-insensitive as far as the domain goes."""
    v = norm_lowercase(norm_trim(value))
    if "@" in v:
        local, _, domain = v.partition("@")
        return f"{local}@{domain}"
    return v


def norm_crypto(value: str) -> str:
    """Crypto addresses are case-sensitive but we store a folded copy."""
    return norm_lowercase(norm_trim(value))


NORMALIZERS: dict[str, Callable[[str], str]] = {
    "trim": norm_trim,
    "lowercase": norm_lowercase,
    "strip_separators": norm_strip_separators,
    "dedupe_digits": norm_dedupe_digits,
    "url": norm_url,
    "telegram": norm_telegram,
    "phone": norm_phone,
    "bank_account": norm_bank_account,
    "email": norm_email,
    "crypto": norm_crypto,
}


def normalize(value: str, names: Iterable[str] | None) -> str:
    """Apply the named normalisers in order and return the result."""
    out = value
    for name in names or ():
        fn = NORMALIZERS.get(name)
        if fn is not None:
            out = fn(out)
    return out


# --------------------------------------------------------------------------
# Extractor dataclass
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Extractor:
    """A single formalised IOC probe."""

    id: str
    ioc_type: str
    goal_zh: str
    trigger_intents: tuple[str, ...]
    persona_prompt_zh: str
    patterns: tuple[str, ...]
    normalizers: tuple[str, ...] = ()
    priority: int = 5
    confidence_base: float = 0.6
    label_zh: str = ""
    require_context: bool = False
    context_terms: tuple[str, ...] = ()
    negative_terms: tuple[str, ...] = ()
    auxiliary: bool = False

    def compiled(self) -> list[re.Pattern[str]]:
        return [re.compile(p, re.IGNORECASE) for p in self.patterns]

    def as_spec(self) -> dict[str, Any]:
        """Serialise to the documented spec shape (for seeding / API)."""
        return {
            "id": self.id,
            "ioc_type": self.ioc_type,
            "goal_zh": self.goal_zh,
            "trigger_intents": list(self.trigger_intents),
            "persona_prompt_zh": self.persona_prompt_zh,
            "patterns": list(self.patterns),
            "normalizers": list(self.normalizers),
            "priority": self.priority,
            "confidence_base": self.confidence_base,
            "label_zh": self.label_zh,
            "normalize": self.normalizers[0] if self.normalizers else "trim",
        }


# --------------------------------------------------------------------------
# Shared regex fragments
# --------------------------------------------------------------------------

_TRC20 = r"\bT[A-Za-z1-9]{33,39}\b"
_BTC = r"\b(?:bc1[a-z0-9]{25,62}|[13][a-km-zA-HJ-NP-Z1-9]{25,34})\b"
_ETH = r"\b0x[a-fA-F0-9]{40}\b"
_HK_PHONE = r"(?:\+852[\s\-]?)?(?<![0-9])[6-9]\d{7}(?![0-9])"
_INTL_PHONE = r"\+\d{1,3}[\s\-]?\d{3,4}[\s\-]?\d{4,6}"
_EMAIL = r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"
_DOMAIN = (
    r"\b(?:[a-zA-Z0-9](?:[a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?\.)+"
    r"(?:com|net|org|io|hk|tw|cn|cc|top|vip|xyz|app|link|co|me|info|pro|biz|club|fun|space|icu|site|online)\b"
)
_URL = r"\b(?:https?://|www\.)[^\s，。；、）)】\]]+"
_TG = r"(?<![A-Za-z0-9_])@[A-Za-z][A-Za-z0-9_]{4,31}\b"
_APK = r"\b[\w\-]+\.(?:apk|apk\.download|apkdownload\.[a-z]{2,})\b"
_WA = r"(?:wa\.me/\+?\d{6,15}|whatsapp\.com/\+?\d{6,15})"
_FPS_UUID = r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"

# Context cues that raise confidence for a numeric/identifier match.
_BANK_CUES = (
    "賬戶", "户口", "戶口", "银行", "銀行", "轉數", "转数", "入數", "入数",
    "戶號", "账号", "帳號", "account number", "acct", "收款", "滙款", "汇款",
    "本行", "銀行戶口", "fps", "轉數快",
)
_PAYMENT_CUES = (
    "收款", "地址", "钱包", "wallet", "入數", "入金", "打款", "轉錢", "转钱",
    "轉數快", "fps", "收款碼", "收款方式", "pay to", "send to", "usdt", "btc",
    "eth", "地址", "acct", "account",
)
_CRYPTO_CUES = (
    "usdt", "trc20", "erc20", "btc", "bitcoin", "eth", "ethereum", "ethereum",
    "wallet", "钱包", "收款地址", "轉幣", "crypto", "泰達", "泰达", "地址",
)
_APP_CUES = ("apk", "下載", "download", "安裝", "安装", "app", "軟件", "软件", "測試版", "testflight")
_HANDLE_CUES = ("instagram", "ig", "fb", "facebook", "小紅書", "xiaohongshu", "threads", "x/", "twitter", "抖音", "tiktok", "line", "signal", "微信", "微信", "whatsapp", "telegram", "通訊", "通讯")



# --------------------------------------------------------------------------
# Extractor catalogue (>= 20 formalised probes)
# --------------------------------------------------------------------------

def _E(**kw: Any) -> Extractor:
    """Terse constructor: normalises tuple-typed fields."""
    for key in ("trigger_intents", "patterns", "normalizers", "context_terms", "negative_terms"):
        if key in kw and kw[key] is not None:
            kw[key] = tuple(kw[key])
    return Extractor(**kw)


EXTRACTORS: tuple[Extractor, ...] = (
    _E(
        id="extract_crypto_wallet", ioc_type="crypto_wallet",
        goal_zh="獲取加密貨幣收款地址（USDT TRC20 / ERC20 / BTC / ETH）",
        trigger_intents=["ask_wallet", "how_to_pay", "deposit_method", "ask_address", "payment_request"],
        persona_prompt_zh="自然咁問清楚收款地址或者钱包地址，因為自己唔識轉幣。",
        patterns=[_TRC20, _ETH, _BTC], normalizers=["trim", "lowercase"],
        priority=1, confidence_base=0.82, label_zh="加密貨幣收款地址",
        context_terms=_CRYPTO_CUES,
    ),
    _E(
        id="extract_crypto_wallet_trc20", ioc_type="crypto_wallet",
        goal_zh="針對 USDT TRC20 鏈嘅收款地址",
        trigger_intents=["ask_wallet", "deposit_method", "how_to_pay"],
        persona_prompt_zh="問清楚係 TRC20 定係 ERC20 網絡，要唔要揀鏈。",
        patterns=[_TRC20], normalizers=["trim", "lowercase"],
        priority=1, confidence_base=0.92, label_zh="USDT TRC20 收款地址",
        context_terms=["trc20", "usdt", "tether", "波場", "tron"],
    ),
    _E(
        id="extract_crypto_wallet_erc20", ioc_type="crypto_wallet",
        goal_zh="針對 Ethereum / ERC20 網絡收款地址",
        trigger_intents=["ask_wallet", "deposit_method", "how_to_pay"],
        persona_prompt_zh="問清楚係咪 ETH 網絡，要唔要 gas fee。",
        patterns=[_ETH], normalizers=["trim", "lowercase"],
        priority=1, confidence_base=0.9, label_zh="ETH / ERC20 收款地址",
        context_terms=["erc20", "eth", "ethereum", "以太", "gas"],
    ),
    _E(
        id="extract_crypto_wallet_btc", ioc_type="crypto_wallet",
        goal_zh="針對 Bitcoin 收款地址",
        trigger_intents=["ask_wallet", "deposit_method", "how_to_pay"],
        persona_prompt_zh="問 BTC 地址同埋要等幾耐先到。",
        patterns=[_BTC], normalizers=["trim", "lowercase"],
        priority=1, confidence_base=0.9, label_zh="Bitcoin 收款地址",
        context_terms=["btc", "bitcoin", "比特", "confirm"],
    ),
    _E(
        id="extract_fps_id", ioc_type="fps_id",
        goal_zh="獲取轉數快 FPS ID（手機號碼或 FPS 識別碼）",
        trigger_intents=["ask_payment", "ask_fps", "deposit_method", "how_to_pay"],
        persona_prompt_zh="自然咁問對方收錢用轉數快定係銀行過數，方便自己對數。",
        patterns=[_FPS_UUID, _HK_PHONE], normalizers=["trim", "strip_separators"],
        priority=1, confidence_base=0.72, label_zh="轉數快 FPS ID",
        context_terms=list(_BANK_CUES) + ["fps", "轉數快", "转数快", "fps id", "fpsid"],
    ),
    _E(
        id="extract_fps_uuid", ioc_type="fps_id",
        goal_zh="獲取 FPS 識別碼（UUID 形式）",
        trigger_intents=["ask_fps", "ask_payment", "how_to_pay"],
        persona_prompt_zh="問對方 FPS 識別碼喺邊度顯示，因為自己手機冇睇到。",
        patterns=[_FPS_UUID], normalizers=["trim", "lowercase"],
        priority=1, confidence_base=0.85, label_zh="FPS UUID 識別碼",
    ),
    _E(
        id="extract_bank_account", ioc_type="bank_account",
        goal_zh="獲取香港銀行賬戶號碼（須有賬戶／銀行／轉數 context）",
        trigger_intents=["ask_payment", "deposit_method", "how_to_pay", "ask_account"],
        persona_prompt_zh="問清楚要入邊個銀行戶口，因為自己怕入錯戶口。",
        patterns=[r"\b\d{8,12}\b", r"\b\d{3}-\d{7}\b"], normalizers=["trim", "strip_separators"],
        priority=1, confidence_base=0.6, label_zh="銀行賬戶號碼",
        require_context=True, context_terms=_BANK_CUES,
    ),
    _E(
        id="extract_bank_account_merchant", ioc_type="bank_account",
        goal_zh="獲取商戶／對公收款賬戶號碼",
        trigger_intents=["ask_payment", "ask_account"],
        persona_prompt_zh="問對方收款戶口係個人定公司戶口。",
        patterns=[r"\b\d{9,12}\b"], normalizers=["trim", "strip_separators"],
        priority=2, confidence_base=0.5, label_zh="收款賬戶號碼",
        require_context=True, context_terms=_BANK_CUES,
    ),
    _E(
        id="extract_domain", ioc_type="domain",
        goal_zh="獲取假平台／客服網站域名",
        trigger_intents=["ask_website", "ask_app", "how_to_join", "ask_link"],
        persona_prompt_zh="問清楚官方網址係點，想自己再睇多次。",
        patterns=[_DOMAIN], normalizers=["trim", "lowercase"],
        priority=2, confidence_base=0.72, label_zh="假平台域名",
        negative_terms=["gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "gov.hk", "police.gov.hk", "hsbc.com.hk", "hangseng.com", "aastocks.com", "apple.com", "icloud.com", "microsoft.com", "google.com"],
    ),
    _E(
        id="extract_url", ioc_type="url",
        goal_zh="獲取完整連結（假平台、APK 下載、收款頁）",
        trigger_intents=["ask_website", "ask_app", "ask_link", "how_to_join"],
        persona_prompt_zh="問清楚完整 link 係點寫，因為自己抄唔到。",
        patterns=[_URL], normalizers=["trim", "url"],
        priority=1, confidence_base=0.8, label_zh="可疑連結",
    ),
    _E(
        id='extract_phone_hk', ioc_type='phone',
        goal_zh='獲取香港電話號碼（+852 或 6/7/9 開頭 8 位）',
        trigger_intents=['ask_contact', 'ask_callback', 'ask_app', 'ask_wallet'],
        persona_prompt_zh='問對方聯絡電話，因為自己想打回去確認。',
        patterns=[_HK_PHONE], normalizers=['trim', 'strip_separators'],
        priority=1, confidence_base=0.7, label_zh='香港電話號碼',
    ),
    _E(
        id='extract_phone_intl', ioc_type='phone',
        goal_zh='獲取海外電話號碼（詐騙集團常見海外落地號）',
        trigger_intents=['ask_contact', 'ask_callback'],
        persona_prompt_zh='問對方打電話嘅號碼，想確認真係客服。',
        patterns=[_INTL_PHONE], normalizers=['trim', 'strip_separators'],
        priority=2, confidence_base=0.6, label_zh='海外電話號碼',
    ),
    _E(
        id='extract_email', ioc_type='email',
        goal_zh='獲取詐騙集團電郵地址',
        trigger_intents=['ask_contact', 'ask_email', 'ask_receipt'],
        persona_prompt_zh='問清楚收據或者合約發去邊個 email。',
        patterns=[_EMAIL], normalizers=['trim', 'lowercase'],
        priority=2, confidence_base=0.85, label_zh='電郵地址',
    ),
    _E(
        id='extract_telegram_id', ioc_type='telegram_id',
        goal_zh='獲取 Telegram 帳號或群組連結',
        trigger_intents=['ask_contact', 'ask_channel', 'how_to_join'],
        persona_prompt_zh='問清楚要加邊個 Telegram 群先可以開始。',
        patterns=[_TG, r"(?:t\.me|telegram\.me)/[A-Za-z0-9_+\-/]{4,}"],
        normalizers=['trim', 'lowercase'], priority=2, confidence_base=0.7,
        label_zh='Telegram 帳號',
        context_terms=['telegram', 'tg', '电报', '電報', '通訊', '通讯'],
    ),
    _E(
        id='extract_whatsapp_id', ioc_type='whatsapp_id',
        goal_zh='獲取 WhatsApp 號碼或 wa.me 連結',
        trigger_intents=['ask_contact', 'ask_callback', 'how_to_join'],
        persona_prompt_zh='問清楚 WhatsApp 點樣加，因為自己電話打唔通。',
        patterns=[_WA, r"(?<!\+)\b(?:852)?[6-9]\d{7}\b(?=\s*(?:whatsapp|wa|微信))"],
        normalizers=['trim', 'strip_separators'], priority=2, confidence_base=0.68,
        label_zh='WhatsApp 號碼',
    ),
    _E(
        id='extract_app_download', ioc_type='app_download',
        goal_zh='獲取假 APK／假 App 下載連結或安裝包名稱',
        trigger_intents=['ask_app', 'ask_download', 'how_to_join'],
        persona_prompt_zh='問清楚 App 點下載，因為自己手機搵唔到。',
        patterns=[_APK, r"\b[\w\-]+\.(?:apk|ipa|exe|dmg)\b", r"(?:play\.google\.com/store/apps|apps\.apple\.com)/[^\s]+"],
        normalizers=['trim', 'lowercase'], priority=1, confidence_base=0.68,
        label_zh='可疑 App 下載',
        context_terms=_APP_CUES,
    ),
    _E(
        id='extract_social_handle', ioc_type='social_handle',
        goal_zh='獲取社交平台帳號（IG / FB / 小紅書 / TikTok）',
        trigger_intents=['ask_contact', 'ask_channel', 'how_to_join'],
        persona_prompt_zh='問清楚官方社交媒體帳號，想睇下有冇人評價。',
        patterns=[r"(?:instagram|ig)\.com/[A-Za-z0-9_.]{3,}", r"(?:facebook|fb)\.com/[A-Za-z0-9_.\-]{3,}", r"xiaohongshu\.com/[A-Za-z0-9_/\-]+", r"(?:tiktok)\.com/@[A-Za-z0-9_.]+", r"(?:twitter|x)\.com/[A-Za-z0-9_]{3,}"],
        normalizers=['trim', 'lowercase'], priority=3, confidence_base=0.6,
        label_zh='社交平台帳號', context_terms=_HANDLE_CUES,
    ),
    _E(
        id='extract_wechat_id', ioc_type='social_handle',
        goal_zh='獲取微信／WeChat ID',
        trigger_intents=['ask_contact', 'ask_channel'],
        persona_prompt_zh='問清楚微信 ID，因為自己加唔到人。',
        patterns=[r'(?:wechat|微信|weixin)\s*(?:id|號|号)?\s*[:：]?\s*([A-Za-z][A-Za-z0-9_-]{5,19})'],
        normalizers=['trim', 'lowercase'], priority=3, confidence_base=0.6,
        label_zh='微信 ID',
    ),
    _E(
        id='extract_fake_platform_url', ioc_type='url',
        goal_zh='獲取假投資／假招聘平台專屬域名或連結',
        trigger_intents=['ask_website', 'how_to_join', 'ask_app'],
        persona_prompt_zh='問清楚要撳邊條 link 入去登記。',
        patterns=[r'\b(?:[a-z0-9-]+\.)+(?:top|xyz|vip|cc|icu|space|fun|click|link|club|pro)\b', r'\b[a-z0-9-]+\.(?:app|io|hk)\b'],
        normalizers=['trim', 'lowercase'], priority=1, confidence_base=0.74,
        label_zh='假平台網址',
        context_terms=['平台', 'platform', 'app', '下載', '註冊', '注册', '官網', '官网', '投資', '投资'],
    ),
    _E(
        id='extract_minimum_deposit', ioc_type='minimum_deposit', auxiliary=True,
        goal_zh='獲取最低入金金額與優惠連結（輔助確認平台規模）',
        trigger_intents=['ask_minimum', 'ask_fee', 'how_to_join'],
        persona_prompt_zh='問清楚最低要入幾多錢先開到戶口。',
        patterns=[r'(?:最低|最少|minimum|min\.?)\s*(?:入金|投入|存款)?\s*(?:金額)?\s*[：:]?\s*(?:USDT|HKD|RMB|USD|港幣|美元)?\s*([\d,]+(?:\.\d+)?)'],
        normalizers=['trim'], priority=4, confidence_base=0.4,
        label_zh='最低入金金額',
    ),
    _E(
        id='extract_merchant_name', ioc_type='merchant_name', auxiliary=True,
        goal_zh='獲取收款商戶名稱（用嚟確認公司登記有冇問題）',
        trigger_intents=['ask_account', 'ask_payment', 'ask_company'],
        persona_prompt_zh='問清楚收款戶口嘅公司名同埋商業登記號。',
        patterns=[r'(?:公司名|商戶名|戶口名|company name|merchant)\s*(?:稱呼)?\s*[：:]\s*([^，。\n]{2,30})'],
        normalizers=['trim'], priority=4, confidence_base=0.45,
        label_zh='收款商戶名稱',
    ),
    _E(
        id='extract_job_platform', ioc_type='url',
        goal_zh='獲取假招聘平台或刷單 App 連結',
        trigger_intents=['ask_app', 'ask_website', 'how_to_join', 'ask_task'],
        persona_prompt_zh='問清楚工作平台要點樣下載同登記。',
        patterns=[r'\b(?:[a-z0-9-]+\.)+(?:top|xyz|vip|cc|icu|space|fun|click|link|shop|work|job|hiring)\b'],
        normalizers=['trim', 'lowercase'], priority=1, confidence_base=0.74,
        label_zh='假招聘平台網址',
        context_terms=['工作', '招聘', '求職', '刷單', '墊底', '佣金', 'job', '任務', '任务'],
    ),
    _E(
        id='extract_gov_impersonation_contact', ioc_type='phone',
        goal_zh='獲取假冒政府／警務處嘅聯絡號碼',
        trigger_intents=['ask_contact', 'ask_callback', 'verify_officer'],
        persona_prompt_zh='問清楚係邊個部門同埋回電號碼，想去政府網站核實。',
        patterns=[r'(?:回電|致電|電話|熱線|热线|whatsapp|telegram)\s*(?:號碼|号码)?\s*(?:係|:|：)?\s*(\+?852[\s\-]?[6-9]\d{7})'],
        normalizers=['trim', 'strip_separators'], priority=1, confidence_base=0.78,
        label_zh='假冒官方聯絡號碼',
        context_terms=['警務處', '警察', '反詐騙', '反詐騙', '廉署', '入境處', '海關', '稅務', '政府', '银行', '銀行', '客服'],
    ),
    _E(
        id='extract_support_ticket_ref', ioc_type='case_ref', auxiliary=True,
        goal_zh='獲取客服工單號／個案編號（用嚟串連同一批詐騙）',
        trigger_intents=['ask_ticket', 'verify_agent', 'ask_case_no'],
        persona_prompt_zh='問清楚個案編號，等自己記低。',
        patterns=[r'(?:工單|個案|案件|单号|refer(?:ence)?|ticket|case)\s*(?:編號|编号|号码)?\s*[：:#]?\s*([A-Z0-9\-]{5,20})'],
        normalizers=['trim', 'lowercase'], priority=4, confidence_base=0.45,
        label_zh='客服工單編號',
    ),
    _E(
        id='extract_momo_alipay_qr', ioc_type='app_download',
        goal_zh='獲取第三方收款碼／聚合支付頁（內地客常見）',
        trigger_intents=['ask_payment', 'deposit_method', 'how_to_pay'],
        persona_prompt_zh='問清楚收款係咪用聚合支付，因為自己冇開呢個戶口。',
        patterns=[r'(?:支付寶|微信|wechat\s*pay|alipay|momo|轉數快|fps)\s*(?:收款|付款)?\s*(?:碼|码|連結|链接)?\s*[：:]?\s*(https?://[^\s，。]+|\+?852[6-9]\d{7})'],
        normalizers=['trim'], priority=2, confidence_base=0.6,
        label_zh='第三方收款碼／支付頁',
    ),
    _E(
        id='extract_crypto_exchange_address_book', ioc_type='exchange_memo', auxiliary=True,
        goal_zh='獲取交易所充值備註／地址簿名稱（確認收款平台）',
        trigger_intents=['ask_wallet', 'deposit_method', 'ask_network'],
        persona_prompt_zh='問清楚喺交易所入邊個網絡，備註要寫咩名。',
        patterns=[r'(?:備註|備注|note|tag|memo)\s*[：:]\s*([A-Za-z0-9_\-]{2,32})'],
        normalizers=['trim', 'lowercase'], priority=4, confidence_base=0.4,
        label_zh='交易所充值備註',
    ),
    _E(
        id='extract_promo_code', ioc_type='promo_code', auxiliary=True,
        goal_zh='獲取優惠碼／推薦碼（串連同一招募網絡）',
        trigger_intents=['ask_promo', 'ask_invite', 'ask_bonus'],
        persona_prompt_zh='問清楚有冇優惠碼或者推薦碼。',
        patterns=[r'(?:優惠碼|優惠券|推薦碼|推荐码|優惠|voucher|promo(?:code)?|invite(?:code)?|referral)\s*[：:#]?\s*([A-Z0-9\-]{3,20})'],
        normalizers=['trim', 'lowercase'], priority=4, confidence_base=0.5,
        label_zh='優惠碼／推薦碼',
    ),
    _E(
        id='extract_crypto_wallet_ton', ioc_type='crypto_wallet',
        goal_zh='獲取 TON 錢包地址（前綴 U／D／UQ）',
        trigger_intents=['ask_wallet', 'deposit_method'],
        persona_prompt_zh='問清楚係 TON 定 TRC20 網絡。',
        patterns=[r'\b(?:UQ|UQ[A-Za-z0-9]{20,60}|D[A-Za-z0-9]{47,49})\b'],
        normalizers=['trim', 'lowercase'], priority=2, confidence_base=0.7,
        label_zh='TON 錢包地址',
        context_terms=['ton', 'telegram', '電報'],
    ),
    _E(
        id='extract_crypto_wallet_sol', ioc_type='crypto_wallet',
        goal_zh='獲取 Solana 錢包地址',
        trigger_intents=['ask_wallet', 'deposit_method'],
        persona_prompt_zh='問清楚係咪 Solana 網絡。',
        patterns=[r'\b[1-9A-HJ-NP-Za-km-z]{43,44}\b'],
        normalizers=['trim', 'lowercase'], priority=2, confidence_base=0.55,
        label_zh='Solana 錢包地址',
        context_terms=['sol', 'solana'],
    ),
)

# --------------------------------------------------------------------------
# Runtime
# --------------------------------------------------------------------------


def _has_context(text_low: str, terms: Iterable[str]) -> bool:
    return any(term and term.lower() in text_low for term in terms)


def _span_around(text: str, start: int, end: int, pad: int = 28) -> str:
    lo = max(0, start - pad)
    hi = min(len(text), end + pad)
    return text[lo:hi].strip()


def extract_iocs(text: str) -> list[dict[str, Any]]:
    """Run every extractor over ``text`` and return raw IOC findings.

    Each finding is a dict with keys ``type``, ``value``, ``normalized_value``,
    ``span``, ``confidence`` and ``extractor_id`` (plus ``label`` and
    ``auxiliary``).  Findings are sorted by descending confidence then by
    priority so the highest-signal indicator comes first.
    """
    if not text or not text.strip():
        return []

    findings: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    text_low = text.lower()

    for extractor in sorted(EXTRACTORS, key=lambda e: (e.priority, -e.confidence_base)):
        for pattern in extractor.compiled():
            for match in pattern.finditer(text):
                raw = match.group(0)
                if not raw.strip():
                    continue
                value = match.group(1) if match.groups() else raw
                value = norm_trim(value)
                if not value:
                    continue

                confidence = extractor.confidence_base
                if extractor.negative_terms and _has_context(text_low, extractor.negative_terms):
                    continue
                if extractor.require_context and not _has_context(text_low, extractor.context_terms):
                    confidence -= 0.3
                elif extractor.context_terms and _has_context(text_low, extractor.context_terms):
                    confidence += 0.12
                confidence = max(0.05, min(0.99, round(confidence, 3)))

                normalized = normalize(value, extractor.normalizers)
                key = (extractor.ioc_type, normalized)
                if key in seen:
                    continue
                seen.add(key)

                findings.append({
                    "type": extractor.ioc_type,
                    "value": value,
                    "normalized_value": normalized,
                    "span": _span_around(text, match.start(), match.end()),
                    "confidence": confidence,
                    "extractor_id": extractor.id,
                    "label": extractor.label_zh,
                    "auxiliary": extractor.auxiliary,
                })

    findings.sort(key=lambda f: (f["auxiliary"], -f["confidence"], f["extractor_id"]))
    return findings
