"""Création du moteur SQLAlchemy et des tables.

L'URL de la base vient de l'argument, sinon de la variable d'environnement
DATABASE_URL, sinon d'un fichier SQLite local. Pour passer à PostgreSQL,
il suffit de changer l'URL (ex. postgresql+psycopg://user@host/base).
"""

from __future__ import annotations

import os
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, event, inspect
from sqlalchemy.engine import make_url

DEFAULT_DATABASE_URL = "sqlite:///data/parlement.db"
PROJECT_ROOT = Path(__file__).resolve().parent.parent
MIGRATIONS_DIR = PROJECT_ROOT / "db" / "migrations"
INITIAL_REVISION = "0001"
STAGE_1_TABLES = {
    "parliament",
    "legislature",
    "member",
    "mandate",
    "political_group",
    "membership",
    "vote_event",
    "individual_vote",
}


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
    """Crée ou met à jour le schéma en appliquant les migrations Alembic (db/migrations)."""
    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    is_sqlite = engine.dialect.name == "sqlite"
    with engine.connect() as connection:
        if is_sqlite:
            # Reconstruire une table (seule façon de la modifier sous SQLite) échoue
            # si les clés étrangères sont vérifiées pendant la copie.
            connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
        try:
            tables = set(inspect(connection).get_table_names())
            config.attributes["connection"] = connection
            if "alembic_version" not in tables and tables:
                _stamp_pre_alembic_database(config, tables)
            command.upgrade(config, "head")
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            if is_sqlite:
                connection.exec_driver_sql("PRAGMA foreign_keys=ON")


def _stamp_pre_alembic_database(config: Config, tables: set[str]) -> None:
    """Base créée à l'étape 1, avant Alembic : on la marque comme étant au schéma initial."""
    missing = STAGE_1_TABLES - tables
    if missing:
        raise RuntimeError(
            "Base existante sans suivi Alembic et qui ne correspond pas au schéma de l'étape 1 "
            f"(tables manquantes : {', '.join(sorted(missing))}). Repartez d'une base vide."
        )
    command.stamp(config, INITIAL_REVISION)
