"""
Database session management with connection pooling.

Uses SQLAlchemy 2.0 async engine with psycopg3 driver.
Connection pool is configured via Settings to handle concurrent workers.
"""

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from kazikmi.config import get_settings

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def get_engine() -> AsyncEngine:
    """
    Get or create the async SQLAlchemy engine.

    Uses psycopg3 async driver with connection pooling.
    Pool size and overflow are controlled by config to prevent
    connection exhaustion under concurrent worker load.
    """
    global _engine
    if _engine is None:
        settings = get_settings()
        # Convert sync URL to async: postgresql+psycopg → postgresql+psycopg_async
        async_url = settings.database.url.replace(
            "postgresql+psycopg://",
            "postgresql+psycopg_async://",
        )
        _engine = create_async_engine(
            async_url,
            pool_size=settings.database.pool_size,
            max_overflow=settings.database.max_overflow,
            pool_pre_ping=True,  # Verify connections before use
            pool_recycle=3600,   # Recycle connections after 1 hour
            echo=settings.database.echo,
        )
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Get or create the async session factory."""
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(
            bind=get_engine(),
            class_=AsyncSession,
            expire_on_commit=False,
        )
    return _session_factory


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """
    Dependency-injectable session provider for FastAPI routes.

    Usage:
        @router.get("/listings")
        async def list_listings(session: AsyncSession = Depends(get_session)):
            ...

    Sessions are automatically committed on success and rolled back on error.
    """
    factory = get_session_factory()
    async with factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def dispose_engine() -> None:
    """Cleanly shut down the connection pool. Call on app shutdown."""
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
        _engine = None
        _session_factory = None
