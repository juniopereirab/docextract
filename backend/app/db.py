"""Database engine, session factory and the per-request session dependency."""

from collections.abc import Iterator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings

# The engine owns a pool of connections. Create it once per process and reuse it.
# pool_pre_ping checks a connection is alive before handing it out.
engine = create_engine(get_settings().database_url, pool_pre_ping=True)

# A factory that makes new Session objects bound to the engine.
# expire_on_commit=False: after commit, objects keep their loaded values instead of being
# reloaded from the database on next access. This lets a route commit and then return the
# object in its response without extra queries.
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """FastAPI dependency: one session per request, always closed at the end.

    Code before `yield` runs before the route; code after it runs once the response is
    done, even if the route raised an exception.
    """
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def check_database() -> None:
    """Run a trivial query. Raises if the database is unreachable."""
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
