"""Jobs feed + detail schemas (P2-6, derives US-B1–B3, 02_AppFlow §4.5–4.6)."""

import datetime
import uuid
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class ScoreSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    score: int
    confidence: Decimal
    dimensions: dict


class ScoreDetail(ScoreSummary):
    reasoning: str | None = None


class JobListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    platform: str
    external_id: str
    title: str
    company: str | None
    category: str | None
    skills: list[str]
    budget_min: Decimal | None
    budget_max: Decimal | None
    currency: str
    url: str
    posted_at: datetime.datetime | None
    is_active: bool
    score: ScoreSummary | None = None  # current user's latest score, if any


class JobList(BaseModel):
    items: list[JobListItem]
    next_cursor: str | None = None


class ProposalSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: str
    outcome: str
    voice_matched: bool
    created_at: datetime.datetime


class JobDetail(JobListItem):
    description: str
    score: ScoreDetail | None = None
    proposals: list[ProposalSummary] = []
