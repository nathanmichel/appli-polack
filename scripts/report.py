"""Affiche un résumé chiffré de la base et le détail de quelques scrutins par groupe.

Usage :
    uv run python -m scripts.report [--db-url URL] [--scrutin VTANR5L17V499 ...]

Sans --scrutin, trois exemples sont choisis : le scrutin le plus récent, celui
qui a réuni le plus de votants, et un scrutin où le groupe publié était PO0.
"""

from __future__ import annotations

import argparse
import sys

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from db.session import get_engine
from models.schema import (
    IndividualVote,
    Legislature,
    Mandate,
    Member,
    Membership,
    Parliament,
    PoliticalGroup,
    VoteEvent,
    VotePosition,
)

TABLES = (
    ("Parlements", Parliament),
    ("Législatures", Legislature),
    ("Députés", Member),
    ("Mandats", Mandate),
    ("Groupes politiques", PoliticalGroup),
    ("Appartenances", Membership),
    ("Scrutins", VoteEvent),
    ("Votes nominatifs", IndividualVote),
)
POSITIONS = (VotePosition.FOR, VotePosition.AGAINST, VotePosition.ABSTENTION, VotePosition.NOT_VOTING)
OFFICIAL_COUNTS = (
    VoteEvent.count_for,
    VoteEvent.count_against,
    VoteEvent.count_abstention,
    VoteEvent.count_not_voting,
)
PO0_EXAMPLE = "VTANR5L17V499"


def _count_by_position(position: VotePosition):  # noqa: ANN202 (expression SQLAlchemy)
    return func.sum(case((IndividualVote.position == position, 1), else_=0))


def print_summary(session: Session) -> None:
    print("=== Contenu de la base ===")
    for label, model in TABLES:
        print(f"  {label:<22} {session.scalar(select(func.count()).select_from(model)):>10,}".replace(",", " "))
    first, last = session.execute(select(func.min(VoteEvent.date), func.max(VoteEvent.date))).one()
    print(f"  Scrutins du {first} au {last}")
    in_office = session.scalar(select(func.count()).select_from(Mandate).where(Mandate.end_date.is_(None)))
    print(f"  Députés en fonction    {in_office:>10}")


def print_consistency(session: Session) -> None:
    """Compare, scrutin par scrutin, les décomptes officiels aux votes nominatifs importés."""
    nominal = (
        select(IndividualVote.vote_event_id, *(_count_by_position(p).label(p.value) for p in POSITIONS))
        .group_by(IndividualVote.vote_event_id)
        .subquery()
    )
    rows = session.execute(
        select(VoteEvent.source_id, *OFFICIAL_COUNTS, *(nominal.c[p.value] for p in POSITIONS)).outerjoin(
            nominal, nominal.c.vote_event_id == VoteEvent.id
        )
    ).all()
    mismatches = {label: 0 for label in ("pour", "contre", "abstention", "non-votant")}
    for row in rows:
        for index, label in enumerate(mismatches):
            if (row[1 + index] or 0) != (row[5 + index] or 0):
                mismatches[label] += 1
    without_group = session.scalar(
        select(func.count()).select_from(IndividualVote).where(IndividualVote.group_id.is_(None))
    )
    print("\n=== Cohérence : décompte officiel vs votes nominatifs ===")
    print(f"  Scrutins contrôlés : {len(rows)}")
    for label, count in mismatches.items():
        print(f"  Scrutins dont le total « {label} » diffère : {count}")
    print(f"  Votes nominatifs sans groupe : {without_group}")


def default_examples(session: Session) -> list[str]:
    latest = session.scalar(
        select(VoteEvent.source_id).order_by(VoteEvent.date.desc().nulls_last(), VoteEvent.number.desc().nulls_last())
    )
    largest = session.scalar(
        select(VoteEvent.source_id).order_by(VoteEvent.voters.desc().nulls_last(), VoteEvent.date.desc().nulls_last())
    )
    examples = [latest, largest, PO0_EXAMPLE]
    return list(dict.fromkeys(e for e in examples if e))


def print_vote_event(session: Session, source_id: str) -> None:
    event = session.scalar(select(VoteEvent).where(VoteEvent.source_id == source_id))
    if event is None:
        print(f"\nScrutin {source_id} introuvable.")
        return
    print(f"\n=== Scrutin n° {event.number} du {event.date} ({event.source_id}) — {event.vote_type} ===")
    print(f"  {event.title}")
    print(
        f"  Résultat : {event.result} | votants {event.voters}, exprimés {event.expressed}, "
        f"majorité requise {event.required_majority}"
    )
    print(
        f"  Décompte officiel : pour {event.count_for}, contre {event.count_against}, "
        f"abstention {event.count_abstention}, non-votants {event.count_not_voting}"
    )
    rows = session.execute(
        select(
            func.coalesce(PoliticalGroup.short_name, "(sans groupe)"),
            *(_count_by_position(p) for p in POSITIONS),
            func.count(),
        )
        .select_from(IndividualVote)
        .outerjoin(PoliticalGroup, PoliticalGroup.id == IndividualVote.group_id)
        .where(IndividualVote.vote_event_id == event.id)
        .group_by(PoliticalGroup.id, PoliticalGroup.short_name)
        .order_by(func.count().desc())
    ).all()
    print(f"  {'Groupe':<10} {'Pour':>6} {'Contre':>7} {'Abst.':>6} {'NV':>4} {'Total':>6}")
    totals = [0] * 5
    for name, *values in rows:
        totals = [t + (v or 0) for t, v in zip(totals, values)]
        print(f"  {name:<10} {values[0]:>6} {values[1]:>7} {values[2]:>6} {values[3]:>4} {values[4]:>6}")
    print(f"  {'Total':<10} {totals[0]:>6} {totals[1]:>7} {totals[2]:>6} {totals[3]:>4} {totals[4]:>6}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--db-url", help="URL SQLAlchemy (défaut : $DATABASE_URL ou sqlite:///data/parlement.db)")
    parser.add_argument("--scrutin", action="append", help="identifiant de scrutin à détailler (répétable)")
    args = parser.parse_args(argv)

    engine = get_engine(args.db_url)
    with Session(engine) as session:
        print_summary(session)
        print_consistency(session)
        for source_id in args.scrutin or default_examples(session):
            print_vote_event(session, source_id)
    engine.dispose()
    return 0


if __name__ == "__main__":
    sys.exit(main())
