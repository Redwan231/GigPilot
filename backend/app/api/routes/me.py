"""Current-user endpoints (P2-1, derives US-A3, 02_AppFlow §4.4).

- GET /me            → identity + profile (profile is RLS-scoped tenant data).
- PATCH /me/profile  → upsert profile, bump profile_version, and flip the user's
                       profile_complete once every required field is present.

The user row is read/written on the privileged system session (the tenant role
has no access to `users`); the profile is read/written on the tenant session so
Row-Level Security scopes it to the authenticated user.
"""

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_current_user_id, get_tenant_db
from app.db.models.user import Profile, User
from app.db.session import system_session
from app.schemas.me import (
    CreditsResponse,
    MeResponse,
    ProfilePatch,
    ProfilePublic,
    StatsResponse,
)
from app.services.credits import get_credits
from app.services.stats import get_stats

router = APIRouter(tags=["me"])

_MIN_SKILLS = 3


def _is_profile_complete(profile: Profile) -> bool:
    """02_AppFlow §4.4 step 1 required fields."""
    return bool(
        profile.display_name
        and profile.primary_category
        and profile.experience_level
        and profile.skills is not None
        and len(profile.skills) >= _MIN_SKILLS
    )


@router.get("/me", response_model=MeResponse)
async def read_me(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_tenant_db),
) -> MeResponse:
    profile = await db.get(Profile, user.id)
    return MeResponse(
        id=user.id,
        email=user.email,
        profile_complete=user.profile_complete,
        profile=ProfilePublic.model_validate(profile) if profile is not None else None,
    )


@router.get("/me/credits", response_model=CreditsResponse)
async def read_credits(
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_tenant_db),
) -> CreditsResponse:
    return CreditsResponse(**await get_credits(db, user_id))


@router.get("/me/stats", response_model=StatsResponse)
async def read_stats(
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_tenant_db),
) -> StatsResponse:
    return StatsResponse(**await get_stats(db, user_id))


@router.patch("/me/profile", response_model=MeResponse)
async def update_profile(
    payload: ProfilePatch,
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_tenant_db),
) -> MeResponse:
    changes = payload.model_dump(exclude_unset=True)

    profile = await db.get(Profile, user_id)
    if profile is None:
        # First write (onboarding). Seed non-null NOT NULL columns so the row is
        # insertable even from a partial PATCH; completion is evaluated below.
        profile = Profile(
            user_id=user_id,
            display_name=changes.get("display_name", ""),
            primary_category=changes.get("primary_category", ""),
            skills=changes.get("skills", []),
            experience_level=changes.get("experience_level", "junior"),
        )
        for field in ("hourly_rate", "bio", "style_tone", "style_length", "style_greeting"):
            if field in changes:
                setattr(profile, field, changes[field])
        db.add(profile)
    else:
        for field, value in changes.items():
            setattr(profile, field, value)

    if changes:
        # Any accepted change invalidates cached scores (05_Schema §3.2).
        profile.profile_version = (profile.profile_version or 1) + 1

    await db.flush()
    await db.refresh(profile)

    complete = _is_profile_complete(profile)

    # Flip profile_complete on the privileged session (users is outside RLS).
    email = ""
    async with system_session() as sys_db:
        user_row = await sys_db.get(User, user_id)
        if user_row is not None:
            email = user_row.email
            if complete and not user_row.profile_complete:
                user_row.profile_complete = True
            complete = user_row.profile_complete

    return MeResponse(
        id=user_id,
        email=email,
        profile_complete=complete,
        profile=ProfilePublic.model_validate(profile),
    )
