"""Tests de l'upsert générique et de la suppression des lignes disparues de la source."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.upsert import prune, upsert
from models.schema import Member, Parliament


def _parliament(session: Session) -> int:
    upsert(session, Parliament, [{"code": "XX", "name": "Test"}], conflict_columns=("code",))
    return session.scalar(select(Parliament.id).where(Parliament.code == "XX"))


def _member(parliament_id: int, source_id: str, last_name: str) -> dict:
    return {"parliament_id": parliament_id, "source_id": source_id, "first_name": "A", "last_name": last_name}


def test_upsert_updates_existing_row_instead_of_duplicating(session: Session) -> None:
    pid = _parliament(session)
    upsert(session, Member, [_member(pid, "M1", "Avant")])

    upsert(session, Member, [_member(pid, "M1", "Après")])

    assert session.scalars(select(Member.last_name)).all() == ["Après"]


def test_upsert_keeps_last_row_when_a_key_repeats_in_one_batch(session: Session) -> None:
    pid = _parliament(session)

    processed = upsert(session, Member, [_member(pid, "M1", "Premier"), _member(pid, "M1", "Dernier")])

    assert processed == 1
    assert session.scalars(select(Member.last_name)).all() == ["Dernier"]


def test_prune_deletes_only_rows_absent_from_source(session: Session) -> None:
    pid = _parliament(session)
    upsert(session, Member, [_member(pid, "M1", "Garde"), _member(pid, "M2", "Supprimé")])

    removed = prune(session, Member, pid, keep={"M1"})

    assert removed == 1
    assert session.scalars(select(Member.source_id)).all() == ["M1"]
