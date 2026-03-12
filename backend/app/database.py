from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.config import get_settings


settings = get_settings()

engine: AsyncEngine = create_async_engine(
    settings.database_url,
    future=True,
    echo=settings.sqlalchemy_echo,
    pool_pre_ping=settings.db_pool_pre_ping,
    pool_size=settings.db_pool_size,
    max_overflow=settings.db_max_overflow,
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


def make_task_session() -> async_sessionmaker[AsyncSession]:
    """Create a fresh session factory with NullPool for use inside Celery tasks.

    Celery prefork workers inherit the parent's engine (with its event-loop
    references).  Using NullPool avoids the 'Future attached to a different
    loop' error because no connections are reused across processes.
    """
    task_engine = create_async_engine(
        settings.database_url,
        poolclass=NullPool,
        echo=settings.sqlalchemy_echo,
    )
    return async_sessionmaker(
        bind=task_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )


async def get_db_session() -> AsyncIterator[AsyncSession]:
    async with AsyncSessionLocal() as session:
        yield session


async def get_async_session() -> AsyncIterator[AsyncSession]:
    async for session in get_db_session():
        yield session
