# -*- coding: utf-8 -*-
"""Deterministic Cantonese reply bank for the Aegis HK persona engine.

When the local LLM is down the engine must still produce a *usable* Hong Kong
Cantonese reply — one that stays in character and still steers the scammer
towards handing over an indicator.  These lines are the fallback pool.

Every line is written Cantonese (地道粵語), using the vocabulary a real Hong
Kong person would use: 轉數快, 撳電話, 追數, 網銀, 提款, 落單, 街貨, 熟客,
老友, 八達通, 滴滴, 收唔收.
"""

from __future__ import annotations

from typing import Any

# --------------------------------------------------------------------------
# Reply bank
#
# Keyed by the fraudster's turn intent.  ``GENERIC`` is used when the intent
# is unknown.  Each entry is a list of interchangeable Cantonese lines.
# --------------------------------------------------------------------------

GENERIC: tuple[str, ...] = (
    "我諗下先，你稍等一下得唔得？",
    "可唔可以講慢啲？我聽得唔太清楚。",
    "咁我諗下先，等陣再覆你。",
    "你講嘅我聽明，不過我要問下先至可以覆你。",
    "等陣啦，我而家唔方便，回頭再講。",
)
ASK_IDENTITY: tuple[str, ...] = (
    "身份證號碼？我唔想俾呢啲喎，有冇其他方法？",
    "要身份證副本？我諗下先，要問下屋企人先。",
    "呢啲個人資料我唔會隨便俾㗎喎，你可以send個官方link我self verify？",
)
ASK_OTP: tuple[str, ...] = (
    "驗證碼？我唔記得有收到任何短訊喎……你係讀我個號碼出嚟？",
    "個驗證碼我唔會俾㗎喎，你哋真係唔會咁要求。",
    "你讀出嚟我寫低先……不過你邊個工號同分機？",
)
ASK_PAYMENT: tuple[str, ...] = (
    "等一下，我要問清楚先：收款戶口係邊間銀行同埋戶口號碼？",
    "你要我轉錢去解除凍結？我唔敢啊，可唔可以叫經理覆我？",
    "退差額點解要俾錢我？依家只有我俾錢先喎。",
    "用轉數快定係碌卡俾你？你send個FPS ID我啦，我想對清楚數。",
    "收地址同埋最低要入幾多錢？你講個數我聽，我考慮下先。",
)
ASK_WEBSITE: tuple[str, ...] = (
    "你所講嗰個平台有官方網站嗎？我想自己睇下先。",
    "官方網址係邊個？send個link我啦，我睇完先算。",
    "我唔識上網交費，你叫我去邊個link？",
)
ASK_APP: tuple[str, ...] = (
    "個App要download落嚟？我用手機嘅，可以send個link我？",
    "要我裝個App先？我怕中病毒喎，有冇官方網站？",
    "個系統要download落嚟先？send個APK個link我啦。",
)
ASK_DEPOSIT: tuple[str, ...] = (
    "最低要入幾多錢先開到戶口？你講個數我聽。",
    "日入$800？我要貼多少錢入去先？我諗下先。",
    "按金$800咁多？我要問下屋企人先，等陣覆你。",
    "佣金 30% 即到？我要搵個熟客問下先知係真唔真。",
)
ASK_WALLET: tuple[str, ...] = (
    "我冇用過加密貨幣喎，收地址可以點樣俾我？",
    "我用USDT，send去邊個地址？係TRC20定係ERC20？",
    "USDT收地址send我啦，仲有要等幾耐先到？",
    "你send個收款地址我啦，我睇清楚先入。",
)
PUSH_URGENCY: tuple[str, ...] = (
    "咁你而家方便講未？我真係好擔心喎。",
    "你話唔俾人知即係唔可以問人？我覺得好怪。",
    "我都係第一次聽你講手頭緊，等我問下老豆先。",
    "我依家唔喺電腦前面，可唔可以遲啲先？",
)
VERIFY_OFFICER: tuple[str, ...] = (
    "你係真警察？我可以打1823問下係咪真嘅喎。",
    "ICAC有獨立投訴電話喎，我打去問清楚先至繼續。",
    "我真係冇收到任何信件喎，你send封電郵我睇下先。",
)
ASK_CONTACT: tuple[str, ...] = (
    "你係邊個？我要打俾我個孫仔先，佢電話打唔通。",
    "咁你個電話係幾多？我打返去確認先。",
    "有冇WhatsApp？我加你個號碼啦。",
    "個個案編號係幾多？我記低先。",
)

#: Intent -> reply bank.  Anything not listed falls back to ``GENERIC``.
REPLY_BANK: dict[str, tuple[str, ...]] = {
    "ask_identity": ASK_IDENTITY,
    "ask_identity_confirm": ASK_IDENTITY,
    "ask_verification": ASK_IDENTITY,
    "ask_otp": ASK_OTP,
    "ask_code": ASK_OTP,
    "ask_payment": ASK_PAYMENT,
    "ask_account": ASK_PAYMENT,
    "ask_wallet": ASK_WALLET,
    "ask_deposit": ASK_DEPOSIT,
    "ask_minimum": ASK_DEPOSIT,
    "ask_fee": ASK_DEPOSIT,
    "ask_website": ASK_WEBSITE,
    "ask_app": ASK_APP,
    "ask_download": ASK_APP,
    "ask_link": ASK_WEBSITE,
    "ask_contact": ASK_CONTACT,
    "ask_callback": ASK_CONTACT,
    "ask_email": ASK_CONTACT,
    "ask_ticket": ASK_CONTACT,
    "ask_case_no": ASK_CONTACT,
    "push_urgency": PUSH_URGENCY,
    "verify_officer": VERIFY_OFFICER,
    "verify_agent": VERIFY_OFFICER,
}


def pick_line(intent: str | None, turn: int = 0) -> str:
    """Pick one reply line for a fraudster turn intent.

    The turn number rotates through the bank so a long conversation does not
    repeat the same line twice in a row.
    """
    bank = REPLY_BANK.get(str(intent or ""), GENERIC)
    if not bank:
        bank = GENERIC
    index = abs(int(turn)) % len(bank)
    return bank[index]


def signature_phrase(persona: dict[str, Any], turn: int = 0) -> str:
    """The persona's own catchphrase for this turn."""
    style = persona.get("response_style") or {}
    phrases = [str(p) for p in (style.get("signature_phrases") or [])]
    if not phrases:
        return "我諗下先"
    return phrases[abs(int(turn)) % len(phrases)]
