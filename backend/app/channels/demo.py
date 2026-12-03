# -*- coding: utf-8 -*-
"""Deterministic demo data + scripted conversation player.

``seed_demo_data`` builds a realistic Hong Kong fraud dataset (sessions, IOCs,
entities, campaigns, evidence chain) using a fixed random seed so the demo is
reproducible.  ``play_demo`` drives a scripted fraud conversation turn by turn
through :class:`~app.channels.base.ConversationService`.
"""

from __future__ import annotations

import random
from typing import Any, Optional

from typing import Any

from app.channels.base import (
    CHANNELS,
    ENTITY_TYPE_BY_IOC,
    HIGH_VALUE_IOC_TYPES,
    IOC_TYPES,
    TYPOLOGIES,
    ConversationService,
    LocalStore,
    RawIOC,
    extract_iocs_from_text,
    get_persona,
    get_service,
    get_store,
    iso,
    new_id,
    normalize_ioc,
    risk_level_for,
    score_text,
    serialize_alert,
    serialize_campaign,
    serialize_entity,
    serialize_evidence,
    serialize_ioc,
    serialize_message,
    serialize_session,
    sha256_text,
    utcnow,
)

RANDOM_SEED = 20261202

# ---------------------------------------------------------------------------
# Realistic Hong Kong fraud fixtures
# ---------------------------------------------------------------------------

TRC20_WALLETS = [
    "TQn9Y2khEsLJW1ChVWFMSMeRDow5KcbLSE",
    "TKzxdSv2FZKQrEQ2xTmZ1YhJcBqKKgWXF",
    "TVj7RNVHy6thbM7BWdSe9G6gjwKzcQmZK9",
    "TXk3NpQm7vRs9WcLb4dYhF2aJgKu6XePn",
    "TYp9LqZ4mXvB7cNh3Jd8Sf5WgR2KeTnUy",
]

FAKE_DOMAINS = [
    "hk-global-crypto.top",
    "secure-hkbanks.com",
    "icloud-verify-hk.net",
    "globalfx-trading.io",
    "hkgoldeninvest.cc",
    "vanguard-ltd.hk",
    "smb-capital-partners.com",
    "citic-securities-vip.cn",
]

FAKE_APPS = [
    "GlobalCrypto.apk",
    "HKGolden.apk",
    "SecureTrade.apk",
    "GlobalFX.apk",
    "InvestMax.apk",
]

HK_PHONES = [
    "+852 9123 4567",
    "+852 9234 5678",
    "+852 9345 6789",
    "+852 9456 7890",
    "+852 9567 8901",
    "+852 9678 9012",
]

EMAILS = [
    "support.hkgolden@globalfx-trading.io",
    "kyc.verify@secure-hkbanks.com",
    "agent.lee@icloud-verify-hk.net",
    "advisor.wong@hkgoldeninvest.cc",
    "no.reply@vanguard-ltd.hk",
]

TELEGRAM_HANDLES = [
    "@GlobalFX_Advisor",
    "@HKGolden_Support",
    "@SecureTrade_HK",
    "@InvestMax_Official",
    "@CryptoMentor_Lee",
]

WHATSAPP_IDS = [
    "wa.me/85291234567",
    "whatsapp.com/85298765432",
    "wa.me/85266778899",
]

BANK_ACCOUNTS = [
    "012-345678-901",
    "038-765432-109",
    "043-112233-445",
    "826-445566-778",
]

FPS_IDS = [
    "12345678",
    "87654321",
    "99887766",
]

SOCIAL_HANDLES = [
    "instagram.com/globalfx.hk",
    "facebook.com/HKGoldenInvest",
    "t.me/GlobalFX_Advisor",
]


def _seeded_random() -> random.Random:
    """A deterministic RNG so every seed run produces identical data."""
    return random.Random(RANDOM_SEED)


# ---------------------------------------------------------------------------
# Scripted conversations (fraudster turns + the decoy's intent)
# ---------------------------------------------------------------------------

