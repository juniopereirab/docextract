"""Database engine. Sessions and the get_db dependency are added in Phase 2."""

from sqlalchemy import create_engine, text

from app.config import get_settings

# The engine owns a pool of connections. Create it once per process and reuse it.
# pool_pre_ping checks a connection is alive before handing it out.
engine = create_engine(get_settings().database_url, pool_pre_ping=True)


def check_database() -> None:
    """Run a trivial query. Raises if the database is unreachable."""
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
