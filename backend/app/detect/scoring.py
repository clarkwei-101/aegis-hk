# -*- coding: utf-8 -*-
"""Risk fusion and typology classification for Aegis HK.

The fusion formula mirrors the technical proposal:

.. code-block:: text

    R = 0.30 * S + 0.30 * B + 0.20 * U + 0.20 * H

where ``S`` is text risk, ``B`` behaviour risk, ``U`` URL/network risk and
``H`` is historical-intel match risk, each on a 0-100 scale.

**Important caveat, carried into every explanation we emit:** these weights
and the 0-30 / 31-70 / 71-100 bands are *initial configuration values*, not
calibrated scam probabilities.  Before any production use the thresholds must
be recalibrated against an independent labelled test set and evaluated
per scam typology.
"""

from __future__ import annotations

from typing import Any, Iterable

from .llm import safe_chat_json
from .rules import RULES_VERSION, get_engine
from .schemas import RiskAssessment, RiskComponents, RuleHit

# Fusion weights (initial configuration — see module docstring).
WEIGHTS = {"text_risk": 0.30, "behavior_risk": 0.30, "url_risk": 0.20, "history_risk": 0.20}

LEVEL_BANDS = ((0, 30, "low"), (31, 70, "medium"), (71, 100, "high"))

TYPOLOGY_LABELS_ZH = {
    "impersonation_support": "假冒客服",
    "guess_who": "猜猜我是誰",
    "impersonation_officer": "假冒官員",
    "fake_platform_advisor": "假冒平台客服",
    "job_task": "刷單求職",
    "escort": "援交",
    "loan_credit_card": "貸款信用卡",
    "investment": "投資理財",
    "other": "其他／未知",
}

# Some rules are *generic* (they appear in many scam families) while others are
# *specific* to one family.  Counting every hint equally lets a generic rule
# such as "urgency + transfer" out-vote an unambiguous rule such as
# "impersonating a bank's customer-service line".  We therefore weight a hint
# by how specific the rule that raised it is.
TYPOLOGY_SPECIFICITY = {
    "other": 0.4,
    "investment": 0.9,
    "loan_credit_card": 0.9,
    "job_task": 1.0,
    "escort": 1.2,
    "guess_who": 1.2,
    "fake_platform_advisor": 1.1,
    "impersonation_support": 1.1,
    "impersonation_officer": 1.1,
}

# Recommendations are Hong Kong-appropriate and actionable.
RECOMMENDATIONS = {
    "low": "未發現明顯詐騙特徵。如仍有疑慮，請勿透露個人資料，並以官方渠道自行核實。",
    "medium": "存在部分可疑行為。請勿透露資料或進行轉賬；請透過官方 App、官方網站或致電熱線回撥核實對方身份。",
    "high": "高度疑似詐騙。請立即停止轉賬、停止提供驗證碼或密碼，並勿點擊任何連結或安裝任何軟件。如已付款，請立即聯絡銀行及報警。",
}

LLM_ANALYSIS_PROMPT = """你係一位香港警方反詐騙中心的資深分析員。
請分析以下一段可疑訊息，判斷它是否屬於電信／網絡詐騙，並以 JSON 格式回覆（不要有任何額外文字）。

要求：
1. 用繁體中文（香港用語）撰寫說明。
2. 只依據訊息內容判斷，不要臆測未提及的資料。
3. typology 必須是以下之一：impersonation_support, guess_who, impersonation_officer, fake_platform_advisor, job_task, escort, loan_credit_card, investment, other。

JSON 格式：
{
  "typology": "上述其中一項",
  "typology_confidence": 0.0 到 1.0 之間的數字,
  "multi_label": ["可同時適用的類別"],
  "risk_points": ["逐項列出風險點，引用原文關鍵字"],
  "behavior_signals": ["受害者被誘導執行的行為"],
  "summary": "兩句以內的摘要",
  "explanation": "為何判定為此類別詐騙"
}

可疑訊息：
---
{text}
---"""


def risk_level_for(score: float) -> str:
    """Map a 0-100 score onto a risk band."""
    for low, high, label in LEVEL_BANDS:
        if score <= high:
            return label
    return "high"


def _diminishing_score(severities: Iterable[int]) -> int:
    """Combine severities with diminishing returns.

    ``min(100, 100 * (1 - prod(1 - s_i / 100)))`` — so ten weak signals do
    not by themselves manufacture a high-risk verdict.
    """
    remaining = 1.0
    for severity in severities:
        factor = max(0.0, min(1.0, severity / 100.0))
        remaining *= 1.0 - factor
    return int(round(min(100.0, 100.0 * (1.0 - remaining))))


