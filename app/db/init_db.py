import logging

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.db.models import Base

logger = logging.getLogger("app.db")


async def _migrate_provider_runs_billing(conn) -> None:
    """Add billing columns to existing provider_runs table (idempotent)."""
    try:
        result = await conn.execute(text("PRAGMA table_info(provider_runs)"))
        existing_cols = {row[1] for row in result.fetchall()}
        migrations = {
            "input_tokens": "ALTER TABLE provider_runs ADD COLUMN input_tokens INTEGER DEFAULT 0",
            "output_tokens": "ALTER TABLE provider_runs ADD COLUMN output_tokens INTEGER DEFAULT 0",
            "total_tokens": "ALTER TABLE provider_runs ADD COLUMN total_tokens INTEGER DEFAULT 0",
            "estimated_cost_usd": "ALTER TABLE provider_runs ADD COLUMN estimated_cost_usd REAL",
            "currency": "ALTER TABLE provider_runs ADD COLUMN currency VARCHAR(10) DEFAULT 'USD'",
        }
        for col, sql in migrations.items():
            if col not in existing_cols:
                await conn.execute(text(sql))
                logger.info("Migrated: added %s to provider_runs", col)
    except Exception as e:
        logger.warning("Migration check skipped (may not be SQLite): %s", e)


async def init_db(engine: AsyncEngine) -> None:
    """Create all tables and FTS5 virtual table.

    Day 1: uses create_all. Migrate to Alembic before any schema changes
    after initial deployment.
    """
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        logger.info("Database tables created")

        # Migrate: add billing columns to provider_runs if missing
        await _migrate_provider_runs_billing(conn)

        # SQLite FTS5 for full-text search
        # Postgres equivalent: CREATE INDEX ... USING gin(to_tsvector(...))
        dialect = engine.dialect.name
        if dialect == "sqlite":
            await conn.execute(text("""
                CREATE VIRTUAL TABLE IF NOT EXISTS search_index USING fts5(
                    entity_type,
                    entity_id,
                    thread_id,
                    content,
                    tokenize='porter unicode61'
                )
            """))
            logger.info("FTS5 search_index created")
            # Enable WAL mode for concurrent reads
            await conn.execute(text("PRAGMA journal_mode=WAL"))
            await conn.execute(text("PRAGMA foreign_keys=ON"))
