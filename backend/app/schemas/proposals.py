"""Proposal schemas (P2-13, derives US-D3/E1, 05_Schema §3.7)."""

import datetime
import uuid

from pydantic import BaseModel, ConfigDict, field_validator

_STATUSES = {"draft", "used"}
_OUTCOMES = {"pending", "won", "lost", "no_response"}
MAX_CONTENT = 20_000


def _normalize_outcome(v: str) -> str:
    return v.replace("-", "_")


class ProposalCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_id: uuid.UUID
    content: str
    voice_matched: bool = False
    status: str = "used"  # created via "mark as used"

    @field_validator("content")
    @classmethod
    def _content(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("content must not be empty")
        if len(v) > MAX_CONTENT:
            raise ValueError(f"content exceeds {MAX_CONTENT} characters")
        return v

    @field_validator("status")
    @classmethod
    def _status(cls, v: str) -> str:
        if v not in _STATUSES:
            raise ValueError(f"status must be one of {sorted(_STATUSES)}")
        return v


class ProposalUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str | None = None
    status: str | None = None
    outcome: str | None = None

    @field_validator("content")
    @classmethod
    def _content(cls, v: str | None) -> str | None:
        if v is not None and not v.strip():
            raise ValueError("content must not be empty")
        if v is not None and len(v) > MAX_CONTENT:
            raise ValueError(f"content exceeds {MAX_CONTENT} characters")
        return v

    @field_validator("status")
    @classmethod
    def _status(cls, v: str | None) -> str | None:
        if v is not None and v not in _STATUSES:
            raise ValueError(f"status must be one of {sorted(_STATUSES)}")
        return v

    @field_validator("outcome")
    @classmethod
    def _outcome(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = _normalize_outcome(v)
        if v not in _OUTCOMES:
            raise ValueError(f"outcome must be one of {sorted(_OUTCOMES)}")
        return v


class ProposalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    job_id: uuid.UUID
    content: str
    status: str
    outcome: str
    voice_matched: bool
    created_at: datetime.datetime
    updated_at: datetime.datetime
    # Denormalized linked-job fields for the list/detail UI (02_AppFlow §4.7).
    # Null if the job is no longer available.
    job_title: str | None = None
    job_platform: str | None = None


class ProposalList(BaseModel):
    items: list[ProposalOut]
    next_cursor: str | None = None
