import asyncio
from collections.abc import Mapping
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool, text
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

import app.investigations.models  # noqa: F401
from app.core.config import Settings
from app.core.db import Base

if context.config.config_file_name is not None:
    fileConfig(context.config.config_file_name)

settings = Settings()
SCHEMA = settings.database_schema
target_metadata = Base.metadata


def include_name(name: str | None, type_: str, _parent_names: Mapping[str, str]) -> bool:
    """Only look at this service's own schema, nothing else in the database."""
    if type_ == "schema":
        return name == SCHEMA
    return True


def migrate(connection: Connection | None = None) -> None:
    if connection is not None:
        connection.execute(text(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}"))
        connection.commit()

    context.configure(
        connection=connection,
        url=settings.database_url,
        target_metadata=target_metadata,
        include_schemas=True,
        include_name=include_name,
        version_table_schema=SCHEMA,
        literal_binds=connection is None,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    engine = create_async_engine(settings.database_url, poolclass=pool.NullPool)
    try:
        async with engine.connect() as connection:
            await connection.run_sync(migrate)
    finally:
        await engine.dispose()


if context.is_offline_mode():
    migrate()
else:
    asyncio.run(run_migrations_online())
