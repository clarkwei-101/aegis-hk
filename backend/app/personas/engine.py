# -*- coding: utf-8 -*-
"""The Aegis HK persona engine.

A *persona* is a decoy victim: a synthetic Hong Kong resident who chats with
a scammer so the platform can observe the scammer's behaviour and extract
indicators of compromise (IOCs).  The engine owns

* the persona catalogue and the Cantonese scam-script corpus,
* prompt construction for the local LLM (Ollama),
* a deterministic Cantonese fallback used whenever the LLM is unavailable,
* probe selection — the next IOC the persona should try to coax out.

Design rules
------------
1. The persona never performs a real-world action.  It may *talk* about
   transferring money; it never discloses a real account number, an
   identity-document number, a password or a one-time password.
2. Everything the persona says is written Cantonese (地道粵語), because that
   is what a real Hong Kong victim would write.
3. ``deterministic_reply`` must always produce a usable answer: the demo
   depends on it when Ollama is down.
"""

from __future__ import annotations

import hashlib
import random
from typing import Any, Iterable

from app.personas.prompts import (
    PROBE_HINTS_ZH,
    build_system_prompt,
    build_user_prompt,
)
from app.personas.replies import (
    GENERIC,
    REPLY_BANK,
    pick_line,
    signature_phrase,
)
from app.personas.corpus import SCENARIOS, TYPOLOGIES, get_scenario, list_scenarios
from app.personas.extractors import EXTRACTORS
from app.personas.safety import SAFE_REFUSAL_ZH, KillSwitch, SafetyGuard
from app.personas.schemas import Persona
from app.personas.seed import SEED_PERSONAS

