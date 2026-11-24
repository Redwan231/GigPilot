"""Current-user profile schemas (P2-1, derives US-A3, 05_Schema §3.2).

`PATCH /me/profile` upserts the profile and, once every required field is
present, flips `users.profile_complete` to true (02_AppFlow §4.4). Any accepted
change bumps `profile_version` so cached scores are invalidated (05_Schema §3.2).
"""

import datetime
import uuid
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

_EXPERIENCE_LEVELS = {"junior", "mid", "senior"}
_TONES = {"formal", "friendly", "direct"}
_LENGTHS = {"short", "medium", "long"}
_MIN_SKILLS = 3


class ProfilePublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    display_name: str
    primary_category: str
    skills: list[str]
    experience_level: str
    hourly_rate: Decimal | None
    bio: str | None
    style_tone: str | None
    style_length: str | None
    style_greeting: str | None
    profile_version: int


class MeResponse(BaseModel):
    id: uuid.UUID
    email: str
    profile_complete: bool
    profile: ProfilePublic | None


class CreditsResponse(BaseModel):
    tier: str
    drafts_quota: int
    drafts_used: int
    drafts_remaining: int
    period_end: datetime.date | None


class StatsResponse(BaseModel):
    total_proposals: int
    by_outcome: dict
    outcome_marked: int
    win_rate: float
    avg_won_score: float | None
    avg_lost_score: float | None
    # Proposals created per day, ascending: [{date: "YYYY-MM-DD", count: int}].
    sent_over_time: list[dict] = []


class ProfilePatch(BaseModel):
    """Partial profile update. All fields optional so the onboarding wizard can
    PATCH incrementally; unknown fields are rejected."""

    model_config = ConfigDict(extra="forbid")

    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    primary_category: str | None = Field(default=None, min_length=1, max_length=120)
    skills: list[str] | None = Field(default=None, max_length=50)
    experience_level: str | None = None
    hourly_rate: Decimal | None = Field(default=None, ge=0, le=100000)
    bio: str | None = Field(default=None, max_length=2000)
    style_tone: str | None = None
    style_length: str | None = None
    style_greeting: str | None = Field(default=None, max_length=200)

    @field_validator("experience_level")
    @classmethod
    def _valid_level(cls, v: str | None) -> str | None:
        if v is not None and v not in _EXPERIENCE_LEVELS:
            raise ValueError(f"experience_level must be one of {sorted(_EXPERIENCE_LEVELS)}")
        return v

    @field_validator("style_tone")
    @classmethod
    def _valid_tone(cls, v: str | None) -> str | None:
        if v is not None and v not in _TONES:
            raise ValueError(f"style_tone must be one of {sorted(_TONES)}")
        return v

    @field_validator("style_length")
    @classmethod
    def _valid_length(cls, v: str | None) -> str | None:
        if v is not None and v not in _LENGTHS:
            raise ValueError(f"style_length must be one of {sorted(_LENGTHS)}")
        return v

    @field_validator("skills")
    @classmethod
    def _clean_skills(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return None
        cleaned = [s.strip() for s in v if s and s.strip()]
        # de-dup, preserve order
        seen: set[str] = set()
        out: list[str] = []
        for s in cleaned:
            key = s.lower()
            if key not in seen:
                seen.add(key)
                out.append(s)
        return out
