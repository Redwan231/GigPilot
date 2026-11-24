"""MCP server exposing GigPilot as tools (P2-17, 04_TRD §10).

Thin wrappers over the existing services — no business logic is duplicated.
Every tool authenticates via the MCP token, resolves the acting user, and runs
inside that user's tenant (RLS) session, so tenant scope, credits, the scoring
cap and guardrails all apply exactly as in the REST API. It never bypasses RLS
and never auto-submits (draft_proposal only returns text).

Demo auth (MVP): the shared MCP_AUTH_TOKEN maps to the single user named by
MCP_USER_EMAIL. A per-user token store is post-MVP.
"""

from __future__ import annotations

import json
import secrets
import uuid

from sqlalchemy import select

from app.ai.llm import LLMError
from app.config import settings
from app.core.redis import get_redis_client
from app.db.models.job import Job
from app.db.models.proposal import Proposal
from app.db.models.user import Profile, Subscription, User
from app.db.session import system_session, tenant_session
from app.services.credits import CreditsExhausted, consume_draft_credit, has_credit
from app.services.drafting import DraftFailed, generate_draft_for_job
from app.services.scoring import ProfileRequired, ScoringCapExceeded, score_job

_OUTCOMES = {"pending", "won", "lost", "no_response"}


class MCPAuthError(Exception):
    pass


async def resolve_user_id(token: str | None) -> uuid.UUID:
    """Validate the MCP token (constant-time) and resolve the acting user."""
    if not token or not secrets.compare_digest(token, settings.mcp_auth_token):
        raise MCPAuthError("Invalid MCP auth token.")
    async with system_session() as session:
        user = await session.scalar(select(User).where(User.email == settings.mcp_user_email))
    if user is None:
        raise MCPAuthError("MCP user not found.")
    return user.id


async def _search_jobs(session, user_id, args) -> dict:  # type: ignore[no-untyped-def]
    stmt = select(Job).where(Job.is_active.is_(True))
    if args.get("platform"):
        stmt = stmt.where(Job.platform == args["platform"])
    if args.get("skill"):
        stmt = stmt.where(Job.skills.contains([str(args["skill"]).lower()]))
    limit = min(int(args.get("limit", 20)), 50)
    stmt = stmt.order_by(Job.posted_at.desc().nulls_last(), Job.id.desc()).limit(limit)
    jobs = list(await session.scalars(stmt))
    return {
        "jobs": [
            {
                "id": str(j.id),
                "title": j.title,
                "platform": j.platform,
                "company": j.company,
                "skills": list(j.skills or []),
                "url": j.url,
            }
            for j in jobs
        ]
    }


async def _score_job(session, user_id, args) -> dict:  # type: ignore[no-untyped-def]
    job = await session.get(Job, uuid.UUID(args["job_id"]))
    if job is None:
        return {"error": "Job not found."}
    profile = await session.get(Profile, user_id)
    subscription = await session.get(Subscription, user_id)
    tier = subscription.tier if subscription is not None else "free"
    try:
        row, cached = await score_job(
            session, get_redis_client(), user_id=user_id, job=job, profile=profile, tier=tier
        )
    except ProfileRequired:
        return {"error": "Complete your profile before scoring."}
    except ScoringCapExceeded as exc:
        return {"error": f"Daily scoring limit of {exc.limit} reached."}
    return {"score": row.score, "confidence": float(row.confidence),
            "dimensions": row.dimensions, "cached": cached}


async def _draft_proposal(session, user_id, args) -> dict:  # type: ignore[no-untyped-def]
    job = await session.get(Job, uuid.UUID(args["job_id"]))
    if job is None:
        return {"error": "Job not found."}
    if not await has_credit(session, user_id):
        return {"error": "No draft credits remaining."}
    profile = await session.get(Profile, user_id)
    try:
        draft, voice_matched = await generate_draft_for_job(
            session, user_id=user_id, job=job, profile=profile
        )
    except (LLMError, DraftFailed):
        return {"error": "Draft failed — credit not charged."}
    try:
        remaining = await consume_draft_credit(session, user_id)
    except CreditsExhausted:
        return {"error": "No draft credits remaining."}
    return {"draft": draft, "voice_matched": voice_matched, "credits_remaining": remaining}


