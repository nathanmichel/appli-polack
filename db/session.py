"""Création du moteur SQLAlchemy et des tables.

L'URL de la base vient de l'argument, sinon de la variable d'environnement
DATABASE_URL, sinon d'un fichier SQLite local. Pour passer à PostgreSQL,
il suffit de changer l'URL (ex. postgresql+psycopg://user@host/base).
"""

from __future__ import annotations

import os
from pathlib import Path

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import make_url

from models.schema import Base

DEFAULT_DATABASE_URL = "sqlite:///data/parlement.db"


def get_engine(url: str | None = None) -> Engine:
    database_url = url or os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)
    parsed = make_url(database_url)
    if parsed.get_backend_name() == "sqlite" and parsed.database:
        Path(parsed.database).parent.mkdir(parents=True, exist_ok=True)

    engine = create_engine(database_url)
    if parsed.get_backend_name() == "sqlite":
        event.listen(engine, "connect", _configure_sqlite)
    return engine


def _configure_sqlite(dbapi_connection, _record) -> None:  # noqa: ANN001 (signature imposée par SQLAlchemy)
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.close()


def init_db(engine: Engine) -> None:
    """Crée les tables manquantes (sans toucher aux tables existantes)."""
    Base.metadata.create_all(engine)
