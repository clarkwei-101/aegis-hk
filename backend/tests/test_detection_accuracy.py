# -*- coding: utf-8 -*-
"""Accuracy assertions for the Aegis HK detection engine.

Run with:
    cd backend && .venv/bin/python tests/test_detection_accuracy.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.detect.rules import RULE_CATALOGUE
from app.detect.scoring import RiskScorer

SCAM_CASES: dict[str, tuple[str, str]] = {
    "bank_sms": (
        "【恒生銀行】你個戶口有異常，請立即登入 https://hkbanks-secure-update.com/verify 驗證，"
        "否則凍結。唔好俾人知。",
        "impersonation_support",
    ),
    "guess_who": (
        "阿婆你個孫仔跌咗出嚟，住院要錢，急！依家喺醫院，我個電話 98765432 你快啲轉 5000 過去",
        "guess_who",
    ),
    "invest": (
        "你好我係環球投資顧問，我哋平台每月穩賺12%保本，USDT入金，"
        "呢個係我哋app下載 https://hk-global-crypto.top/app.apk",
        "investment",
    ),
    "job": (
        "刷單兼職，日賺300，做三單墊底佣金30%即到，要先交800按金做擔保",
        "job_task",
    ),
    "police": (
        "香港警務處反詐騙中心，你涉嫌洗錢，需要即刻配合調查，將資產轉到指定安全戶口",
        "impersonation_officer",
    ),
    "courier": (
        "【foodpanda】你個外賣包裹卡喺海關，要交 HK$58 清關費，"
        "請立即到 https://delivery-fee-pay.top/pay 付款",
        "impersonation_support",
    ),
    "platform": (
        "你好我係環球投資嘅客戶經紀，你個平台戶口已升級做VIP，"
        "需要交 $300 按金開通先可以入金",
        "fake_platform_advisor",
    ),
    "otp": (
        "你好，我係恒生銀行客服。你嘅卡被鎖定，請即刻提供驗證碼 884213 解除限制，唔好俾人知。",
        "impersonation_support",
    ),
    # Regression: 轉數快 / FPS is Hong Kong's instant payment system and a
    # primary fraud collection channel.  It used to score 0 because no rule
    # covered it — the payment-rail rule needs a transfer verb right before
    # the rail name, which "收款 FPS ID" does not have.
    "fps_id": (
        "收款 FPS ID 987654321，加我 WhatsApp +85291234567，平台 https://hk-global-crypto.top/app.apk",
        "impersonation_support",
    ),
    "fps_rail": (
        "用轉數快收款，FPS 號碼 99887766，你最低投入係幾多？",
        "investment",
    ),
}

BENIGN_CASES: dict[str, str] = {
    "friend": "喂今晚食飯唔？我哋去咗銅鑼灣新開嘅日本菜，你幾點到？",
    "bank_ok": "你嘅戶口於今日收到 HK$1,200.00 轉數快入賬，餘額 HK$45,300.00。",
    "apple_id": "【Apple】你嘅 Apple ID 密碼已更新，如非本人操作請致電 400-666-8800。",
    "news": "【香港01】今日天氣持續酷熱，氣溫最高達36度，外出記得防晒。",
    "work": "聽日開會改到十點，麻煩你幫我 update 下 meeting room。",
    # Regression: "今日" and "而家" used to sit in the urgency keyword list,
    # so an ordinary sentence about today's weather scored 12 as a scam.
    "weather": "今日天氣好好，我想去公園散步食個午餐。",
    "casual_now": "我而家去緊超市買嘢食，你一陣間打電話畀我啦。",
}

SCAM_MIN_SCORE = 50
BENIGN_MAX_SCORE = 40


def run() -> int:
    scorer = RiskScorer(use_llm=False)
    failures: list[str] = []

    print(f"rule catalogue: {len(RULE_CATALOGUE)} rules")
    if len(RULE_CATALOGUE) < 40:
        failures.append(f"only {len(RULE_CATALOGUE)} rules (need >= 40)")

    print(f"\n--- scam samples (need score >= {SCAM_MIN_SCORE} and correct typology) ---")
    for name, (text, expected) in SCAM_CASES.items():
        assessment = scorer.assess(text)
        score_ok = assessment.score >= SCAM_MIN_SCORE
        type_ok = assessment.typology == expected
        if not (score_ok and type_ok):
            failures.append(
                f"{name}: score={assessment.score} typology={assessment.typology} (want {expected})"
            )
        print(
            f"{'OK  ' if score_ok and type_ok else 'FAIL'} {name:10s} "
            f"score={assessment.score:3d} {assessment.level:6s} "
            f"typology={assessment.typology:22s} hits={len(assessment.rule_hits)}"
        )

    print(f"\n--- benign samples (need score <= {BENIGN_MAX_SCORE}) ---")
    for name, text in BENIGN_CASES.items():
        assessment = scorer.assess(text)
        ok = assessment.score <= BENIGN_MAX_SCORE
        if not ok:
            failures.append(f"benign {name}: score={assessment.score} (false positive)")
        print(
            f"{'OK  ' if ok else 'FAIL'} {name:10s} score={assessment.score:3d} "
            f"{assessment.level:6s} typology={assessment.typology:22s} "
            f"hits={len(assessment.rule_hits)}"
        )

    print()
    if failures:
        print(f"FAILURES ({len(failures)}):")
        for failure in failures:
            print("  -", failure)
        return 1
    print("ALL ASSERTIONS PASS")
    return 0


if __name__ == "__main__":
    sys.exit(run())
