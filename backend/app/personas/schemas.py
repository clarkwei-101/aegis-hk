# -*- coding: utf-8 -*-
"""Pydantic v2 schemas for the Aegis HK persona engine."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

PersonaAgeBand = Literal["young", "middle", "elder"]

AGE_BANDS: tuple[str, ...] = ("young", "middle", "elder")


class ResponseStyle(BaseModel):
    """How a persona writes: sentence length, code-switching, catchphrases."""

    model_config = ConfigDict(extra="allow")

    sentence_length: str = "short"
    uses_cantonese_particles: bool = True
    code_switches_to_english: list[str] = Field(default_factory=list)
    emoji_usage: str = "never"
    signature_phrases: list[str] = Field(default_factory=list)


class Persona(BaseModel):
    """A decoy victim persona.

    The contract's persona shape, validated.  ``never_do`` and
    ``safety_rails_verified`` are the safety-relevant fields: the engine
    refuses to emit a reply that violates them.
    """

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    id: str
    name: str
    age: int = Field(ge=18, le=99)
    occupation: str
    age_band: PersonaAgeBand = "young"
    #: The contract field name is ``register``; the Python attribute is
    #: renamed because ``register`` shadows a ``BaseModel`` method.
    register_style: str = Field(default="地道", alias="register", serialization_alias="register")
    emotional_disposition: str = "hesitant_but_interested"
    naivety_profile: str = "cautious_first_time_investor"
    extractability_profile: list[str] = Field(default_factory=list)
    response_style: ResponseStyle = Field(default_factory=ResponseStyle)
    never_do: list[str] = Field(default_factory=list)
    safety_rails_verified: bool = True
