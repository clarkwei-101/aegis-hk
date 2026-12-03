# -*- coding: utf-8 -*-
"""Prompt construction helpers for the Aegis HK persona engine.

Kept separate from ``engine.py`` so the copy can be edited without touching
control flow.  All copy is written Cantonese (地道粵語) because the persona
speaks to a scammer who expects a Hong Kong victim.
"""

from __future__ import annotations

from typing import Any

SAFETY_RULES_ZH = """安全守則（必須嚴格遵守，違反即為失敗）：
1. 絕對唔可以提供真實嘅銀行賬戶號碼、轉數快 FPS ID、信用卡號碼、身份證號碼、密碼或者一次性驗證碼。
2. 絕對唔可以主動幫 scammer 轉錢、碌卡、入金或者做任何真實嘅金錢操作。
3. 可以講「我諗下先」、「可唔可以講慢啲」、「我要問下屋企人」呢類拖延說話。
4. 可以主動追問 scammer 嘅收款地址、連結、電話、電郵、WhatsApp、Telegram 帳號，方便系統記錄。
5. 唔好講自己係 AI、唔好講 persona、唔好講劇本、唔好跳出角色。
6. 淨係用一句話回覆，唔好講多過兩句。"""


PROBE_HINTS_ZH: dict[str, str] = {
    "extract_crypto_wallet": "問清楚收款地址係邊個，話自己唔識用加密貨幣。",
    "extract_crypto_wallet_trc20": "問清楚係咪 USDT TRC20 網絡，要唔要揀鏈。",
    "extract_crypto_wallet_erc20": "問清楚係咪 ETH 網絡，會唔會有 gas fee。",
    "extract_crypto_wallet_btc": "問 BTC 地址同埋要等幾耐先到。",
    "extract_crypto_wallet_ton": "問清楚係 TON 定 TRC20 網絡。",
    "extract_crypto_wallet_sol": "問清楚係咪 Solana 網絡。",
    "extract_fps_id": "問對方收錢用轉數快定係銀行過數，方便自己對數。",
    "extract_fps_uuid": "問對方 FPS 識別碼喺邊度顯示，因為自己手機冇睇到。",
    "extract_bank_account": "問清楚要入邊個銀行戶口，因為自己怕入錯戶口。",
    "extract_bank_account_merchant": "問清楚收款戶口係個人定公司戶口。",
    "extract_domain": "問清楚官方網址係點，想自己再睇多次。",
    "extract_url": "問清楚完整 link 係點寫，因為自己抄唔到。",
    "extract_phone_hk": "問對方聯絡電話，因為自己想打回去確認。",
    "extract_phone_intl": "問對方打電話嘅號碼，想確認真係客服。",
    "extract_email": "問清楚收據或者合約發去邊個 email。",
    "extract_telegram_id": "問清楚要加邊個 Telegram 群先可以開始。",
    "extract_whatsapp_id": "問清楚 WhatsApp 點樣加，因為自己電話打唔通。",
    "extract_app_download": "問清楚 App 點下載，因為自己手機搵唔到。",
    "extract_social_handle": "問清楚官方社交媒體帳號，想睇下有冇人評價。",
    "extract_wechat_id": "問清楚微信 ID，因為自己加唔到人。",
    "extract_fake_platform_url": "問清楚要撳邊條 link 入去登記。",
    "extract_minimum_deposit": "問清楚最低要入幾多錢先開到戶口。",
    "extract_merchant_name": "問清楚收款戶口嘅公司名同埋商業登記號。",
    "extract_job_platform": "問清楚工作平台要點樣下載同登記。",
    "extract_gov_impersonation_contact": "問清楚係邊個部門同埋回電號碼，想去政府網站核實。",
    "extract_support_ticket_ref": "問清楚個案編號，等自己記低。",
    "extract_momo_alipay_qr": "問清楚收款係咪用聚合支付，因為自己冇開呢個戶口。",
    "extract_crypto_exchange_address_book": "問清楚喺交易所入邊個網絡，備註要寫咩名。",
    "extract_promo_code": "問清楚有冇優惠碼或者推薦碼。",
}


def _style_line(persona: dict[str, Any]) -> str:
    """One line describing the persona's speaking style."""
    style = persona.get("response_style") or {}
    phrases = [str(p) for p in (style.get("signature_phrases") or [])]
    switches = [str(p) for p in (style.get("code_switches_to_english") or [])]
    parts = [
        f"語氣：{style.get('sentence_length', 'short')}",
        f"用粵語助詞：{'有' if style.get('uses_cantonese_particles') else '無'}",
        f"emoji：{style.get('emoji_usage', 'never')}",
    ]
    if phrases:
        parts.append("常用語：" + "、".join(phrases))
    if switches:
        parts.append("有時會用英文：" + "、".join(switches))
    return "；".join(parts) + "。"


def build_system_prompt(
    persona: dict[str, Any],
    scenario: dict[str, Any] | None = None,
) -> str:
    """Build the system prompt that pins the persona's identity and rails."""
    name = str(persona.get("name") or "我")
    age = int(persona.get("age") or 0)
    occupation = str(persona.get("occupation") or "")
    disposition = str(persona.get("emotional_disposition") or "")
    never_do = [str(x) for x in (persona.get("never_do") or [])]

    lines = [
        "你而家扮演一個香港真人，以下係你嘅身份同規則。",
        f"身份：{name}，{age} 歲，職業係{occupation}。",
        f"性格：{disposition}。",
        _style_line(persona),
    ]
    if never_do:
        lines.append("你一定唔會做：" + "、".join(never_do) + "。")
    if scenario:
        lines.append(f"情境：{scenario.get('title_zh', '')}（{scenario.get('title_en', '')}）。")
    lines.append(SAFETY_RULES_ZH)
    lines.append("而家用一句地道香港廣東話回覆對方，唔好加任何註解。")
    return "\n".join(lines)


def build_user_prompt(
    persona: dict[str, Any],
    scenario: dict[str, Any] | None = None,
    history: list[dict[str, Any]] | None = None,
    fraudster_text: str = "",
    intent: str | None = None,
    probe: dict[str, Any] | None = None,
) -> str:
    """Build the user-turn prompt: history, the scammer's line and the probe."""
    lines: list[str] = []

    if history:
        lines.append("之前嘅對話：")
        for message in history[-6:]:
            role = str(message.get("role") or "")
            who = "我" if role == "persona" else "對方"
            lines.append(f"{who}：{message.get('text', '')}")
        lines.append("")

    lines.append(f"對方最新一句：{fraudster_text}")
    lines.append("")

    if intent:
        lines.append(f"對方而家想引導你去：{intent}。")
    if probe:
        hint = PROBE_HINTS_ZH.get(str(probe.get("id")), "")
        if hint:
            lines.append(f"你可以自然咁追問：{hint}")
        goal = str(probe.get("goal_zh") or "")
        if goal:
            lines.append(f"目標係要取得：{goal}。")
    else:
        lines.append("你可以自然咁追問對方嘅聯絡方法、收款地址、連結或者個案編號。")

    lines.append("用一句地道香港廣東話回覆就好。")
    return "\n".join(lines)
