from alembic import command
from sqlalchemy import Engine, inspect

from tests.conftest import alembic_config


def test_migrations_downgrade_and_upgrade_cleanly(engine: Engine, database_url: str) -> None:
    config = alembic_config(database_url)

    command.downgrade(config, "base")
    assert set(inspect(engine).get_table_names()) == {"alembic_version"}

    command.upgrade(config, "head")
    assert {"documents", "extraction_results", "review_edits"} <= set(
        inspect(engine).get_table_names()
    )


def test_models_and_migrations_are_in_sync(engine: Engine, database_url: str) -> None:
    """Fails if a model was changed without generating a migration for it."""
    command.check(alembic_config(database_url))
