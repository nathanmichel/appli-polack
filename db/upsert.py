"""Insertion « ou mise à jour » (upsert), compatible SQLite et PostgreSQL.

Les deux moteurs acceptent `INSERT … ON CONFLICT (…) DO UPDATE`, ce qui rend
l'import idempotent : relancé, il met à jour les lignes existantes au lieu
de les dupliquer.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from typing import Any

from sqlalchemy import ColumnElement, delete, select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session

from models.schema import Base

SOURCE_KEY = ("parliament_id", "source_id")
CHUNK_SIZE = 5_000

_INSERTS = {"sqlite": sqlite.insert, "postgresql": postgresql.insert}


def chunked(items: Sequence[Any], size: int) -> Iterator[Sequence[Any]]:
    for start in range(0, len(items), size):
        yield items[start : start + size]


def upsert(
    session: Session,
    model: type[Base],
    rows: Sequence[Mapping[str, Any]],
    conflict_columns: Sequence[str] = SOURCE_KEY,
) -> int:
    """Insère ou met à jour `rows` ; renvoie le nombre de lignes traitées."""
    if not rows:
        return 0
    dialect = session.get_bind().dialect.name
    insert = _INSERTS.get(dialect)
    if insert is None:
        raise ValueError(f"Moteur de base non pris en charge pour l'upsert : {dialect}")

    # Une même clé deux fois dans un lot ferait échouer PostgreSQL ; on garde la dernière.
    unique_rows = list({tuple(row[c] for c in conflict_columns): row for row in rows}.values())
    columns = list(unique_rows[0])
    update_columns = [column for column in columns if column not in conflict_columns]

    # Instruction unique sur la table (mode Core), exécutée sur la liste complète des lignes :
    # SQLAlchemy la regroupe lui-même en « INSERT … VALUES (…), (…) » par paquets
    # (« insertmanyvalues »). En mode ORM, il retirait les valeurs nulles et ne regroupait que
    # les lignes consécutives de même forme : vers une base distante, cela faisait un
    # aller-retour réseau par ligne ou presque (import de plus de 45 minutes).
    statement = insert(model.__table__)
    statement = statement.on_conflict_do_update(
        index_elements=list(conflict_columns),
        set_={column: statement.excluded[column] for column in update_columns},
    )
    full_rows = [{column: row[column] for column in columns} for row in unique_rows]
    for chunk in chunked(full_rows, CHUNK_SIZE):
        session.execute(statement, list(chunk))
    return len(unique_rows)


def prune(
    session: Session,
    model: type[Base],
    parliament_id: int,
    keep: set[str],
    *scope: ColumnElement[bool],
) -> int:
    """Supprime les lignes du périmètre `scope` dont le source_id n'est plus dans la source.

    Sans cela, une ligne retirée ou corrigée en amont (un vote supprimé d'un scrutin,
    une appartenance rectifiée) resterait en base à chaque réimport.
    """
    existing = session.scalars(select(model.source_id).where(model.parliament_id == parliament_id, *scope))
    stale = [source_id for source_id in existing if source_id not in keep]
    for chunk in chunked(stale, 900):
        session.execute(delete(model).where(model.parliament_id == parliament_id, model.source_id.in_(chunk)))
    return len(stale)


def source_id_map(
    session: Session,
    model: type[Base],
    parliament_id: int,
    source_ids: Sequence[str] | None = None,
) -> dict[str, int]:
    """Renvoie {source_id: id interne} pour un parlement (éventuellement filtré)."""
    query = select(model.source_id, model.id).where(model.parliament_id == parliament_id)
    if source_ids is None:
        return {source_id: id_ for source_id, id_ in session.execute(query)}
    mapping: dict[str, int] = {}
    for chunk in chunked(list(source_ids), 900):
        mapping.update({source_id: id_ for source_id, id_ in session.execute(query.where(model.source_id.in_(chunk)))})
    return mapping
