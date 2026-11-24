"""Writing-sample endpoints (P2-2, derives US-A4, 04_TRD §4.3).

- GET    /me/samples        → list the user's samples (newest first).
- POST   /me/samples        → add a sample (≤5 per user, ≤20k chars).
- DELETE /me/samples/{id}   → delete a sample (its chunks cascade at the DB).

All queries run on the tenant (RLS) session; user_id always comes from the
validated JWT, never the request body. Embedding on create and chunk cleanup
are wired in P2-3 (DB-level ON DELETE CASCADE already removes chunks).
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user_id, get_tenant_db
from app.db.models.sample import WritingSample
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
