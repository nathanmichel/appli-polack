"""Importe députés, groupes et scrutins de l'Assemblée nationale dans la base.

Usage :
    uv run python -m scripts.import_fr_assemblee [--legislature 17] [--db-url URL]
                                                 [--data-dir data/raw] [--offline] [--verbose]
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from dataclasses import asdict
from pathlib import Path

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from db.session import get_engine, init_db
from ingestion import fr_assemblee

logger = logging.getLogger("import_fr_assemblee")

STAT_LABELS = {
    "members": "Députés",
    "mandates": "Mandats de député",
    "groups": "Groupes politiques",
    "memberships": "Appartenances à un groupe",
    "skipped_memberships": "Appartenances ignorées (groupe inconnu)",
    "vote_events": "Scrutins",
    "individual_votes": "Votes nominatifs",
    "resolved_group_refs": "Votes au groupe retrouvé par date (PO0)",
    "unresolved_groups": "Votes sans groupe",
    "unknown_members": "Votes ignorés (député inconnu)",
    "duplicate_votes": "Votes en double ignorés",
    "dossiers": "Dossiers législatifs",
    "dossier_steps": "Étapes de dossiers",
    "documents": "Documents",
    "document_authors": "Auteurs, rapporteurs et cosignataires",
    "withdrawn_cosignatures": "Cosignatures retirées (ignorées)",
    "links_source": "Scrutins rattachés : référence publiée",
    "links_seance": "Scrutins rattachés : séance",
    "links_seance_titre": "Scrutins rattachés : séance et titre",
    "unlinked_vote_events": "Scrutins sans dossier",
    "sittings": "Séances (comptes rendus)",
    "agenda_items": "Points d'ordre du jour",
    "linked_agenda_items": "Textes discutés rattachés à un dossier",
    "speeches": "Paragraphes de compte rendu",
    "pruned_rows": "Lignes supprimées (disparues de la source)",
}


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--legislature", default=fr_assemblee.DEFAULT_LEGISLATURE, help="numéro de législature")
    parser.add_argument("--db-url", help="URL SQLAlchemy (défaut : $DATABASE_URL ou sqlite:///data/parlement.db)")
    parser.add_argument("--data-dir", type=Path, default=Path("data/raw"), help="cache des archives téléchargées")
    parser.add_argument("--offline", action="store_true", help="n'utilise que les archives déjà en cache")
    parser.add_argument("--verbose", action="store_true", help="journal détaillé")
    return parser.parse_args(argv)


def refresh_statistics(engine: Engine) -> None:
    """Met à jour les statistiques du planificateur PostgreSQL après l'import.

    Sans elles, juste après un gros import, PostgreSQL choisit de mauvais plans : la fiche
    d'un député passait de 15 ms à plus de 7 s dans l'API.
    """
    if engine.dialect.name != "postgresql":
        return
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        connection.exec_driver_sql("ANALYZE")
    logger.info("Statistiques PostgreSQL mises à jour (ANALYZE)")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s : %(message)s",
        datefmt="%H:%M:%S",
    )
    engine = get_engine(args.db_url)
    init_db(engine)
    started = time.monotonic()
    try:
        with Session(engine) as session:
            stats = fr_assemblee.import_all(
                session, args.data_dir, legislature=args.legislature, offline=args.offline
            )
        refresh_statistics(engine)
    except Exception:
        logger.exception("Échec de l'import")
        return 1
    finally:
        engine.dispose()

    logger.info("Import terminé en %.0f s :", time.monotonic() - started)
    for name, value in asdict(stats).items():
        logger.info("  %-42s %9d", STAT_LABELS.get(name, name), value)
    return 0


if __name__ == "__main__":
    sys.exit(main())
