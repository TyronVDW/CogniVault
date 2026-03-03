import logging
import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Attachment, EvidenceChunk, Message, Project, Thread

logger = logging.getLogger("app.retrieval")


async def keyword_retrieve(
    session: AsyncSession,
    query: str,
    thread: Thread,
    user_id: str,
    top_k: int = 8,
) -> list[EvidenceChunk]:
    """Day-1 keyword-based retrieval with memory scope enforcement.

    Scoring: count of query keyword matches in chunk text.

    Memory scope rules:
    - project_only: chunks from attachments/messages within this project
    - user_global: chunks from all projects belonging to this user
    """
    keywords = _tokenize_query(query)
    if not keywords:
        return []

    # Build base query with scope filtering
    stmt = (
        select(EvidenceChunk)
        .join(Attachment, EvidenceChunk.attachment_id == Attachment.id, isouter=True)
        .join(
            Message,
            (EvidenceChunk.message_id == Message.id)
            | (Attachment.message_id == Message.id),
            isouter=True,
        )
        .join(Thread, Message.thread_id == Thread.id, isouter=True)
        .join(Project, Thread.project_id == Project.id, isouter=True)
    )

    if thread.memory_mode == "project_only":
        stmt = stmt.where(Thread.project_id == thread.project_id)
    else:
        # user_global: all projects for this user
        stmt = stmt.where(Project.user_id == user_id)

    result = await session.execute(stmt)
    all_chunks = result.scalars().all()

    # Score by keyword matches
    scored = []
    for chunk in all_chunks:
        text_lower = chunk.text.lower()
        score = sum(1 for kw in keywords if kw in text_lower)
        if score > 0:
            scored.append((score, chunk))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [chunk for _, chunk in scored[:top_k]]


def _tokenize_query(query: str) -> list[str]:
    """Split query into lowercase keywords, filtering stopwords."""
    stopwords = {
        "the", "a", "an", "is", "are", "was", "were", "be", "been", "being",
        "have", "has", "had", "do", "does", "did", "will", "would", "could",
        "should", "may", "might", "can", "shall", "to", "of", "in", "for",
        "on", "with", "at", "by", "from", "as", "into", "about", "between",
        "through", "and", "or", "but", "not", "this", "that", "it", "its",
        "what", "which", "who", "how", "when", "where", "why",
    }
    words = re.findall(r'\b\w+\b', query.lower())
    return [w for w in words if w not in stopwords and len(w) > 1]
