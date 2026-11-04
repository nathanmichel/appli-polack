"""Environnement Alembic : applique les migrations sur la base du projet.

Appelé par `db.session.init_db` (qui fournit sa connexion) ou en ligne de
commande : `uv run alembic upgrade head` (URL via DATABASE_URL).
"""

from __future__ import annotations

from alembic import context
from sqlalchemy.engine import Connection

from db.session import get_engine
from models.schema import Base

config = context.config
target_metadata = Base.metadata


def _run(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        # SQLite ne sait pas modifier une table en place : Alembic la reconstruit.
        render_as_batch=connection.dialect.name == "sqlite",
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connection = config.attributes.get("connection")
    if connection is not None:
        _run(connection)
        return
    engine = get_engine(config.get_main_option("sqlalchemy.url") or None)
    with engine.begin() as new_connection:
        _run(new_connection)
    engine.dispose()


if context.is_offline_mode():
    raise RuntimeError("Le mode hors ligne d'Alembic (génération de SQL) n'est pas utilisé dans ce projet.")
run_migrations_online()
