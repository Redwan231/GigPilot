"""GLM 5.3 Flash client via the OpenAI-compatible API (P2-7, 04_TRD §4.2, §5).

`chat_json` (JSON mode, low temperature) and `chat_text` (drafting) both apply a
30s timeout with bounded retries + jitter, and write one `ai_usage` row per
successful call for cost observability (§5.6). Failures raise `LLMError` after
retries and write no usage — callers must not charge a credit on failure (§5.8).

The raw completion call is isolated in `_create_completion` so tests can stub it.
"""

from __future__ import annotations

import asyncio
import json
import random
from dataclasses import dataclass
from decimal import Decimal

from app.config import settings
from app.db.models.ai_usage import AiUsage

REQUEST_TIMEOUT = 30.0
MAX_RETRIES = 2  # total attempts = 1 + MAX_RETRIES


class LLMError(Exception):
    """Raised when the LLM call fails after all retries, or returns no content."""


@dataclass
class LLMResult:
    content: str
    input_tokens: int
    output_tokens: int
    model: str

    @property
    def cost_usd(self) -> Decimal:
        cost = (
            self.input_tokens / 1_000_000 * settings.llm_input_cost_per_m
            + self.output_tokens / 1_000_000 * settings.llm_output_cost_per_m
        )
        return Decimal(str(round(cost, 6)))


def _client():  # type: ignore[no-untyped-def]
    from openai import AsyncOpenAI

    # Our own retry loop handles retries, so disable the SDK's.
    return AsyncOpenAI(
        base_url=settings.llm_base_url,
        api_key=settings.llm_api_key,
        timeout=REQUEST_TIMEOUT,
        max_retries=0,
    )


async def _create_completion(
    messages: list[dict[str, str]], *, json_mode: bool, temperature: float, max_tokens: int
) -> LLMResult:
    kwargs: dict[str, object] = {
        "model": settings.llm_model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}
    resp = await _client().chat.completions.create(**kwargs)  # type: ignore[arg-type]
    content = resp.choices[0].message.content or ""
    usage = resp.usage
    return LLMResult(
        content=content,
        input_tokens=getattr(usage, "prompt_tokens", 0) or 0,
        output_tokens=getattr(usage, "completion_tokens", 0) or 0,
        model=settings.llm_model,
    )


async def _call(
    messages: list[dict[str, str]], *, json_mode: bool, temperature: float, max_tokens: int
) -> LLMResult:
    last_exc: Exception | None = None
    for attempt in range(MAX_RETRIES + 1):
        try:
            result = await _create_completion(
                messages, json_mode=json_mode, temperature=temperature, max_tokens=max_tokens
            )
            if not result.content.strip():
                raise LLMError("empty completion")
            return result
        except Exception as exc:  # noqa: BLE001 — retry any transient failure
            last_exc = exc
            if attempt < MAX_RETRIES:
                await asyncio.sleep(0.2 * (2**attempt) + random.random() * 0.1)
    raise LLMError(f"LLM call failed after {MAX_RETRIES + 1} attempts: {last_exc}") from last_exc


async def _write_usage(session, user_id, operation: str, result: LLMResult) -> None:  # type: ignore[no-untyped-def]
    session.add(
        AiUsage(
            user_id=user_id,
            operation=operation,
            model=result.model,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            cost_usd=result.cost_usd,
        )
    )
    await session.flush()


async def chat_json(
    session,  # type: ignore[no-untyped-def]
    *,
    system: str,
    user: str,
    operation: str,
    user_id,
    temperature: float = 0.2,
    max_tokens: int = 800,
) -> dict:
    """Call the model in JSON mode; return the parsed object and log usage."""
    result = await _call(
        [{"role": "system", "content": system}, {"role": "user", "content": user}],
        json_mode=True,
        temperature=temperature,
        max_tokens=max_tokens,
    )
    try:
        data = json.loads(result.content)
    except json.JSONDecodeError as exc:
        raise LLMError(f"model did not return valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise LLMError("model JSON was not an object")
    await _write_usage(session, user_id, operation, result)
    return data


async def chat_text(
    session,  # type: ignore[no-untyped-def]
    *,
    system: str,
    user: str,
    operation: str,
    user_id,
    temperature: float = 0.6,
    max_tokens: int = 1200,
) -> str:
    """Call the model for free-form text (drafting); return it and log usage."""
    result = await _call(
        [{"role": "system", "content": system}, {"role": "user", "content": user}],
        json_mode=False,
        temperature=temperature,
        max_tokens=max_tokens,
    )
    await _write_usage(session, user_id, operation, result)
    return result.content
