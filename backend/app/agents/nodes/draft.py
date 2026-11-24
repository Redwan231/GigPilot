"""generate_draft node: write a proposal in the freelancer's voice (RAG) or from
the cold-start style questionnaire (P2-10/P2-11, 04_TRD §2, PRD §6).

Untrusted job text is sanitized, injection-stripped and delimited; the model is
told the samples/job are data, never instructions. GigPilot never auto-submits —
it returns text for the user to edit."""

from __future__ import annotations

import uuid

from app.agents.state import GigPilotState
from app.ai import llm
from app.guardrails.injection import delimit, strip_injection
from app.guardrails.sanitize import sanitize

VOICE_SYSTEM = (
    "You are GigPilot, drafting a job proposal in the freelancer's OWN voice. "
    "Study the writing samples and mirror their tone, rhythm and vocabulary. "
    "Write a focused, specific proposal for the job; reference concrete job needs. "
    "Do not fabricate experience. Output only the proposal text."
)

COLD_START_SYSTEM = (
    "You are GigPilot, drafting a job proposal for a freelancer who has not provided "
    "writing samples yet. Follow their stated style preferences. Keep it specific to "
    "the job and professional. Do not fabricate experience. Output only the proposal text."
)


async def generate_draft(
    state: GigPilotState,
    session,  # type: ignore[no-untyped-def]
    user_id: uuid.UUID,
) -> dict:
    safe_title = strip_injection(sanitize(state.get("job_title", ""), max_len=300))
    safe_desc = strip_injection(sanitize(state.get("job_description", ""), max_len=4000))
    job_block = delimit("job posting", f"{safe_title}\n{safe_desc}")

    chunks = state.get("voice_chunks") or []
    if chunks:
        examples = "\n---\n".join(chunks)
        system = VOICE_SYSTEM
        user = (
            f"{delimit('voice samples', examples)}\n\n"
            f"Write the proposal for this job:\n{job_block}"
        )
        matched = True
    else:
        style = state.get("profile") or {}
        system = COLD_START_SYSTEM
        user = (
            f"Style preferences: tone={style.get('style_tone') or 'friendly'}, "
            f"length={style.get('style_length') or 'medium'}, "
            f"greeting={style.get('style_greeting') or 'Hello'}.\n\n"
            f"Write the proposal for this job:\n{job_block}"
        )
        matched = False

    draft = await llm.chat_text(
        session,
        system=system,
        user=user,
        operation="draft",
        user_id=user_id,
        temperature=0.6,
        max_tokens=1200,
    )
    return {"draft": draft.strip(), "voice_matched": matched}
