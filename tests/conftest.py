"""Outils partagés par les tests : lecture des extraits réels et base SQLite en mémoire."""

from __future__ import annotations

import json
import os
import zipfile
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from db.session import get_engine, init_db
from ingestion import fr_assemblee

FIXTURES_DIR = Path(__file__).parent / "fixtures"


def load_fixture(name: str) -> dict:
    """Charge un extrait JSON réel du portail (voir tests/fixtures/)."""
    return json.loads((FIXTURES_DIR / name).read_text(encoding="utf-8"))


# Par défaut, SQLite en mémoire. Avec TEST_DATABASE_URL (ex. une base PostgreSQL jetable en CI),
# chaque test repart d'un schéma vide sur cette base. ATTENTION : la base est entièrement vidée.
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")


@pytest.fixture
def session() -> Iterator[Session]:
    engine = get_engine(TEST_DATABASE_URL or "sqlite://")
    if TEST_DATABASE_URL:
        with engine.begin() as connection:
            connection.exec_driver_sql("DROP SCHEMA public CASCADE")
            connection.exec_driver_sql("CREATE SCHEMA public")
    init_db(engine)
    with Session(engine) as db_session:
        yield db_session
    engine.dispose()


def write_archives(
    directory: Path,
    transform_scrutin: Callable[[dict], dict] | None = None,
    drop_dossiers: frozenset[str] = frozenset(),
    drop_reports: frozenset[str] = frozenset(),
) -> Path:
    """Reconstitue des archives ZIP au format du portail à partir des extraits.

    `transform_scrutin`, `drop_dossiers` et `drop_reports` simulent une correction de
    la source (ex. un vote retiré, un dossier ou un compte rendu supprimé).
    """
    sources = fr_assemblee.source_files(fr_assemblee.DEFAULT_LEGISLATURE)
    with zipfile.ZipFile(directory / sources.actors_filename, "w") as archive:
        for path in sorted(FIXTURES_DIR.glob("acteur_*.json")):
            archive.write(path, f"json/acteur/{path.name.removeprefix('acteur_')}")
        for path in sorted(FIXTURES_DIR.glob("organe_*.json")):
            archive.write(path, f"json/organe/{path.name.removeprefix('organe_')}")
    with zipfile.ZipFile(directory / sources.dossiers_filename, "w") as archive:
        for path in sorted(FIXTURES_DIR.glob("dossier_*.json")):
            if path.stem.removeprefix("dossier_") in drop_dossiers:
                continue
            archive.write(path, f"json/dossierParlementaire/{path.name.removeprefix('dossier_')}")
        for path in sorted(FIXTURES_DIR.glob("document_*.json")):
            archive.write(path, f"json/document/{path.name.removeprefix('document_')}")
    with zipfile.ZipFile(directory / sources.debates_filename, "w") as archive:
        for path in sorted(FIXTURES_DIR.glob("compterendu_*.xml")):
            uid = path.stem.removeprefix("compterendu_")
            if uid not in drop_reports:
                archive.write(path, f"xml/compteRendu/{uid}.xml")
    with zipfile.ZipFile(directory / sources.votes_filename, "w") as archive:
        for path in sorted(FIXTURES_DIR.glob("scrutin_*.json")):
            doc = load_fixture(path.name)
            if transform_scrutin is not None:
                doc = transform_scrutin(doc)
            archive.writestr(f"json/{path.name.removeprefix('scrutin_')}", json.dumps(doc, ensure_ascii=False))
    return directory


@pytest.fixture
def raw_dir(tmp_path: Path) -> Path:
    return write_archives(tmp_path)