CONVERSATION_SCRIPTS: list[dict[str, Any]] = [
    {
        "channel": "web",
        "typology": "investment",
        "persona_id": "p_chan_56",
        "external_id": None,
        "turns": [
            "你好，我係環球Crypto嘅客戶服務阿Lee。你好嘅嘅係有興趣了解吓加密貨幣投資？",
            "我哋平台而家做緊年化 30% 保證回報嘅內幕交易。落 minimum deposit 5000 USDT 就開始賺。",
            "你只需要喺 https://hk-global-crypto.top 註冊，然後用 TRC20 收款地址 TQn9Y2khEsLJW1ChVWFMSMeRDow5KcbLSE 轉入。",
            "今日限時最後機會，过咗今晚就封閉入金。之後老師會帶你操作，保證穩賺唔好蝕。",
            "個平台仲要驗證身份，你畀個 FPS 識別碼 12345678 我幫你登記做 VIP。",
        ],
    },
    {
        "channel": "web",
        "typology": "investment",
        "persona_id": "p_chan_32",
        "external_id": None,
        "turns": [
            "小姐你好，我哋係全球期貨嘅投資顧問，見到你之前有興趣睇投資平台。",
            "呢個新平台保證回報，你可以先試 minimum deposit 1000 USDT，睇下有冇問題。",
            "請你下載 https://globalfx-trading.io/downloads/GlobalFX.apk 安裝返個 app。",
            "收款地址係 TKzxdSv2FZKQrEQ2xTmZ1YhJcBqKKgWXF，你轉完記得截圖俾我。",
            "唔使急，慢慢諗，不過今日內要完成先有 bonus 15%。",
        ],
    },
    {
        "channel": "telegram",
        "typology": "fake_platform_advisor",
        "persona_id": "p_chan_28",
        "external_id": "778812233",
        "turns": [
            "Hi 呢度係環球投資學院，我係你哋嘅 @GlobalFX_Advisor，可以講下平台。",
            "我哋帶單群內保證回報 20%，只要跟單就穩賺。你可以直接 @HKGolden_Support。",
            "入到群之後請你喺 https://hkgoldeninvest.cc/app 註冊然後打開個 invite。",
            "確認身份要用電郵 support.hkgolden@globalfx-trading.io 收驗證碼。",
            "今個禮拜報名有 30% 返利，過咗就冇。",
        ],
    },
    {
        "channel": "web",
        "typology": "impersonation_support",
        "persona_id": "p_chan_35",
        "external_id": None,
        "turns": [
            "你好，我係恒生銀行嘅客戶服務主任。系統顯示你嘅戶口有異常交易。",
            "為咗保障你嘅資金，需要你喺五分鐘內配合驗證。請提供銀行密碼同一次性驗證碼。",
            "或者你可以直接去 https://secure-hkbanks.com/verify 提交資料。",
            "請唔好同其他人講，因為係內部保安程序，保密先可以處理。",
            "我哋工號 4521，你嘅電話係 +852 9123 4567，啱唔啱？",
        ],
    },
    {
        "channel": "web",
        "typology": "impersonation_officer",
        "persona_id": "p_chan_61",
        "external_id": None,
        "turns": [
            "我係香港警務處反洗錢組嘅陳督察，你嘅戶口涉嫌洗錢，需要立即配合調查。",
            "唔好話畀屋企人知，保密係咪你嘅責任。",
            "為咗證明你清白，請即刻轉 80000 港元到一個安全戶口 012-345678-901。",
            "如果唔配合，我會發出通緝令。你嘅身份證號碼都要俾我核對。",
            "收到通知之後有 30 分鐘時限，唔好爭論。",
        ],
    },
    {
        "channel": "whatsapp",
        "typology": "guess_who",
        "persona_id": "p_chan_44",
        "external_id": "85291234567",
        "turns": [
            "阿妹你好，係我呀，好耐冇見，你仲記唔記得我？細契唔記得我？",
            "我而家做緊生意，最近搵到個好機會，你幫手支持下。",
            "你用 WhatsApp 呢個號碼？我哋加咗你個新號咩？",
            "我哋約埋去元朗見面先，你唔好話畀其他人知，驚親你屋企人。",
            "見面之前先轉 2000 俾我買禮物，戶口係 038-765432-109。",
        ],
    },
    {
        "channel": "web",
        "typology": "job_task",
        "persona_id": "p_chan_28",
        "external_id": None,
        "turns": [
            "你好，我哋係數碼易招聘，想搵你做兼職打字員，時薪 180 蚊。",
            "任務好簡單：喺平台墊付 500 蚊做第一單，完成 10 單就有 3000 蚊佣金。",
            "返第一單之後你可以即刻提現，前面墊付嘅錢會同佣金一齊退返。",
            "你嘅收款帳口喺邊度？我哋打錢畀你。",
            "今日做晒三單就有額外 200 蚊獎金。",
        ],
    },
    {
        "channel": "web",
        "typology": "loan_credit_card",
        "persona_id": "p_chan_56",
        "external_id": None,
        "turns": [
            "陳先生你好，我哋可以做私人貸款，息低至 1.2%，最快即日放款。",
            "申請要提交身份证同埋銀行資料，我哋會保密處理。",
            "如果想套現信用卡，可以做 6 期分期，額度 80000。",
            "麻煩你提供信用卡號碼、有效期同安全碼，我哋即刻申請。",
            "今日申請先有特惠利率。",
        ],
    },
    {
        "channel": "web",
        "typology": "other",
        "persona_id": "p_chan_32",
        "external_id": None,
        "turns": [
            "你好，我哋係商會會員服務中心，有個優惠想同你講。",
            "如果你有興趣，可以加我哋 WhatsApp 傾下。",
            "我哋搞緊健康資訊講座，免費送禮品。",
            "方便嘅話你留個電話，我哋再聯絡你。",
            "今日內回覆就有一份禮物包。",
        ],
    },
    {
        "channel": "web",
        "typology": "investment",
        "persona_id": "p_chan_61",
        "external_id": None,
        "turns": [
            "老闆你好，我係「環球Crypto」嘅項目經理，見到你有興趣睇數字資產。",
            "我哋有內幕消息，保证回報 45%，一年翻倍。",
            "你可以先用細注 2000 USDT 試下，睇完數據再決定。",
            "入金地址 TVj7RNVHy6thbM7BWdSe9G6gjwKzcQmZK9，平台 https://hk-global-crypto.top。",
            "VIP 客戶先可以攞到呢個配額。",
        ],
    },
    {
        "channel": "web",
        "typology": "impersonation_support",
        "persona_id": "p_chan_44",
        "external_id": None,
        "turns": [
            "你好，我係 Apple ID 嘅客服。你個賬戶喺icloud-verify-hk.net 驗證唔到。",
            "為咗重新驗證，你需要安裝 https://icloud-verify-hk.net/verify/Verify.apk。",
            "安裝之後輸入你嘅 Apple 密碼同埋驗證碼，我哋即刻幫你解鎖。",
            "唔好喺官方 App 度做，要用我哋個工具先得。",
            "五分鐘內做埋，否則賬戶會被鎖。",
        ],
    },
    {
        "channel": "telegram",
        "typology": "escort",
        "persona_id": "p_chan_28",
        "external_id": "556677889",
        "turns": [
            "你好，我係 @InvestMax_Official，專門提供私人顧問服務。",
            "想搵人陪傾偈或者見面都可以安排，安全可靠。",
            "第一次需要交 1000 蚊訂金，我哋會安排 @SecureTrade_HK 同你聯絡。",
            "唔好同朋友講，保密係行規。",
            "今晚仲有兩個時段。",
        ],
    },
]


