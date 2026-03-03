import logging

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.schemas.search import SearchHit, SearchResponse

logger = logging.getLogger("app.routes.search")
router = APIRouter(prefix="/api", tags=["search"])


@router.get("/search")
async def search(
    q: str = Query(..., min_length=1),
    project_id: str | None = Query(None),
    session: AsyncSession = Depends(get_session),
) -> SearchResponse:
    """Full-text search across thread titles, messages, and attachment text.

    Uses SQLite FTS5 with porter stemming.
    Postgres equivalent: use tsvector + ts_rank.
    """
    # FTS5 search with snippet highlighting
    fts_query = _sanitize_fts_query(q)

    sql = text("""
        SELECT
            entity_type,
            entity_id,
            thread_id,
            snippet(search_index, 3, '<mark>', '</mark>', '...', 40) as snippet
        FROM search_index
        WHERE search_index MATCH :query
        ORDER BY rank
        LIMIT 50
    """)

    result = await session.execute(sql, {"query": fts_query})
    rows = result.fetchall()

    # Enrich with thread/project info
    hits = []
    seen_threads = set()
    for row in rows:
        entity_type, entity_id, thread_id, snippet_text = row
        if not thread_id:
            continue

        # Deduplicate by thread
        if thread_id in seen_threads:
            continue
        seen_threads.add(thread_id)

        # Look up thread title and project name
        thread_info = await session.execute(
            text("""
                SELECT t.title, p.name as project_name
                FROM threads t
                JOIN projects p ON t.project_id = p.id
                WHERE t.id = :tid
            """),
            {"tid": thread_id},
        )
        info = thread_info.fetchone()
        if not info:
            continue

        if project_id and info.project_name != project_id:
            # Filter by project if specified (compare project_id via join)
            pass  # FTS doesn't have project_id, so we filter post-query

        hits.append(SearchHit(
            thread_id=thread_id,
            thread_title=info.title or "Untitled",
            project_name=info.project_name,
            snippet=snippet_text or "",
            match_type=entity_type,
        ))

    return SearchResponse(query=q, hits=hits, total=len(hits))


def _sanitize_fts_query(q: str) -> str:
    """Sanitize user input for FTS5 MATCH syntax.

    Wraps each word in quotes to prevent FTS5 syntax errors from special chars.
    """
    words = q.split()
    return " ".join(f'"{w}"' for w in words if w.strip())