async def _list_proposals(session, user_id, args) -> dict:  # type: ignore[no-untyped-def]
    stmt = select(Proposal).where(Proposal.user_id == user_id)
    if args.get("status"):
        stmt = stmt.where(Proposal.status == args["status"])
    stmt = stmt.order_by(Proposal.created_at.desc()).limit(50)
    rows = list(await session.scalars(stmt))
    return {
        "proposals": [
            {"id": str(p.id), "job_id": str(p.job_id), "status": p.status,
             "outcome": p.outcome, "voice_matched": p.voice_matched}
            for p in rows
        ]
    }


async def _set_outcome(session, user_id, args) -> dict:  # type: ignore[no-untyped-def]
    outcome = str(args.get("outcome", "")).replace("-", "_")
    if outcome not in _OUTCOMES:
        return {"error": f"outcome must be one of {sorted(_OUTCOMES)}"}
    proposal = await session.scalar(
        select(Proposal).where(
            Proposal.id == uuid.UUID(args["proposal_id"]), Proposal.user_id == user_id
        )
    )
    if proposal is None:
        return {"error": "Proposal not found."}
    proposal.outcome = outcome
    await session.flush()
    return {"id": str(proposal.id), "outcome": proposal.outcome}


_HANDLERS = {
    "search_jobs": _search_jobs,
    "score_job": _score_job,
    "draft_proposal": _draft_proposal,
    "list_proposals": _list_proposals,
    "set_outcome": _set_outcome,
}


async def dispatch(name: str, arguments: dict) -> dict:
    """Authenticate, resolve the user, and run the tool in that user's tenant
    (RLS) session. Shared by the MCP transport and tests."""
    if name not in _HANDLERS:
        return {"error": f"Unknown tool: {name}"}
    user_id = await resolve_user_id(arguments.get("auth_token"))
    async with tenant_session(user_id) as session:
        return await _HANDLERS[name](session, user_id, arguments)


# --- MCP wiring (stdio) ---

_AUTH_PROP = {"auth_token": {"type": "string", "description": "MCP auth token"}}


def _tool_defs():  # type: ignore[no-untyped-def]
    import mcp.types as types

    return [
        types.Tool(
            name="search_jobs",
            description="Search aggregated jobs (filters: platform, skill, limit).",
            inputSchema={"type": "object", "properties": {
                **_AUTH_PROP,
                "platform": {"type": "string"},
                "skill": {"type": "string"},
                "limit": {"type": "integer"},
            }, "required": ["auth_token"]},
        ),
        types.Tool(
            name="score_job",
            description="Score a job for the user (consumes daily score allowance).",
            inputSchema={"type": "object", "properties": {
                **_AUTH_PROP, "job_id": {"type": "string"}},
                "required": ["auth_token", "job_id"]},
        ),
        types.Tool(
            name="draft_proposal",
            description="Draft a voice-matched proposal (consumes one credit).",
            inputSchema={"type": "object", "properties": {
                **_AUTH_PROP, "job_id": {"type": "string"}},
                "required": ["auth_token", "job_id"]},
        ),
        types.Tool(
            name="list_proposals",
            description="List the user's proposals (optional status filter).",
            inputSchema={"type": "object", "properties": {
                **_AUTH_PROP, "status": {"type": "string"}},
                "required": ["auth_token"]},
        ),
        types.Tool(
            name="set_outcome",
            description="Set a proposal outcome (won/lost/no_response).",
            inputSchema={"type": "object", "properties": {
                **_AUTH_PROP,
                "proposal_id": {"type": "string"},
                "outcome": {"type": "string"}},
                "required": ["auth_token", "proposal_id", "outcome"]},
        ),
    ]


def build_server():  # type: ignore[no-untyped-def]
    import mcp.types as types

    from mcp.server import Server

    server = Server("gigpilot")

    @server.list_tools()
    async def _list() -> list:  # type: ignore[no-untyped-def]
        return _tool_defs()

    @server.call_tool()
    async def _call(name: str, arguments: dict) -> list:  # type: ignore[no-untyped-def]
        try:
            result = await dispatch(name, arguments)
        except MCPAuthError as exc:
            result = {"error": str(exc)}
        return [types.TextContent(type="text", text=json.dumps(result, default=str))]

    return server


async def main() -> None:  # pragma: no cover — stdio entrypoint
    from mcp.server.stdio import stdio_server

    server = build_server()
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


if __name__ == "__main__":  # pragma: no cover
    import asyncio

    asyncio.run(main())