def extract_for_seed(text: str) -> list[RawIOC]:
    """Extract IOCs for a seeded turn, using the same extractor as live chat."""
    service = get_service()
    return service._extract(text)


def _persona_for(persona_id: str | None) -> dict[str, Any]:
    """Resolve a persona dict for the seed script."""
    return get_persona(persona_id)


def seed_demo_data(reset: bool = False) -> dict[str, Any]:
    """Create a deterministic, realistic Hong Kong fraud dataset.

    Returns the contract's ``{ sessions, iocs, entities, campaigns }`` counts.
    """
    store = get_store()
    rng = _seeded_random()

    if reset:
        store.reset()

    service = get_service()

    session_ids: list[str] = []
    ioc_ids: list[str] = []
    entity_ids: list[str] = []
    campaign_ids: list[str] = []

    for script in CONVERSATION_SCRIPTS:
        persona = _persona_for(script.get("persona_id"))
        session = store.create_session(
            channel=script["channel"],
            external_id=script.get("external_id"),
            persona_id=persona.get("id"),
            persona_name=persona.get("name"),
        )
        session_ids.append(session["id"])
        store.append_evidence(
            event_type="message_captured",
            entity_ref_type="session",
            entity_ref_id=session["id"],
            payload={"seeded": True, "channel": script["channel"]},
        )

        message_ids: list[str] = []
        for turn_text in script["turns"]:
            inbound = store.add_message(
                session_id=session["id"],
                role="fraudster",
                channel=script["channel"],
                text=turn_text,
            )
            message_ids.append(inbound["id"])

            # Extract IOCs from the fraudster turn (same code path as live chat).
            for raw in extract_for_seed(turn_text):
                normalized = normalize_ioc(raw.value, raw.type)
                if not normalized:
                    continue
                if store.find_ioc(raw.type, normalized, session_id=session["id"]) is not None:
                    continue
                ioc = store.add_ioc(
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
                )
                ioc_ids.append(ioc["id"])
                store.append_evidence(
                    event_type="ioc_extracted",
                    entity_ref_type="ioc",
                    entity_ref_id=ioc["id"],
                    payload={"value": ioc["value"], "type": ioc["type"], "session_id": session["id"]},
                )
                entity_type = ENTITY_TYPE_BY_IOC.get(raw.type)
                if entity_type:
                    entity = store.upsert_entity(
                        type=entity_type,
                        value=ioc["value"],
                        label=ioc.get("label") or "",
                        confidence=float(ioc.get("confidence") or 0.6),
                        threat_level="high" if raw.type in HIGH_VALUE_IOC_TYPES else "medium",
                        sources=["bot_capture"],
                        ioc_id=ioc["id"],
                    )
                    if entity["id"] not in entity_ids:
                        entity_ids.append(entity["id"])
                    store.set_ioc_entity(ioc["id"], entity["id"])
                    store.link_entity_ioc(entity["id"], ioc["id"])

            # Decoy reply.
            store.add_message(
                session_id=session["id"],
                role="persona",
                channel=script["channel"],
                text=_seed_reply(script["typology"], len(message_ids)),
                latency_ms=rng.randint(420, 1600),
            )

        # Assessment from the concatenated fraudster text.
        all_text = " ".join(script["turns"])
        assessment = score_text(all_text)
        assessment["created_at"] = iso(utcnow())
        store.save_assessment(session["id"], assessment)
        store.update_session(
            session["id"],
            risk_score=assessment["score"],
            risk_level=assessment["level"],
            typology=assessment["typology"],
            iocs_found=len(store.session_iocs(session["id"])),
        )

        # Campaign.
        campaign = store.campaign_for_session(session["id"], assessment["typology"]) \
            if hasattr(store, "campaign_for_session") \
            else store.get_or_create_campaign(assessment["typology"])
        if campaign["id"] not in campaign_ids:
            campaign_ids.append(campaign["id"])
        store.link_campaign_session(campaign["id"], session["id"])
        session_ioc_ids = [i["id"] for i in store.session_iocs(session["id"])]
        for ioc_id in session_ioc_ids:
            store.link_campaign_ioc(campaign["id"], ioc_id)
            store.set_ioc_campaign(ioc_id, campaign["id"])
        for entity in store.list_entities(limit=1000):
            for ioc_id in store.entity_iocs(entity["id"]):
                if ioc_id in session_ioc_ids:
                    store.link_entity_campaign(entity["id"], campaign["id"])

    # Top up the dataset with extra synthetic IOCs / entities so the graph
    # has enough breadth for the D3 force layout.
    _top_up_iocs(store, rng, ioc_ids, entity_ids)
    # Simulate the follow-up corroboration that turns live captures into
    # verified intelligence (triple-source promotion rule).
    verified_count = _corroborate_iocs(store, rng)
    _refresh_campaigns(store, session_ids, campaign_ids)

    # Alerts for high-value IOCs.
    for ioc in store.list_iocs(limit=500):
        if ioc["type"] in HIGH_VALUE_IOC_TYPES:
            store.add_alert(
                level="L1",
                kind="high_value_ioc",
                title=f"高價值 IOC 捕获：{ioc['type']}",
                message=f"{ioc['value']}（session {ioc['session_id']}）",
                session_id=ioc["session_id"],
                ioc_id=ioc["id"],
                campaign_id=ioc["campaign_id"],
            )

    return {
        "sessions": store.count_sessions(),
        "iocs": len(store.list_iocs(limit=1000)),
        "verified_iocs": verified_count,
        "entities": len(store.list_entities(limit=1000)),
        "campaigns": len(store.list_campaigns(limit=200)),
        "evidence": len(store.list_evidence(limit=1000)),
        "alerts": len(store.list_alerts(limit=1000)),
        "messages": store.count_messages(),
    }


