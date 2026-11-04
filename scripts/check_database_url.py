"""Vérifie le format de DATABASE_URL avant toute connexion, sans jamais afficher le mot de passe.

Usage (utilisé par le workflow de mise à jour) :
    DATABASE_URL=… uv run python -m scripts.check_database_url
"""

from __future__ import annotations

import os
import sys

from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

EXPECTED_DRIVER = "postgresql+psycopg"
EXAMPLE = "postgresql+psycopg://utilisateur:motdepasse@hôte:port/base?sslmode=require"


def problems(url_text: str) -> list[str]:
    """Liste les défauts de l'URL (vide si elle est utilisable)."""
    if not url_text:
        return ["le secret DATABASE_URL est absent ou vide (Settings > Secrets and variables > Actions)."]
    try:
        url = make_url(url_text)
    except ArgumentError:
        return [f"l'adresse n'est pas lisible ; format attendu : {EXAMPLE}"]
    found = []
    if url.drivername != EXPECTED_DRIVER:
        found.append(f"elle doit commencer par « {EXPECTED_DRIVER}:// » (trouvé : « {url.drivername}:// »).")
    if not url.host or "@" in url.host:
        found.append(
            "l'hôte est mal lu : le mot de passe ou l'utilisateur contient probablement « @ » "
            "(à écrire %40), ou un autre caractère spécial à encoder (: → %3A, / → %2F, # → %23)."
        )
    if url.port is None:
        found.append("le port manque après l'hôte (« hôte:port »).")
    if not url.database:
        found.append("le nom de la base manque (« …/nom_de_la_base »).")
    if not url.username or not url.password:
        found.append("l'utilisateur ou le mot de passe manque (« utilisateur:motdepasse@… »).")
    return found


def main() -> int:
    url_text = os.environ.get("DATABASE_URL", "").strip()
    found = problems(url_text)
    if found:
        for problem in found:
            print(f"::error::DATABASE_URL : {problem}")
        return 1
    url = make_url(url_text)
    print(f"DATABASE_URL correcte : hôte {url.host}, port {url.port}, base {url.database}, utilisateur {url.username}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
