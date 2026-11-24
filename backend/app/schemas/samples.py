"""Writing-sample schemas (P2-2, derives US-A4, 05_Schema §3.3).

Content is capped at 20k chars in-app (05_Schema §3.3); at most 5 samples per
user (04_TRD §7.4). source_type is the `sample_source` enum (paste|upload).
"""

import datetime
import uuid

from pydantic import BaseModel, ConfigDict, field_validator

MAX_SAMPLES = 5
MAX_CONTENT_CHARS = 20_000
_SOURCE_TYPES = {"paste", "upload"}


class SampleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_type: str = "paste"
    content: str

    @field_validator("source_type")
    @classmethod
    def _valid_source(cls, v: str) -> str:
        if v not in _SOURCE_TYPES:
            raise ValueError(f"source_type must be one of {sorted(_SOURCE_TYPES)}")
        return v

    @field_validator("content")
    @classmethod
    def _valid_content(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("content must not be empty")
        if len(v) > MAX_CONTENT_CHARS:
            raise ValueError(f"content exceeds {MAX_CONTENT_CHARS} characters")
        return v


class SamplePublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source_type: str
    content: str
    created_at: datetime.datetime