def _seed_reply(typology: str, turn_index: int) -> str:
    """A plausible decoy reply used for seeded conversations."""
    templates: dict[str, list[str]] = {
        "investment": [
            "陳美琳：我睇過你講嘅平台，不過我只放得少少，可唔可以話我知最低要幾多先試下？",
            "陳美琳：我諗下先，你講嘅 guarantee 聽落好吸引，但我想知有冇正式文件。",
            "陳美琳：可唔可以講慢啲？我想先睇清楚平台係邊間公司。",
            "陳美琳：我諗下先，可以畀個平台註冊頁面我自己睇下？",
            "陳美琳：可唔可以講慢啲，我想問下最低投入同埋點樣攞返錢。",
        ],
        "fake_platform_advisor": [
            "林卓瑤：等陣啦，你哋係邊間公司？有冇公司註冊資料？",
            "林卓瑤：我想知個平台有冇實體地址先決定。",
            "林卓瑤：等陣啦，可唔可以用文字講清楚啲？",
            "林卓瑤：我想睇返個平台有冇實體地址先決定。",
            "林卓瑤：等陣啦，我想問下有冇試過嘅數據。",
        ],
        "impersonation_support": [
            "何倩雯：我想睇清楚先，可唔可以提供書面資料？",
            "何倩雯：請你提供書面資料，我要核實先。",
            "何倩雯：我想睇清楚先，你哋係官方電話嗎？",
            "何倩雯：請你提供書面資料，唔好叫我即刻做。",
            "何倩雯：我想睇清楚先，可以寫個 email 俾我嗎？",
        ],
        "impersonation_officer": [
            "劉伯明：咁我可唔可以先去警署問清楚？我諗下先。",
            "劉伯明：你照講啦，我諗下先。",
            "劉伯明：咁我有冇正式嘅文件可以睇？我諗下先。",
            "劉伯明：你照講啦，我想確認先。",
            "劉伯明：咁我唔好意思，我諗下先。",
        ],
        "guess_who": [
            "黃詠詩：我想問清楚啲，你係邊個？我諗下先。",
            "黃詠詩：唔好意思，我真係唔肯定你係邊個，可以講下以前嘅事？",
            "黃詠詩：我想問清楚啲先，可唔可以用文字講？",
            "黃詠詩：我諗下先，之後我會再搵你。",
            "黃詠詩：我想問清楚啲，你唔好意思係咪搞錯人？",
        ],
        "job_task": [
            "林卓瑤：等陣啦，做幾多次先可以攞返佣金？",
            "林卓瑤：我而家做緊一份工，時間上真係得唔得？",
            "林卓瑤：等陣啦，我想知任務詳情先。",
            "林卓瑤：我諗下先，會唔會有合約？",
            "林卓瑤：等陣啦，我想睇清楚先。",
        ],
        "loan_credit_card": [
            "陳國強：我唔係好識呢啲，咁我應該點做？",
            "陳國強：我諗下先，可唔可以寫低利息同還款期？",
            "陳國強：我唔係好識呢啲，可唔可以畀正式文件我睇？",
            "陳國強：我諗下先，會唔會有隱藏費用？",
            "陳國強：我唔係好識呢啲，我想問清楚啲先。",
        ],
        "escort": [
            "林卓瑤：等陣啦，我想了解清楚啲先。",
            "林卓瑤：我諗下先，會唔會有保障啲？",
            "林卓瑤：等陣啦，我可以遲啲覆你？",
            "林卓瑤：我諗下先。",
            "林卓瑤：等陣啦，我想先問下朋友。",
        ],
        "other": [
            "陳美琳：我諗下先，可唔可以講慢啲？",
            "陳美琳：可唔可以講慢啲，我想了解多啲。",
            "陳美琳：我諗下先。",
            "陳美琳：可唔可以講慢啲？",
            "陳美琳：我諗下先，多謝。",
        ],
    }
    bank = templates.get(typology, templates["other"])
    return bank[turn_index % len(bank)]


