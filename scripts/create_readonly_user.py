"""Crée (ou met à jour) l'utilisateur PostgreSQL en lecture seule utilisé par l'API.

À lancer avec l'utilisateur administrateur de la base (celui de l'import) :
    DATABASE_URL=postgresql+psycopg://avnadmin:…@hôte:port/appli_polack?sslmode=require \\
    READONLY_PASSWORD=… uv run python -m scripts.create_readonly_user [--user polack_api]

L'utilisateur obtient la lecture de toutes les tables, y compris celles que créeront les
migrations futures (privilèges par défaut), et rien d'autre. Le mot de passe n'est jamais affiché.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys

from psycopg import sql
from sqlalchemy.engine import make_url

from db.session import get_engine

logger = logging.getLogger("create_readonly_user")

DEFAULT_USER = "polack_api"
MIN_PASSWORD_LENGTH = 16


def statements(user: str, database: str, password: str, exists: bool) -> list[sql.Composed]:
    role = sql.Identifier(user)
    create_or_alter = "ALTER ROLE {} WITH LOGIN PASSWORD {}" if exists else "CREATE ROLE {} WITH LOGIN PASSWORD {}"
    return [
        sql.SQL(create_or_alter).format(role, sql.Literal(password)),
        sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(sql.Identifier(database), role),
        sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(role),
        sql.SQL("GRANT SELECT ON ALL TABLES IN SCHEMA public TO {}").format(role),
        # Tables créées plus tard par l'administrateur (nouvelles migrations) : lecture aussi.
        sql.SQL("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO {}").format(role),
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--user", default=DEFAULT_USER, help=f"nom de l'utilisateur (défaut : {DEFAULT_USER})")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    url_text = os.environ.get("DATABASE_URL", "")
    password = os.environ.get("READONLY_PASSWORD", "")
    if not url_text.startswith("postgresql"):
        logger.error("DATABASE_URL doit désigner la base PostgreSQL (utilisateur administrateur).")
        return 1
    if len(password) < MIN_PASSWORD_LENGTH:
        logger.error("READONLY_PASSWORD doit contenir au moins %d caractères.", MIN_PASSWORD_LENGTH)
        return 1

    database = make_url(url_text).database or ""
    engine = get_engine(url_text)
    with engine.begin() as connection:
        exists = connection.exec_driver_sql("SELECT 1 FROM pg_roles WHERE rolname = %s", (args.user,)).scalar()
        cursor = connection.connection.dbapi_connection.cursor()
        for statement in statements(args.user, database, password, bool(exists)):
            cursor.execute(statement)
        cursor.close()
    engine.dispose()
    action = "mis à jour" if exists else "créé"
    logger.info("Utilisateur « %s » %s, en lecture seule sur la base « %s ».", args.user, action, database)
    return 0


if __name__ == "__main__":
    sys.exit(main())
