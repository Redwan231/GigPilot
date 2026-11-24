"""Gemini embeddings + chunking (P2-3, derives US-A4, 04_TRD §4.2, 05_Schema §3.4).

Sample text is split into overlapping chunks and embedded with Gemini
`gemini-embedding-001` at 768 dimensions — matching the pgvector column and HNSW
index. The network call lives in `embed_texts()` alone so tests can stub it; the
google-genai client is imported lazily and built once.
"""

from functools import lru_cache

from app.config import settings

EMBEDDING_DIM = settings.embedding_dim  # locked to 768 (05_Schema §3.4)

_MAX_CHARS = 1500
_OVERLAP = 200


def chunk_text(content: str, max_chars: int = _MAX_CHARS, overlap: int = _OVERLAP) -> list[str]:
    """Split text into chunks of <= max_chars, breaking on whitespace where
    possible, with a small overlap so retrieval keeps context across boundaries."""
    text = content.strip()
    if not text:
        return []
    if len(text) <= max_chars:
        return [text]

    chunks: list[str] = []
    start = 0
    n = len(text)
    while start < n:
        end = min(start + max_chars, n)
        if end < n:
            brk = text.rfind("\n", start, end)
            if brk <= start:
                brk = text.rfind(" ", start, end)
            if brk > start:
                end = brk
        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= n:
            break
        start = max(end - overlap, start + 1)
    return chunks


@lru_cache(maxsize=1)
def _client():  # type: ignore[no-untyped-def]
    from google import genai

    return genai.Client(api_key=settings.gemini_api_key)


async def embed_texts(texts: list[str]) -> list[list[float]]:
    """Embed a batch of texts; returns one 768-d vector per input (order preserved)."""
    if not texts:
        return []
    from google.genai import types

    result = await _client().aio.models.embed_content(
        model=settings.embedding_model,
        contents=texts,
        config=types.EmbedContentConfig(output_dimensionality=settings.embedding_dim),
    )
    return [list(e.values) for e in result.embeddings]