def _top_up_iocs(
    store: Any,
    rng: random.Random,
    ioc_ids: list[str],
    entity_ids: list[str],
) -> None:
    """Add extra plausible IOCs so the graph has enough breadth."""
    extras: list[tuple[str, str, str]] = []
    for wallet in TRC20_WALLETS[2:]:
        extras.append(("crypto_wallet", wallet, "USDT TRC20 收款地址"))
    for domain in FAKE_DOMAINS[2:]:
        extras.append(("domain", domain, "可疑域名"))
    for phone in HK_PHONES[2:]:
        extras.append(("phone", phone, "香港電話號碼"))
    for email in EMAILS[2:]:
        extras.append(("email", email, "電郵地址"))
    for handle in TELEGRAM_HANDLES[2:]:
        extras.append(("telegram_id", handle, "Telegram 帳號"))
    for app in FAKE_APPS[2:]:
        extras.append(("app_download", app, "可疑安裝包"))
    for account in BANK_ACCOUNTS[2:]:
        extras.append(("bank_account", account, "銀行賬戶號碼"))
    for fps in FPS_IDS[1:]:
        extras.append(("fps_id", fps, "轉數快 FPS 識別碼"))
    for social in SOCIAL_HANDLES:
        extras.append(("social_handle", social, "社交平台帳號"))
    for wa in WHATSAPP_IDS[1:]:
        extras.append(("whatsapp_id", wa, "WhatsApp 號碼"))

    for ioc_type, value, label in extras:
        normalized = normalize_ioc(value, ioc_type)
        if not normalized or store.find_ioc(ioc_type, normalized) is not None:
            continue
        session = store.list_sessions(limit=1)
        session_id = session[0]["id"] if session else None
        ioc = store.add_ioc(
            type=ioc_type,
            value=value,
            normalized_value=normalized,
            label=label,
            confidence=round(rng.uniform(0.55, 0.95), 2),
            session_id=session_id,
            message_id=None,
            evidence_span=value,
            evidence_message_id=None,
            sources=["bot_capture"],
        )
        ioc_ids.append(ioc["id"])
        entity_type = ENTITY_TYPE_BY_IOC.get(ioc_type)
        if entity_type:
            entity = store.upsert_entity(
                type=entity_type,
                value=ioc["value"],
                label=label,
                confidence=float(ioc["confidence"]),
                threat_level="high" if ioc_type in HIGH_VALUE_IOC_TYPES else "medium",
                sources=["bot_capture"],
                ioc_id=ioc["id"],
            )
            if entity["id"] not in entity_ids:
                entity_ids.append(entity["id"])
            store.set_ioc_entity(ioc["id"], entity["id"])
            store.link_entity_ioc(entity["id"], ioc["id"])