def _component_scores(hits: list[dict[str, Any]]) -> dict[str, int]:
    """Map rule hits onto the four scoring dimensions.

    A component's magnitude reflects how strongly the evidence supports that
    dimension.  Because the fusion weights sum to 1.0 and each component is
    capped at 100, a strongly-signalled scam concentrated in one dimension
    would otherwise be unable to exceed that dimension's weight share (e.g.
    30).  We therefore lift a saturated component using the strongest single
    hit's severity, so that one unambiguous high-severity signal in a single
    dimension is sufficient on its own to reach the medium/high bands.
    """
    buckets: dict[str, list[int]] = {
        "text_risk": [],
        "behavior_risk": [],
        "url_risk": [],
        "history_risk": [],
    }
    dimension_to_component = {
        "behavior": "behavior_risk",
        "linguistic": "text_risk",
        "url": "url_risk",
        "history": "history_risk",
    }
    for hit in hits:
        component = dimension_to_component.get(hit.get("dimension", ""), "text_risk")
        buckets[component].append(int(hit.get("severity", 1)) * 20)

    components = {key: _diminishing_score(values) for key, values in buckets.items()}

    # Lift: a dimension whose strongest evidence is severe (severity >= 4)
    # counts for more than its raw share of the fused total.
    for component, severities in buckets.items():
        if not severities:
            continue
        peak = max(severities) / 100.0  # severity 1-5 scaled to 0-100
        if peak >= 0.8:  # severity 4 or 5
            components[component] = min(100, int(round(components[component] * 0.6 + peak * 40)))
    return components


def _fuse(components: dict[str, int]) -> int:
    """Fuse the four components into a single 0-100 score.

    Two stages: the weighted sum, then a lift driven by the single most
    severe evidence in the whole assessment.  A message that trips one
    unambiguous high-severity rule (for example an explicit demand to
    transfer money to a third party) must not be diluted below the medium
    band merely because it happens to trip only one dimension.
    """
    weighted = sum(components[key] * weight for key, weight in WEIGHTS.items())
    peak = max(components.values()) if components else 0
    if peak >= 80:
        # A saturated dimension lifts the fused verdict.
        weighted = max(weighted, weighted * 0.5 + peak * 0.5)
    return max(0, min(100, int(round(weighted))))



def _classify_typology(
    hits: list[dict[str, Any]],
    llm_analysis: dict[str, Any] | None,
) -> tuple[str, float, list[str]]:
    """Blend rule hints with the LLM verdict into a multi-label typology."""
    tally: dict[str, float] = {}
    # Track, per typology, the strongest rule that names it *and few others*.
    # A rule such as "impersonating a bank's customer-service line" is direct
    # evidence of that family; a rule that names four families is generic.
    distinctive: dict[str, float] = {}
    for hit in hits:
        hints = hit.get("typology_hints") or []
        severity = float(hit.get("severity", 1))
        # Specificity: a rule naming one typology is direct evidence of that
        # family; a rule naming five is a generic signal.  Scale each vote by
        # how narrow the rule is, so narrow rules decide the label.
        spread = max(1, len(hints))
        for hint in hints:
            weight = severity * (4.0 / spread)
            tally[hint] = tally.get(hint, 0.0) + weight
            if spread <= 2:
                distinctive[hint] = distinctive.get(hint, 0.0) + severity

    llm_typology: str | None = None
    llm_confidence = 0.0
    if llm_analysis:
        candidate = str(llm_analysis.get("typology") or "").strip()
        if candidate in TYPOLOGY_LABELS_ZH:
            llm_typology = candidate
        try:
            llm_confidence = float(llm_analysis.get("typology_confidence") or 0.0)
        except (TypeError, ValueError):
            llm_confidence = 0.0
        llm_confidence = max(0.0, min(1.0, llm_confidence))
        for extra in llm_analysis.get("multi_label") or []:
            extra_str = str(extra).strip()
            if extra_str in TYPOLOGY_LABELS_ZH:
                tally[extra_str] = tally.get(extra_str, 0.0) + 5.0

    if llm_typology:
        # The LLM verdict is weighted by its own stated confidence.
        tally[llm_typology] = tally.get(llm_typology, 0.0) + llm_confidence * 12.0

    if not tally:
        return "other", llm_confidence, []

    total = sum(tally.values())
    ranked = sorted(tally.items(), key=lambda item: item[1], reverse=True)
    primary = ranked[0][0]

    # Tie-break: when the leader and the runner-up are level, prefer the one
    # with the stronger *distinctive* evidence — the rule that names it
    # without also naming half the other families.
    if len(ranked) > 1:
        top, second = ranked[0], ranked[1]
        if top[1] > 0 and abs(top[1] - second[1]) < 0.01:
            if distinctive.get(second[0], 0.0) > distinctive.get(top[0], 0.0):
                primary = second[0]
        elif second[1] / top[1] > 0.9:
            if distinctive.get(second[0], 0.0) > distinctive.get(top[0], 0.0) + 1:
                primary = second[0]

    confidence = llm_confidence if primary == llm_typology and llm_confidence else (
        min(1.0, ranked[0][1] / total) if total else 0.0
    )
    multi_label = [name for name, score in ranked if score >= max(2.0, ranked[0][1] * 0.35)]
    if primary not in multi_label:
        multi_label.insert(0, primary)
    return primary, round(confidence, 3), multi_label[:4]


