from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.config import get_settings


def build_engine():
    settings = get_settings()
    url = settings.database_url

    if url.startswith("sqlite"):
        return create_async_engine(
            url,
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
            echo=settings.debug,
        )

    # Postgres / other async drivers
    return create_async_engine(
        url,
        pool_size=5,
        max_overflow=10,
        echo=settings.debug,
    )


engine = build_engine()
async_session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