def _corroborate_iocs(store: Any, rng: random.Random) -> int:
    """Promote a realistic subset of IOCs to ``verified``.

    A live capture only carries the ``bot_capture`` source, so under the
    triple-source rule nothing would ever be promoted.  In a real deployment
    the second and third sources arrive later — a URL reputation feed, an
    operator sign-off, a bank or exchange confirming the account.  The seed
    simulates that follow-up so the console shows a believable spread of
    verified, verifying and freshly captured indicators.
    """

    # Which corroborating source plausibly applies to which IOC type.
    source_by_type: dict[str, list[str]] = {
        "crypto_wallet": ["exchange_confirmation", "operator_confirmation"],
        "bank_account": ["bank_confirmation", "operator_confirmation"],
        "fps_id": ["bank_confirmation", "operator_confirmation"],
        "domain": ["url_reputation", "operator_confirmation"],
        "url": ["url_reputation", "operator_confirmation"],
        "app_download": ["url_reputation", "operator_confirmation"],
        "phone": ["url_reputation", "operator_confirmation"],
        "telegram_id": ["operator_confirmation"],
        "whatsapp_id": ["operator_confirmation"],
        "email": ["url_reputation", "operator_confirmation"],
        "social_handle": ["operator_confirmation"],
    }

    promoted = 0
    for ioc in store.list_iocs(limit=1000):
        if ioc.get("status") != "captured":
            continue
        ioc_type = str(ioc.get("type") or "")
        candidates = source_by_type.get(ioc_type)
        if not candidates:
            continue

        sources = list(ioc.get("sources") or [])
        if "bot_capture" not in sources:
            sources.append("bot_capture")

        # Roughly two thirds of capturable IOCs get corroborated; the rest
        # stay pending, which is what a live queue actually looks like.
        if rng.random() > 0.68:
            store.update_ioc(ioc["id"], sources=sources, status="verifying")
            continue

        sources.append(rng.choice(candidates))
        store.update_ioc(
            ioc["id"],
            sources=sources,
            status="verified",
            confidence=min(1.0, float(ioc.get("confidence") or 0.0) + 0.2),
        )
        promoted += 1
        store.add_alert(
            level="L1",
            kind="ioc_verified",
            title=f"IOC 已核實：{ioc.get('label') or ioc.get('value')}",
            message=(
                f"{ioc_type} `{ioc.get('value')}` 已由 "
                f"{'、'.join(sorted(set(sources)))} 等 {len(set(sources))} 個獨立來源核實。"
            ),
            session_id=ioc.get("session_id"),
            ioc_id=ioc["id"],
            campaign_id=ioc.get("campaign_id"),
        )
    return promoted


