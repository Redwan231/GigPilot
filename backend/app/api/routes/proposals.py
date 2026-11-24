"""Proposals API (P2-13, derives US-D3/E1, 02_AppFlow §4.7–4.8, 04_TRD §4.3).

Create a proposal from a draft ("mark as used"), list/filter, read, edit content
or set outcome, and delete. All queries run on the tenant (RLS) session with the
user_id taken from the JWT; opaque offset-cursor pagination.
"""

import base64
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import delete as sa_delete
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user_id, get_tenant_db
from app.db.models.job import Job
from app.db.models.proposal import Proposal
from app.schemas.proposals import (
    ProposalCreate,
    ProposalList,
    ProposalOut,
    ProposalUpdate,
)

router = APIRouter(prefix="/proposals", tags=["proposals"])

MAX_LIMIT = 50
DEFAULT_LIMIT = 20


def _encode_cursor(offset: int) -> str:
    return base64.urlsafe_b64encode(str(offset).encode()).decode()


def _decode_cursor(cursor: str) -> int:
    try:
        return max(0, int(base64.urlsafe_b64decode(cursor.encode()).decode()))
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid cursor."
        ) from None


async def _get_owned(db: AsyncSession, user_id: uuid.UUID, proposal_id: uuid.UUID) -> Proposal:
    row = await db.scalar(
        select(Proposal).where(Proposal.id == proposal_id, Proposal.user_id == user_id)
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Proposal not found.")
    return row


async def _serialize(db: AsyncSession, proposal: Proposal) -> ProposalOut:
    """Attach the linked job's title/platform (02_AppFlow §4.7)."""
    out = ProposalOut.model_validate(proposal)
    job = await db.get(Job, proposal.job_id)
    if job is not None:
        out.job_title = job.title
        out.job_platform = job.platform
    return out


@router.post("", status_code=status.HTTP_201_CREATED, response_model=ProposalOut)
async def create_proposal(
    payload: ProposalCreate,
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_tenant_db),
) -> ProposalOut:
    if await db.get(Job, payload.job_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    proposal = Proposal(
        user_id=user_id,
        job_id=payload.job_id,
        content=payload.content,
        status=payload.status,
        voice_matched=payload.voice_matched,
    )
    db.add(proposal)
    await db.flush()
    await db.refresh(proposal)
    return await _serialize(db, proposal)


@router.get("", response_model=ProposalList)
async def list_proposals(
    status_filter: str | None = Query(None, alias="status"),
    outcome: str | None = Query(None),
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
    cursor: str | None = Query(None),
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_tenant_db),
) -> ProposalList:
    offset = _decode_cursor(cursor) if cursor else 0
    stmt = (
        select(Proposal, Job.title, Job.platform)
        .outerjoin(Job, Job.id == Proposal.job_id)
        .where(Proposal.user_id == user_id)
    )
    if status_filter:
        stmt = stmt.where(Proposal.status == status_filter)
    if outcome:
        stmt = stmt.where(Proposal.outcome == outcome.replace("-", "_"))
    stmt = stmt.order_by(Proposal.created_at.desc()).offset(offset).limit(limit + 1)
    rows = list(await db.execute(stmt))
    has_more = len(rows) > limit
    rows = rows[:limit]
    items: list[ProposalOut] = []
    for proposal, title, platform in rows:
        out = ProposalOut.model_validate(proposal)
        out.job_title = title
        out.job_platform = platform
        items.append(out)
    return ProposalList(
        items=items,
        next_cursor=_encode_cursor(offset + limit) if has_more else None,
    )


@router.get("/{proposal_id}", response_model=ProposalOut)
async def get_proposal(
    proposal_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_tenant_db),
) -> ProposalOut:
    return await _serialize(db, await _get_owned(db, user_id, proposal_id))


@router.patch("/{proposal_id}", response_model=ProposalOut)
async def update_proposal(
    proposal_id: uuid.UUID,
    payload: ProposalUpdate,
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_tenant_db),
) -> ProposalOut:
    proposal = await _get_owned(db, user_id, proposal_id)
    changes = payload.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(proposal, field, value)
    await db.flush()
    await db.refresh(proposal)
    return await _serialize(db, proposal)


@router.delete("/{proposal_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_proposal(
    proposal_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_tenant_db),
) -> None:
    result = await db.execute(
        sa_delete(Proposal).where(Proposal.id == proposal_id, Proposal.user_id == user_id)
    )
    if result.rowcount == 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Proposal not found.")
