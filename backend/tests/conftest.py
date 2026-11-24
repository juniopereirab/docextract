"""Shared test fixtures.

Tests run against a separate Postgres database (docextract_test by default), built from
scratch with our Alembic migrations once per test run. Each test runs inside a
transaction that is rolled back afterwards, so tests never see each other's data.
"""

import os
from collections.abc import Iterator

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.config import get_settings

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _test_database_url() -> str:
    if url := os.environ.get("TEST_DATABASE_URL"):
        return url
    # Same server as the app, different database name.
    return (
        make_url(get_settings().database_url)
        .set(database="docextract_test")
        .render_as_string(hide_password=False)
    )


def _create_database_if_missing(url: str) -> None:
    parsed = make_url(url)
    # CREATE DATABASE can't run inside a transaction, hence AUTOCOMMIT. We connect to the
    # default "postgres" database because the test database may not exist yet.
    admin_engine = create_engine(parsed.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin_engine.connect() as connection:
        exists = connection.scalar(
            text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": parsed.database}
        )
        if not exists:
            connection.execute(text(f'CREATE DATABASE "{parsed.database}"'))
    admin_engine.dispose()


def alembic_config(url: str) -> Config:
    config = Config(os.path.join(BACKEND_DIR, "alembic.ini"))
    config.set_main_option("script_location", os.path.join(BACKEND_DIR, "alembic"))
    config.set_main_option("sqlalchemy.url", url)
    return config


@pytest.fixture(scope="session")
def database_url() -> str:
    return _test_database_url()


@pytest.fixture(scope="session")
def engine(database_url: str) -> Iterator[Engine]:
    """Create a fresh, fully migrated test database once per test run."""
    _create_database_if_missing(database_url)
    test_engine = create_engine(database_url)

    # Start from an empty schema every run, then apply all migrations.
    with test_engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    command.upgrade(alembic_config(database_url), "head")

    yield test_engine
    test_engine.dispose()


@pytest.fixture
def db(engine: Engine) -> Iterator[Session]:
    """A session whose changes are rolled back after each test.

    The outer transaction is never committed. If code under test calls
    session.commit(), "create_savepoint" mode turns that into a SAVEPOINT release, so it
    still gets rolled back at the end.
    """
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(
        bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
    )
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()
