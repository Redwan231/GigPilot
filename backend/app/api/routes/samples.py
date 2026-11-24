"""Writing-sample endpoints (P2-2, derives US-A4, 04_TRD §4.3).

- GET    /me/samples        → list the user's samples (newest first).
- POST   /me/samples        → add a sample (≤5 per user, ≤20k chars).
- DELETE /me/samples/{id}   → delete a sample (its chunks cascade at the DB).

All queries run on the tenant (RLS) session; user_id always comes from the
validated JWT, never the request body. On create the content is chunked and
embedded (P2-3); on delete, sample_chunks are removed by DB-level ON DELETE
CASCADE.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai import embeddings
from app.api.deps import get_current_user_id, get_tenant_db
from app.db.models.sample import SampleChunk, WritingSample
from app.guardrails.pii import redact_pii
from app.schemas.samples import MAX_SAMPLES, SampleCreate, SamplePublic

router = APIRouter(prefix="/me/samples", tags=["samples"])


@router.get("", response_model=list[SamplePublic])
async def list_samples(
    db: AsyncSession = Depends(get_tenant_db),
) -> list[WritingSample]:
    rows = await db.scalars(
        select(WritingSample).order_by(WritingSample.created_at.desc())
    )
    return list(rows)


@router.post("", status_code=status.HTTP_201_CREATED, response_model=SamplePublic)
async def add_sample(
    payload: SampleCreate,
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_tenant_db),
) -> WritingSample:
    count = await db.scalar(
        select(func.count()).select_from(WritingSample)
    )
    if (count or 0) >= MAX_SAMPLES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"You can store at most {MAX_SAMPLES} writing samples.",
        )

    sample = WritingSample(
        user_id=user_id,
        source_type=payload.source_type,
        content=payload.content,
    )
    db.add(sample)
    await db.flush()  # populate sample.id

    # Voice-RAG: redact PII, then chunk + embed so retrieval has vectors
    # immediately (P2-3). The raw sample text is kept; only the embedded chunks
    # are redacted so client/user PII never reaches the embedding provider (P2-7b).
    chunks = embeddings.chunk_text(redact_pii(sample.content))
    if chunks:
        vectors = await embeddings.embed_texts(chunks)
        for idx, (chunk, vector) in enumerate(zip(chunks, vectors, strict=True)):
            db.add(
                SampleChunk(
                    sample_id=sample.id,
                    user_id=user_id,
                    chunk_index=idx,
                    content=chunk,
                    embedding=vector,
                )
            )
        await db.flush()

    await db.refresh(sample)
    return sample


@router.delete("/{sample_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_sample(
    sample_id: uuid.UUID,
    db: AsyncSession = Depends(get_tenant_db),
) -> None:
    result = await db.execute(
        delete(WritingSample).where(WritingSample.id == sample_id)
    )
    if result.rowcount == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Sample not found."
        )