__all__ = ["PersonaEngine", "Persona"]
class PersonaEngine:
    """Owns the persona catalogue, the scenario corpus and the reply logic.

    The engine is deterministic by default: given the same persona, scenario
    and intent it produces the same reply, so a demo can be replayed.  Pass
    ``seed`` to vary the variation chosen inside a scenario.
    """

    def __init__(
        self,
        personas: Iterable[dict[str, Any]] | None = None,
        scenarios: Iterable[dict[str, Any]] | None = None,
        guard: SafetyGuard | None = None,
        kill_switch: KillSwitch | None = None,
        seed: int | None = 20261202,
    ) -> None:
        self._personas: list[dict[str, Any]] = [
            dict(p) for p in (personas if personas is not None else SEED_PERSONAS)
        ]
        self._scenarios: list[dict[str, Any]] = [
            dict(s) for s in (scenarios if scenarios is not None else SCENARIOS)
        ]
        self._by_id: dict[str, dict[str, Any]] = {p["id"]: p for p in self._personas}
        self._guard = guard if guard is not None else SafetyGuard()
        self._kill_switch = kill_switch if kill_switch is not None else KillSwitch()
        self._rng = random.Random(seed)
        self._extractors = {e.id: e for e in EXTRACTORS}

    # -- catalogue -------------------------------------------------------

    def list_personas(self) -> list[dict[str, Any]]:
        """Every persona in the catalogue, as plain dicts."""
        return [dict(p) for p in self._personas]

    def get_persona(self, persona_id: str) -> dict[str, Any] | None:
        """One persona by id, or ``None`` when it is unknown."""
        persona = self._by_id.get(persona_id)
        return dict(persona) if persona is not None else None

    def list_scenarios(self, typology: str | None = None) -> list[dict[str, Any]]:
        """Every scenario, optionally filtered by typology."""
        if typology is None:
            return [dict(s) for s in self._scenarios]
        return [dict(s) for s in self._scenarios if s.get("typology") == typology]

    def get_scenario(self, scenario_id: str) -> dict[str, Any] | None:
        """One scenario by id."""
        scenario = get_scenario(scenario_id)
        return dict(scenario) if scenario is not None else None

    # -- selection -------------------------------------------------------

    def pick_persona(self, band: str | None = None, seed: int | None = None) -> dict[str, Any]:
        """Pick a persona, optionally restricted to one age band.

        The demo persona ``p_chan_32`` is returned first so a fresh session
        always starts on the highest-quality persona.
        """
        pool = [
            p
            for p in self._personas
            if band is None or p.get("age_band") == band
        ] or list(self._personas)
        if not pool:
            raise ValueError("no personas available")
        if band is None and pool[0].get("id") == "p_chan_32":
            return dict(pool[0])
        rng = random.Random(seed) if seed is not None else self._rng
        return dict(rng.choice(pool))

    def pick_scenario(
        self,
        typology: str | None = None,
        seed: int | None = None,
    ) -> dict[str, Any]:
        """Pick a scam scenario, optionally restricted to one typology."""
        pool = list_scenarios(typology) if typology else list(self._scenarios)
        if not pool:
            pool = list(self._scenarios)
        if not pool:
            raise ValueError("no scenarios available")
        rng = random.Random(seed) if seed is not None else self._rng
        return dict(rng.choice(pool))

    def select_probe(
        self,
        persona: dict[str, Any],
        scenario: dict[str, Any],
        intent: str | None = None,
    ) -> dict[str, Any] | None:
        """Choose the next IOC probe for a persona/scenario pair.

        Returns the extractor spec for the probe the persona should steer
        towards next, or ``None`` when the persona has no reachable probe
        for this scenario.  The persona's own ``extractability_profile``
        wins; otherwise the scenario's escalation tree decides.
        """
        tree = scenario.get("escalation_tree") or {}
        node = None
        if intent and intent in tree:
            node = tree[intent]
        else:
            for candidate in tree.values():
                node = candidate
                break
        if node is None:
            return None

        wanted = list(node.get("extract") or [])
        if not wanted:
            return None

        profile = [str(x) for x in (persona.get("extractability_profile") or [])]
        for extractor_id in wanted:
            if extractor_id in profile:
                spec = self._extractors.get(extractor_id)
                if spec is not None:
                    return spec.as_spec()
        spec = self._extractors.get(wanted[0])
        return spec.as_spec() if spec is not None else None

    # -- prompt ----------------------------------------------------------

    def build_prompt(
        self,
        persona: dict[str, Any],
        scenario: dict[str, Any] | None = None,
        history: list[dict[str, Any]] | None = None,
        fraudster_text: str = "",
        intent: str | None = None,
        probe: dict[str, Any] | None = None,
    ) -> tuple[str, str]:
        """Build the ``(system, user)`` prompt pair for the local LLM."""
        system = self._system_prompt(persona, scenario)
        user = self._user_prompt(persona, scenario, history, fraudster_text, intent, probe)
        return system, user

    # -- deterministic fallback ------------------------------------------

    def deterministic_reply(
        self,
        persona: dict[str, Any],
        scenario: dict[str, Any] | None = None,
        intent: str | None = None,
        probe: str | None = None,
        turn: int = 0,
    ) -> str:
        """Produce a usable Cantonese reply without any LLM.

        The scenario's own escalation tree is preferred, because its
        ``persona_reply`` is the scripted line for that turn.  When the
        intent is unknown the reply bank is used instead.  The result is
        always passed through the safety rails before it is returned.
        """
        if self._kill_switch.is_killed():
            return f"{persona.get('name', '我')}：唔好意思，我而家唔方便講。"

        key = str(intent) if intent else ""
        tree = (scenario or {}).get("escalation_tree") or {}

        line = ""
        node = tree.get(key) if key else None
        if node is not None:
            # The scenario scripted this exact turn — use its line.
            line = str(node.get("persona_reply") or "")
        if not line:
            # No scripted line for this intent: fall back to the reply bank,
            # which is keyed by the *fraudster's* intent.
            line = pick_line(key, turn)
        if not line:
            node = next(iter(tree.values()), None)
            if node is not None:
                line = str(node.get("persona_reply") or "")
        if not line:
            line = pick_line(None, turn)

        probe_hint = ""
        if probe:
            probe_hint = PROBE_HINTS_ZH.get(str(probe), "")
        if probe_hint and turn % 2 == 1:
            line = f"{line}{probe_hint}"

        return self._safe(persona, line)

    def _safe(self, persona: dict[str, Any], text: str) -> str:
        """Run the outbound rails; fall back to a neutral line if blocked."""
        allowed, _reason, sanitized = self._guard.check_outbound(text)
        if allowed:
            return text.strip()
        name = str(persona.get("name") or "我")
        return f"{name}：{sanitized or SAFE_REFUSAL_ZH}"

    # -- internal prompt helpers -----------------------------------------

    def _system_prompt(
        self,
        persona: dict[str, Any],
        scenario: dict[str, Any] | None = None,
    ) -> str:
        """Build the system prompt (delegates to the prompt module)."""
        return build_system_prompt(persona, scenario)

    def _user_prompt(
        self,
        persona: dict[str, Any],
        scenario: dict[str, Any] | None = None,
        history: list[dict[str, Any]] | None = None,
        fraudster_text: str = "",
        intent: str | None = None,
        probe: dict[str, Any] | None = None,
    ) -> str:
        """Build the user-turn prompt (delegates to the prompt module)."""
        return build_user_prompt(persona, scenario, history, fraudster_text, intent, probe)
