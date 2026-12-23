import socket
from collections.abc import AsyncGenerator
from typing import Optional

import asyncpg
from sqlalchemy.exc import DBAPIError, InterfaceError, OperationalError, TimeoutError as SATimeoutError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.config import get_settings

DB_UNAVAILABLE_CODE = "DATABASE_UNAVAILABLE"
DB_UNAVAILABLE_MESSAGE = "Database is temporarily unavailable. Please try again shortly."

_ASYNCPG_CONN_ERRORS = (
    asyncpg.PostgresConnectionError,
    asyncpg.CannotConnectNowError,
    asyncpg.ConnectionDoesNotExistError,
    asyncpg.TooManyConnectionsError,
    asyncpg.InterfaceError,
)


def is_db_unavailable_error(exc: BaseException) -> bool:
    """Return True only for database connectivity/availability outages.

    Explicitly excludes ProgrammingError, IntegrityError, DataError, and
    application bugs so unrelated errors are never masked as HTTP 503.
    """
    seen: set[int] = set()
    cur: Optional[BaseException] = exc
    while cur is not None and id(cur) not in seen:
        seen.add(id(cur))
        if isinstance(cur, (OperationalError, InterfaceError, SATimeoutError)):
            return True
        if isinstance(cur, _ASYNCPG_CONN_ERRORS):
            return True
        if isinstance(cur, (ConnectionRefusedError, ConnectionResetError, BrokenPipeError, socket.gaierror)):
            return True
        if isinstance(cur, DBAPIError) and getattr(cur, "connection_invalidated", False):
            return True
        orig = getattr(cur, "orig", None)
        if isinstance(orig, BaseException):
            cur = orig
            continue
        cur = cur.__cause__ or cur.__context__
    return False

settings = get_settings()

engine = create_async_engine(
    settings.DATABASE_URL,
    echo=False,
    pool_size=10,
    max_overflow=20,
    pool_recycle=300,
    pool_pre_ping=True,
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


class Base(DeclarativeBase):
    pass


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()