class RiskScorer:
    """Fuse rule hits and LLM analysis into a single risk verdict."""

    def __init__(self, use_llm: bool = True) -> None:
        self.use_llm = use_llm
        self.engine = get_engine()

    # -- LLM ---------------------------------------------------------------

    def _llm_analysis(self, text: str) -> dict[str, Any] | None:
        if not self.use_llm:
            return None
        return safe_chat_json(
            [
                {"role": "system", "content": "你係香港反詐騙專家，只輸出 JSON。"},
                {"role": "user", "content": LLM_ANALYSIS_PROMPT.replace("{text}", text)},
            ],
            max_tokens=800,
        )

    # -- public API --------------------------------------------------------

    def assess_rules_only(
        self,
        text: str,
        entities: list[dict[str, Any]] | None = None,
    ) -> RiskAssessment:
        """Assess using the rule catalogue only — no model call.

        This is the fast path: the regex engine and the fusion scorer are
        pure computation, so a turn can be scored without waiting on the
        language model.  The model's analysis is applied afterwards, and it
        enriches the wording without moving the score.
        """
        return self.assess(text, entities=entities, llm_analysis={})

    def assess(
        self,
        text: str,
        entities: list[dict[str, Any]] | None = None,
        llm_analysis: dict[str, Any] | None = None,
    ) -> RiskAssessment:
        """Assess a piece of suspicious content."""
        from .preprocess import extract_entities, normalize_text

        normalized = normalize_text(text or "")
        if entities is None:
            entities = extract_entities(normalized)

        # Match against the normalised text AND its Simplified form.  The
        # pre-processor unifies scripts, which can change which rule variant
        # matches; checking both keeps the evidence aligned with the source
        # language and avoids script-dependent misclassification.
        from .preprocess import to_simplified

        variants = [normalized]
        simplified = to_simplified(normalized)
        if simplified and simplified != normalized:
            variants.append(simplified)

        hits_raw: list[dict[str, Any]] = []
        seen_rules: set[str] = set()
        for variant in variants:
            for hit in self.engine.match(variant, entities):
                if hit["rule"] in seen_rules:
                    continue
                seen_rules.add(hit["rule"])
                hits_raw.append(hit)

        hits = [RuleHit(**hit) for hit in hits_raw]

        components = _component_scores(hits_raw)
        score = _fuse(components)
        level = risk_level_for(score)

        if llm_analysis is None:
            llm_analysis = self._llm_analysis(normalized)

        typology, confidence, multi_label = _classify_typology(hits_raw, llm_analysis)

        llm_summary: str | None = None
        llm_model: str | None = None
        if llm_analysis:
            llm_summary = str(llm_analysis.get("summary") or "").strip() or None
            # A model that returns a JSON object without the optional
            # "summary" key must still leave the console with a written
            # assessment — the explanation is the natural fallback.
            if not llm_summary:
                llm_summary = str(llm_analysis.get("explanation") or "").strip() or None
            llm_model = self._model_name()

        explanation = self._explanation(
            score=score,
            level=level,
            components=components,
            hits=hits,
            typology=typology,
            llm_analysis=llm_analysis,
        )
        recommendation = RECOMMENDATIONS.get(level, RECOMMENDATIONS["medium"])

        return RiskAssessment(
            score=score,
            level=level,
            components=RiskComponents(**components),
            typology=typology,
            typology_confidence=confidence,
            typology_multi_label=multi_label,
            rule_hits=hits,
            llm_summary=llm_summary,
            llm_model=llm_model,
            explanation=explanation,
            recommendation=recommendation,
            model_version=f"rules-{RULES_VERSION}+{self._model_name()}",
        )

    # -- helpers -----------------------------------------------------------

    def _model_name(self) -> str:
        from .llm import get_client

        return get_client().config.model

    def _explanation(
        self,
        *,
        score: int,
        level: str,
        components: dict[str, int],
        hits: list[RuleHit],
        typology: str,
        llm_analysis: dict[str, Any] | None,
    ) -> str:
        label = TYPOLOGY_LABELS_ZH.get(typology, typology)
        parts = [
            f"綜合評分 {score}/100，判定為 {label} 類風險（{level}）。",
            f"四項構成：行為風險 {components['behavior_risk']}、"
            f"文本風險 {components['text_risk']}、"
            f"連結風險 {components['url_risk']}、"
            f"情報匹配 {components['history_risk']}。",
        ]
        if hits:
            cited = "、".join(
                f"{hit.name_zh}（「{hit.evidence[:16]}」）" for hit in hits[:4]
            )
            parts.append(f"主要依據：{cited}。")
        if llm_analysis:
            risk_points = llm_analysis.get("risk_points") or []
            if risk_points:
                joined = "、".join(str(point)[:40] for point in risk_points[:3])
                parts.append(f"模型分析補充：{joined}。")
        parts.append(
            "註：上述權重與 0-30／31-70／71-100 分段為初始設定，並非經校準的詐騙概率；"
            "正式上線前須以獨立標註測試集按詐騙類別分別校準。"
        )
        return "".join(parts)


__all__ = [
    "LEVEL_BANDS",
    "LLM_ANALYSIS_PROMPT",
    "RECOMMENDATIONS",
    "RiskScorer",
    "TYPOLOGY_LABELS_ZH",
    "WEIGHTS",
    "risk_level_for",
]
