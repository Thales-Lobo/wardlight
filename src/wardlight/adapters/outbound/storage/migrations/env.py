"""Alembic environment. Migrations use the synchronous sqlite3 driver; the app uses aiosqlite."""

from alembic import context
from sqlalchemy import engine_from_config, pool
from sqlmodel import SQLModel

from wardlight.adapters.outbound.storage import tables  # noqa: F401 - registers the tables

config = context.config
target_metadata = SQLModel.metadata


def run_offline() -> None:
    """Emit SQL without a database connection (`alembic upgrade --sql`)."""
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_online() -> None:
    """Apply migrations to the database (batch mode, required for SQLite ALTERs)."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection, target_metadata=target_metadata, render_as_batch=True
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_offline()
else:
    run_online()
