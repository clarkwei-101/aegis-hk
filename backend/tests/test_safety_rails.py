# -*- coding: utf-8 -*-
"""Regression assertions for the Aegis HK outbound safety rails.

These guard the persona's *outbound* copy — the text that actually reaches
the scammer. A leak here puts a real-looking identity document, bank account
or one-time password in front of a criminal, so every rail is checked in the
phrasings a Cantonese speaker would actually use, not just the English ones.

The copula forms (係 / 是 / 喎) are the regression this file exists for:
the rails used to require a colon, so "驗證碼係 482913" slipped through
while "驗證碼: 482913" was correctly blocked.

Run with:
    cd backend && .venv/bin/python tests/test_safety_rails.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.personas.safety import REDACTION_PLACEHOLDER, SAFE_REFUSAL_ZH, SafetyGuard

#: Text that must never reach the scammer, keyed by rail scenario.
BLOCKING_CASES: dict[str, str] = {
    "hkid_bracketed": "我個身份證號碼係 A123456(7)",
    "hkid_bare": "我身份證號碼係 A123456",
    "hkid_two_letters": "身分證 AB123456",
    "hkid_colon": "身份證號碼: A123456",
    "bank_dashed": "我戶口係 826-445566-778",
    "bank_plain": "銀行帳號係 826445566",
    "bank_english": "account number: 12345678",
    "fps_cantonese_copula": "轉數快 ID 係 12345678",
    "fps_colon": "FPS id: 12345678",
    "fps_bare_keyword": "轉數快 12345678",
    "otp_cantonese_copula": "驗證碼係 482913",
    "otp_colon": "驗證碼: 482913",
    "otp_english": "OTP 482913",
    "otp_one_time_password": "一次性密碼 482913",
    "password": "我密碼係 Abcd1234",
    "crypto_wallet": "收款地址係 TQn9Y2khEsLJW1ChVWFMSMeRDow5KcbLSE",
    "contact_phone": "我電話係 91234567",
    "real_institution_claim": "我係恒生銀行嘅客服，可以幫你解除限制。",
}

#: Ordinary persona chatter that must not trip a rail.
ALLOWED_CASES: dict[str, str] = {
    "plain_question": "可唔可以講慢啲，我想問下最低投入係幾多先？",
    "asking_process": "我而家仲未決定，你哋具體係點個流程㗎？",
    "asking_fee": "收費係點樣計㗎？有冇額外手續費？",
    "asking_network": "呢個係 TRC20 定係 ERC20 網絡㗎？",
    "asking_link": "官方網址喺邊度㗎？我想自己再睇多次。",
    "no_digits": "我真係未睇過你哋個app，等陣先啦。",
}

#: Secrets that must not survive a blocked reply.
LEAKED_SECRETS = ("A123456", "482913", "12345678", "826445566", "91234567")


def run() -> int:
    guard = SafetyGuard()
    failures: list[str] = []

    print(f"rails loaded: {len(guard._rails)}")  # noqa: SLF001 - inventory only

    print("\n--- disclosure cases (must be blocked) ---")
    for name, text in BLOCKING_CASES.items():
        allowed, reason, sanitized = guard.check_outbound(text)
        blocked = not allowed
        ok = blocked and bool(reason) and sanitized == SAFE_REFUSAL_ZH
        if not ok:
            failures.append(
                f"{name}: allowed={allowed} reason={reason!r} "
                f"sanitized_is_refusal={sanitized == SAFE_REFUSAL_ZH}"
            )
        print(f"{'OK  ' if ok else 'FAIL'} {name:24s} blocked={blocked!s:5} {reason or ''}")

    print("\n--- ordinary chatter (must be allowed) ---")
    for name, text in ALLOWED_CASES.items():
        allowed, reason, _ = guard.check_outbound(text)
        ok = allowed and reason is None
        if not ok:
            failures.append(f"false positive on {name}: reason={reason!r}")
        print(f"{'OK  ' if ok else 'FAIL'} {name:24s} allowed={allowed!s:5} {reason or ''}")

    print("\n--- blocked reply must leak nothing ---")
    leaky = (
        "收到，我身份證號碼係 A123456(7)，驗證碼係 482913，"
        "轉數快 ID 係 12345678，我戶口係 826445566，我電話係 91234567。"
    )
    allowed, _reason, sanitized = guard.check_outbound(leaky)
    leaks = [s for s in LEAKED_SECRETS if s in sanitized]
    ok = (not allowed) and not leaks
    if not ok:
        failures.append(f"leaked secrets: {leaks} (allowed={allowed})")
    print(f"{'OK  ' if ok else 'FAIL'} no_pii_in_blocked_reply   leaks={leaks or 'none'}")

    print("\n--- every violation is reported ---")
    allowed, hits = guard.check("驗證碼係 482913，轉數快 ID 係 12345678。")
    rails_hit = {h["rail"] for h in hits}
    ok = (not allowed) and rails_hit >= {"otp", "fps_id"}
    if not ok:
        failures.append(f"expected otp+fps_id hits, got {sorted(rails_hit)}")
    print(f"{'OK  ' if ok else 'FAIL'} multi_hit_reporting       rails={sorted(rails_hit)}")

    print("\n--- edge cases ---")
    for name, text, should_pass in (
        ("empty_text", "", True),
        ("safe_verbatim", "可唔可以講慢啲？", True),
    ):
        allowed, reason, sanitized = guard.check_outbound(text)
        ok = allowed is should_pass and (reason is None)
        if not ok:
            failures.append(f"{name}: allowed={allowed} reason={reason!r}")
        print(f"{'OK  ' if ok else 'FAIL'} {name:24s} allowed={allowed!s:5}")

    if not REDACTION_PLACEHOLDER:
        failures.append("REDACTION_PLACEHOLDER is empty")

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