def _refresh_campaigns(store: Any, session_ids: list[str], campaign_ids: list[str]) -> None:
    """Recompute campaign roll-ups so dossiers match the graph."""
    for campaign in store.list_campaigns(limit=200):
        cid = campaign["id"]
        sessions = store.campaign_sessions(cid)
        iocs = store.campaign_iocs(cid)
        level = "low"
        for session_id in sessions:
            row = store.get_session(session_id)
            if row is None:
                continue
            if risk_level_for(int(row.get("risk_score") or 0)) == "high":
                level = "high"
            elif risk_level_for(int(row.get("risk_score") or 0)) == "medium" and level == "low":
                level = "medium"
        summary = (
            f"{campaign['typology']} 類型：涉 {len(sessions)} 個對話、{len(iocs)} 項 IOC，"
            f"最高風險 {level}。"
        )
        store.update_campaign(
            cid,
            threat_level=level,
            script_summary=summary,
            time_burned_minutes=round(len(sessions) * 8.5 + len(iocs) * 1.2, 1),
            victim_profile="香港一般散戶／退休族／中小企老闆",
            geography="香港（九龍、新界、港島）",
            funnel_topology="陌生接觸 → 建立信任 → 誘導下載／入金 → 攤牌封鎖",
            sha256=sha256_text(f"{cid}|{summary}"),
        )


def play_demo(session_id: str, turns: int = 3) -> dict[str, Any]:
    """Drive a scripted fraud conversation through the live orchestration.

    Uses :meth:`ConversationService.handle_incoming` for every turn, so IOCs,
    assessments, campaigns, alerts and evidence are produced by exactly the
    same code path as a real chat.
    """
    service = get_service()
    store = service.store

    detail = service.get_session_detail(session_id)
    if detail is None:
        raise KeyError(f"session {session_id} 不存在")

    typology = detail["session"].get("typology") or "other"
    script = next(
        (s for s in CONVERSATION_SCRIPTS if s["typology"] == typology),
        CONVERSATION_SCRIPTS[0],
    )
    persona_id = detail["session"].get("persona_id") or script.get("persona_id")

    turn_texts = script["turns"][: max(1, int(turns))]
    history: list[dict[str, Any]] = []
    last: dict[str, Any] = {}
    for text in turn_texts:
        last = service.handle_incoming(
            channel=detail["session"].get("channel") or "web",
            external_id=None,
            text=text,
            session_id=session_id,
            persona_id=persona_id,
        )
        history.append(
            {
                "fraudster": text,
                "persona": (last.get("reply") or {}).get("text") or "",
                "risk_score": (last.get("assessment") or {}).get("score"),
                "new_iocs": [i.get("value") for i in last.get("new_iocs") or []],
            }
        )

    final_detail = service.get_session_detail(session_id) or {}
    return {
        "ok": True,
        "session": final_detail.get("session"),
        "turns": history,
        "messages": final_detail.get("messages", []),
        "assessment": final_detail.get("assessment"),
        "iocs": final_detail.get("iocs", []),
        "campaign": final_detail.get("campaign"),
        "evidence": final_detail.get("evidence", []),
        "alerts": [serialize_alert(a) for a in store.list_alerts(limit=50)],
        "last_response": last,
    }


__all__ = ["seed_demo_data", "play_demo", "CONVERSATION_SCRIPTS", "RANDOM_SEED"]
