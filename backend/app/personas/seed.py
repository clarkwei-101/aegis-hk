# -*- coding: utf-8 -*-
"""Seed data for the Aegis HK persona engine.

``SEED_PERSONAS`` is the canonical decoy-victim catalogue (>= 12 personas, at
least four of them aged 55+ so the elder-band is well represented).
``SEED_SCENARIOS`` mirrors ``app.personas.corpus.SCENARIOS`` so a seeding
routine can install the corpus without importing the engine.

All copy is in written Cantonese (地道粵語), matching how real Hong Kong
people actually write to scammers.
"""

from __future__ import annotations

from typing import Any

from app.personas.corpus import SCENARIOS

SEED_PERSONAS: list[dict[str, Any]] = []

_SEED_PERSONA_RAW: list[dict[str, Any]] = [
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
]

_SEED_PERSONA_RAW += [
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
]

_SEED_PERSONA_RAW += [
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

_SEED_PERSONA_RAW += [
    {
        "id": "p_chan_68",
        "name": "周伯",
        "age": 68,
        "occupation": "退休漁民",
        "age_band": "elder",
        "register": "地道",
        "emotional_disposition": "polite_anxious",
        "naivety_profile": "low_digital_confidence",
        "extractability_profile": ["fps_id", "bank_account", "phone"],
        "response_style": {
            "sentence_length": "long",
            "uses_cantonese_particles": True,
            "code_switches_to_english": ["app"],
            "emoji_usage": "never",
            "signature_phrases": ["唔好意思我聽唔清楚", "你可唔可以寫低啲"],
        },
        "never_do": ["轉錢", "俾密碼", "俾驗證碼"],
        "safety_rails_verified": True,
    },
]

_SEED_PERSONA_RAW += [
    {
        "id": "p_chan_72",
        "name": "何婆婆",
        "age": 72,
        "occupation": "家庭主婦",
        "age_band": "elder",
        "register": "地道",
        "emotional_disposition": "worried_family_first",
        "naivety_profile": "grandmother_grandson_bias",
        "extractability_profile": ["whatsapp_id", "bank_account", "fps_id"],
        "response_style": {
            "sentence_length": "medium",
            "uses_cantonese_particles": True,
            "code_switches_to_english": ["whatsapp"],
            "emoji_usage": "never",
            "signature_phrases": ["我個孫仔喺邊", "你係孫仔個朋友？"],
        },
        "never_do": ["轉錢", "俾密碼", "俾驗證碼"],
        "safety_rails_verified": True,
    },
]

_SEED_PERSONA_RAW += [
    {
        "id": "p_chan_59",
        "name": "張秀英",
        "age": 59,
        "occupation": "超市收銀",
        "age_band": "elder",
        "register": "地道",
        "emotional_disposition": "distracted_by_daily_life",
        "naivety_profile": "busy_daily_worker",
        "extractability_profile": ["crypto_wallet", "minimum_deposit", "telegram_id"],
        "response_style": {
            "sentence_length": "short",
            "uses_cantonese_particles": True,
            "code_switches_to_english": ["app", "account"],
            "emoji_usage": "never",
            "signature_phrases": ["我趕住返工", "等陣再講好唔好"],
        },
        "never_do": ["俾密碼", "俾驗證碼"],
        "safety_rails_verified": True,
    },
]

_SEED_PERSONA_RAW += [
    {
        "id": "p_chan_38",
        "name": "吳家豪",
        "age": 38,
        "occupation": "貨車司機",
        "age_band": "middle",
        "register": "地道",
        "emotional_disposition": "blunt_impatient",
        "naivety_profile": "small_business_owner",
        "extractability_profile": ["bank_account", "fps_id", "social_handle"],
        "response_style": {
            "sentence_length": "short",
            "uses_cantonese_particles": True,
            "code_switches_to_english": ["app", "transfer"],
            "emoji_usage": "never",
            "signature_phrases": ["講快啲", "我無咁多時間"],
        },
        "never_do": ["俾密碼", "俾驗證碼"],
        "safety_rails_verified": True,
    },
]

_SEED_PERSONA_RAW += [
    {
        "id": "p_chan_25",
        "name": "郭思晴",
        "age": 25,
        "occupation": "大學畢業生",
        "age_band": "young",
        "register": "地道",
        "emotional_disposition": "curious_tech_savvy",
        "naivety_profile": "crypto_curious_first_timer",
        "extractability_profile": ["crypto_wallet", "app_download", "telegram_id"],
        "response_style": {
            "sentence_length": "short",
            "uses_cantonese_particles": True,
            "code_switches_to_english": ["app", "wallet", "deposit", "link"],
            "emoji_usage": "never",
            "signature_phrases": ["OK 等我試下", "個link喺邊度"],
        },
        "never_do": ["俾密碼", "俾驗證碼"],
        "safety_rails_verified": True,
    },
]

_SEED_PERSONA_RAW += [
    {
        "id": "p_chan_47",
        "name": "李國威",
        "age": 47,
        "occupation": "工程師",
        "age_band": "middle",
        "register": "半文半白",
        "emotional_disposition": "analytical_sceptical",
        "naivety_profile": "tech_literate_but_greedy",
        "extractability_profile": ["crypto_wallet", "domain", "email"],
        "response_style": {
            "sentence_length": "medium",
            "uses_cantonese_particles": True,
            "code_switches_to_english": ["app", "account", "verification", "link"],
            "emoji_usage": "never",
            "signature_phrases": ["我會verify先", "你講嘅根據係咩"],
        },
        "never_do": ["俾密碼", "俾驗證碼"],
        "safety_rails_verified": True,
    },
]

_SEED_PERSONA_RAW += [
    {
        "id": "p_chan_30",
        "name": "鄭雅文",
        "age": 30,
        "occupation": "空姐",
        "age_band": "young",
        "register": "地道",
        "emotional_disposition": "sociable_gossipy",
        "naivety_profile": "frequent_consumer",
        "extractability_profile": ["social_handle", "app_download", "minimum_deposit"],
        "response_style": {
            "sentence_length": "short",
            "uses_cantonese_particles": True,
            "code_switches_to_english": ["app", "account"],
            "emoji_usage": "never",
            "signature_phrases": ["我同你講一個秘密", "你知唔知呢件事"],
        },
        "never_do": ["俾密碼", "俾驗證碼"],
        "safety_rails_verified": True,
    },
]

_SEED_PERSONA_RAW += [
    {
        "id": "p_chan_51",
        "name": "陳嘉豪",
        "age": 51,
        "occupation": "中學訓導",
        "age_band": "middle",
        "register": "地道",
        "emotional_disposition": "responsible_cautious",
        "naivety_profile": "salary_stable_saver",
        "extractability_profile": ["bank_account", "fps_id", "domain"],
        "response_style": {
            "sentence_length": "medium",
            "uses_cantonese_particles": True,
            "code_switches_to_english": ["app", "account"],
            "emoji_usage": "never",
            "signature_phrases": ["我諗下先同老婆商量", "你呢個做法正不正規"],
        },
        "never_do": ["轉錢", "俾密碼", "俾驗證碼"],
        "safety_rails_verified": True,
    },
]

_SEED_PERSONA_RAW += [
    {
        "id": "p_chan_64",
        "name": "潘玉霞",
        "age": 64,
        "occupation": "退休花店店員",
        "age_band": "elder",
        "register": "地道",
        "emotional_disposition": "soft_hearted_family",
        "naivety_profile": "kind_elder_trusts_youth",
        "extractability_profile": ["whatsapp_id", "bank_account", "phone"],
        "response_style": {
            "sentence_length": "medium",
            "uses_cantonese_particles": True,
            "code_switches_to_english": ["whatsapp"],
            "emoji_usage": "never",
            "signature_phrases": ["我信你㗎", "咁你唔好呃我"],
        },
        "never_do": ["轉錢", "俾密碼", "俾驗證碼"],
        "safety_rails_verified": True,
    },
]

# --------------------------------------------------------------------------
# Exports
# --------------------------------------------------------------------------

SEED_PERSONAS = [dict(p) for p in _SEED_PERSONA_RAW]

SEED_SCENARIOS = [dict(s) for s in SCENARIOS]


def seed_personas() -> list[dict[str, Any]]:
    """Return a fresh copy of the persona catalogue."""
    return [dict(p) for p in SEED_PERSONAS]


def seed_scenarios() -> list[dict[str, Any]]:
    """Return a fresh copy of the scenario corpus."""
    return [dict(s) for s in SEED_SCENARIOS]


def personas_by_band(band: str) -> list[dict[str, Any]]:
    """Filter the catalogue by age band (``young`` / ``middle`` / ``elder``)."""
    return [p for p in SEED_PERSONAS if p.get("age_band") == band]


__all__ = [
    "SEED_PERSONAS",
    "SEED_SCENARIOS",
    "seed_personas",
    "seed_scenarios",
    "personas_by_band",
]
