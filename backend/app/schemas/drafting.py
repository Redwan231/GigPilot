"""Drafting response schema (P2-11/P2-12, derives US-D1/D4)."""

from pydantic import BaseModel


class DraftResponse(BaseModel):
    draft: str
    voice_matched: bool
    credits_remaining: int | None = None  # filled once credits are enforced (P2-12)
