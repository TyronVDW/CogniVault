import logging
import re

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import EvidenceChunk

logger = logging.getLogger("app.evidence")


def chunk_text(
    raw_text: str,
    source: str,
    filename: str,
    chunk_size: int = 1000,
    overlap: int = 200,
) -> list[dict]:
    """Split text into overlapping chunks with stable IDs.

    Tries to break on sentence boundaries near the target size.
    Returns: [{"chunk_id": "pdf:report.pdf#chunk0", "text": "..."}, ...]
    """
    if not raw_text or not raw_text.strip():
        return []

    chunks = []
    start = 0
    n = 0

    while start < len(raw_text):
        end = start + chunk_size

        # Try to break on sentence boundary
        if end < len(raw_text):
            boundary = _find_sentence_boundary(raw_text, end - 100, end + 100)
            if boundary:
                end = boundary

        chunk_text_content = raw_text[start:end].strip()
        if chunk_text_content:
            chunk_id = f"{source}:{filename}#chunk{n}"
            chunks.append({"chunk_id": chunk_id, "text": chunk_text_content})
            n += 1

        start = end - overlap if end - overlap > start else end

    return chunks


def _find_sentence_boundary(text: str, lo: int, hi: int) -> int | None:
    """Find the nearest sentence-ending position (. ! ?) in the range [lo, hi]."""
    lo = max(0, lo)
    hi = min(len(text), hi)
    segment = text[lo:hi]
    # Look for sentence endings followed by space or newline
    matches = list(re.finditer(r'[.!?]\s', segment))
    if matches:
        return lo + matches[-1].end()
    return None


async def store_chunks(
    session: AsyncSession,
    chunks: list[dict],
    attachment_id: str | None = None,
    message_id: str | None = None,
) -> int:
    """Persist EvidenceChunk rows and sync to FTS5 index. Returns count stored."""
    count = 0
    for chunk in chunks:
        ec = EvidenceChunk(
            attachment_id=attachment_id,
            message_id=message_id,
            chunk_id=chunk["chunk_id"],
            text=chunk["text"],
        )
        session.add(ec)
        count += 1

    await session.flush()

    # Sync to FTS5 search index
    for chunk in chunks:
        thread_id = ""  # Will be resolved via joins at query time if needed
        await session.execute(
            text(
                "INSERT INTO search_index(entity_type, entity_id, thread_id, content) "
                "VALUES (:etype, :eid, :tid, :content)"
            ),
            {
                "etype": "evidence",
                "eid": chunk["chunk_id"],
                "tid": thread_id,
                "content": chunk["text"],
            },
        )

    return count


def maybe_ocr_image(image_bytes: bytes) -> str | None:
    """Stub for OCR. Returns None if not implemented.

    Architecture-ready: swap in pytesseract or cloud OCR when needed.
    """
    return None
