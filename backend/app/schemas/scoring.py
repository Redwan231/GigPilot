"""Scoring response schema (P2-8, derives US-C1)."""

from decimal import Decimal

from pydantic import BaseModel


class ScoreResponse(BaseModel):
    score: int
    confidence: Decimal
    dimensions: dict
    reasoning: str | None = None
    profile_version: int
    cached: bool


class ReasoningResponse(BaseModel):
    reasoning: str
    cached: bool
