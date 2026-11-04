"""Affiche un résumé chiffré de la base, des contrôles de cohérence et des exemples à vérifier.

Usage :
    uv run python -m scripts.report [--db-url URL] [--scrutin VTANR5L17V499 ...]
                                    [--dossier DLR5L17N54629 ...] [--sample-size 20]

Sans --scrutin ni --dossier, des exemples sont choisis : le scrutin le plus
récent, celui qui a réuni le plus de votants, un scrutin où le groupe publié
était PO0 ; le dossier du PLFSS 2026, le dossier promulgué qui compte le plus
de scrutins, et le dossier du scrutin le plus récent.
"""

from __future__ import annotations

import argparse
import random
import sys
from typing import Any

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from db.session import get_engine
from models.schema import (
    AgendaItem,
    Document,
    DocumentAuthor,
    Dossier,
    DossierStep,
    IndividualVote,
    Legislature,
    LinkMethod,
    Mandate,
    Member,
    Membership,
    Parliament,
    PoliticalGroup,
    Sitting,
    Speech,
    SpeechKind,
    SubjectKind,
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
    ("Dossiers législatifs", Dossier),
    ("Étapes de dossiers", DossierStep),
    ("Documents", Document),
    ("Auteurs et cosignataires", DocumentAuthor),
    ("Séances (comptes rendus)", Sitting),
    ("Points d'ordre du jour", AgendaItem),
    ("Paragraphes de compte rendu", Speech),
)
POSITIONS = (VotePosition.FOR, VotePosition.AGAINST, VotePosition.ABSTENTION, VotePosition.NOT_VOTING)
OFFICIAL_COUNTS = (
    VoteEvent.count_for,
    VoteEvent.count_against,
    VoteEvent.count_abstention,
    VoteEvent.count_not_voting,
)
LINK_LABELS = {
    LinkMethod.SOURCE: "référence publiée",
    LinkMethod.SITTING: "séance (un seul dossier)",
    LinkMethod.SITTING_TITLE: "séance départagée par le titre",
    None: "sans dossier",
}
PO0_EXAMPLE = "VTANR5L17V499"
PLFSS_2026_VOTE = "VTANR5L17V4696"
SAMPLE_SEED = 17
MAX_WHOLE_VOTES_SHOWN = 2
TOP_SPEAKERS = 10
EXCERPT_SPEECHES = 6
EXCERPT_LENGTH = 160


def _fmt(number: int) -> str:
    return f"{number:,}".replace(",", " ")


def _count_by_position(position: VotePosition):  # noqa: ANN202 (expression SQLAlchemy)
    return func.sum(case((IndividualVote.position == position, 1), else_=0))


def print_summary(session: Session) -> None:
    print("=== Contenu de la base ===")
    for label, model in TABLES:
        print(f"  {label:<26} {_fmt(session.scalar(select(func.count()).select_from(model))):>10}")
    first, last = session.execute(select(func.min(VoteEvent.date), func.max(VoteEvent.date))).one()
    print(f"  Scrutins du {first} au {last}")
    in_office = session.scalar(select(func.count()).select_from(Mandate).where(Mandate.end_date.is_(None)))
    print(f"  Députés en fonction        {in_office:>10}")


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


def print_links(session: Session) -> None:
    total = session.scalar(select(func.count()).select_from(VoteEvent))
    print("\n=== Rattachement des scrutins à un dossier ===")
    for method, count in session.execute(
        select(VoteEvent.dossier_link_method, func.count()).group_by(VoteEvent.dossier_link_method)
    ):
        print(f"  {LINK_LABELS[method]:<32} {_fmt(count):>6}  ({100 * count / total:.1f} %)")
    print("\n=== Nature des scrutins ===")
    for kind, count in session.execute(
        select(VoteEvent.subject_kind, func.count()).group_by(VoteEvent.subject_kind).order_by(func.count().desc())
    ):
        print(f"  {kind.value if kind else '?':<12} {_fmt(count):>6}")


def print_title_link_sample(session: Session, size: int) -> None:
    """Rattachements « par le titre » tirés au hasard (graine fixe) pour vérification manuelle."""
    rows = session.execute(
        select(VoteEvent.number, VoteEvent.title, Dossier.title)
        .join(Dossier, Dossier.id == VoteEvent.dossier_id)
        .where(VoteEvent.dossier_link_method == LinkMethod.SITTING_TITLE)
        .order_by(VoteEvent.number)
    ).all()
    sample = sorted(random.Random(SAMPLE_SEED).sample(rows, min(size, len(rows))))
    print(f"\n=== {len(sample)} rattachements « séance + titre » à vérifier (sur {len(rows)}) ===")
    for number, vote_title, dossier_title in sample:
        print(f"  n° {number} : {vote_title[:110]}")
        print(f"      → {dossier_title[:110]}")


def _speaking(where: Any = None):  # noqa: ANN202 (requête SQLAlchemy)
    """Prises de parole « de fond » : hors président de séance, hors interruptions et procédure."""
    query = select(Speech).where(Speech.kind == SpeechKind.SPEECH, Speech.presiding.is_(False))
    return query.where(where) if where is not None else query


def print_debates(session: Session) -> None:
    print("\n=== Comptes rendus de séance ===")
    for kind, count, chars in session.execute(
        select(Speech.kind, func.count(), func.sum(func.length(Speech.text))).group_by(Speech.kind)
    ):
        print(f"  {kind.value:<16} {_fmt(count):>9} paragraphes, {_fmt(chars or 0):>12} caractères")
    roots = session.execute(
        select(AgendaItem.dossier_link_method, func.count())
        .where(AgendaItem.parent_id.is_(None), AgendaItem.code.like("TITRE_TEXTE%"))
        .group_by(AgendaItem.dossier_link_method)
    ).all()
    total = sum(count for _method, count in roots)
    print(f"  Textes discutés (points racines) : {total}")
    for method, count in roots:
        print(f"    {LINK_LABELS[method]:<32} {count:>5}  ({100 * count / total:.1f} %)")
    unmatched_votes = session.scalar(
        select(func.count()).select_from(VoteEvent).where(VoteEvent.sitting_id.is_(None))
    )
    print(f"  Scrutins sans compte rendu de séance : {unmatched_votes}")

    speeches = _speaking().subquery()
    print("\n  Députés qui interviennent le plus (prises de parole de fond) :")
    for name, group, count, chars in session.execute(
        select(
            speeches.c.speaker_name,
            func.max(PoliticalGroup.short_name),
            func.count(),
            func.sum(func.length(speeches.c.text)),
        )
        .outerjoin(PoliticalGroup, PoliticalGroup.id == speeches.c.group_id)
        .where(speeches.c.member_id.is_not(None))
        .group_by(speeches.c.member_id, speeches.c.speaker_name)
        .order_by(func.count().desc())
        .limit(TOP_SPEAKERS)
    ):
        print(f"    {name:<32} {group or '?':<8} {_fmt(count):>6} interventions, {_fmt(chars):>10} caractères")


def print_dossier_debate(session: Session, dossier_id: int) -> None:
    """Parole par groupe sur un dossier, et extrait des explications de vote."""
    in_dossier = Speech.agenda_item_id.in_(select(AgendaItem.id).where(AgendaItem.dossier_id == dossier_id))
    rows = session.execute(
        select(
            func.coalesce(PoliticalGroup.short_name, "(hors groupe)"),
            func.sum(case((Speech.kind == SpeechKind.SPEECH, 1), else_=0)),
            func.sum(case((Speech.kind == SpeechKind.SPEECH, func.length(Speech.text)), else_=0)),
            func.sum(case((Speech.kind == SpeechKind.INTERRUPTION, 1), else_=0)),
        )
        .outerjoin(PoliticalGroup, PoliticalGroup.id == Speech.group_id)
        .where(in_dossier, Speech.presiding.is_(False))
        # Par sigle : un même groupe peut avoir deux identifiants successifs (ex. UDR en 2025).
        .group_by(PoliticalGroup.short_name)
        .order_by(func.sum(case((Speech.kind == SpeechKind.SPEECH, func.length(Speech.text)), else_=0)).desc())
    ).all()
    if not rows:
        print("  Débats : aucun point d'ordre du jour rattaché.")
        return
    total_chars = sum(chars or 0 for _g, _n, chars, _i in rows) or 1
    print(f"  Débats (hors présidence) :\n    {'Groupe':<14} {'Interv.':>7} {'Part':>7} {'Interruptions':>13}")
    for group, count, chars, interruptions in rows:
        print(f"    {group:<14} {count or 0:>7} {100 * (chars or 0) / total_chars:>5.1f} % {interruptions or 0:>13}")
    explanations = session.execute(
        _speaking(in_dossier)
        .join(AgendaItem, AgendaItem.id == Speech.agenda_item_id)
        .where(AgendaItem.title.ilike("%xplications de vote%"))
        .order_by(Speech.sitting_id.desc(), Speech.position)
        .limit(EXCERPT_SPEECHES)
    ).scalars().all()
    if explanations:
        print("  Extrait des explications de vote :")
        groups = dict(session.execute(select(PoliticalGroup.id, PoliticalGroup.short_name)).all())
        for speech in explanations:
            excerpt = speech.text.replace("\n", " ")[:EXCERPT_LENGTH]
            group = groups.get(speech.group_id, "—")
            name = speech.speaker_name or "?"
            label = name if name.endswith(f"({group})") else f"{name} ({group})"
            print(f"    {label} : « {excerpt}… »")


def default_vote_examples(session: Session) -> list[str]:
    latest = session.scalar(
        select(VoteEvent.source_id).order_by(VoteEvent.date.desc().nulls_last(), VoteEvent.number.desc().nulls_last())
    )
    largest = session.scalar(
        select(VoteEvent.source_id).order_by(VoteEvent.voters.desc().nulls_last(), VoteEvent.date.desc().nulls_last())
    )
    return list(dict.fromkeys(e for e in (latest, largest, PO0_EXAMPLE) if e))


def default_dossier_examples(session: Session) -> list[str]:
    plfss = session.scalar(
        select(Dossier.source_id)
        .join(VoteEvent, VoteEvent.dossier_id == Dossier.id)
        .where(VoteEvent.source_id == PLFSS_2026_VOTE)
    )
    busiest_promulgated = session.scalar(
        select(Dossier.source_id)
        .join(VoteEvent, VoteEvent.dossier_id == Dossier.id)
        .where(Dossier.promulgation_date.is_not(None))
        .group_by(Dossier.id, Dossier.source_id)
        .order_by(func.count().desc())
    )
    latest = session.scalar(
        select(Dossier.source_id)
        .join(VoteEvent, VoteEvent.dossier_id == Dossier.id)
        .order_by(VoteEvent.date.desc().nulls_last(), VoteEvent.number.desc().nulls_last())
    )
    return list(dict.fromkeys(e for e in (plfss, busiest_promulgated, latest) if e))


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


def _root_steps_with_start_date(session: Session, dossier_id: int) -> list[tuple[str | None, str, object]]:
    """Étapes racines du parcours, datées par la première date de leur branche.

    La source ne date que les sous-étapes (dépôt, commission, séance…), pas les lectures.
    """
    steps = session.execute(
        select(DossierStep.id, DossierStep.parent_id, DossierStep.label, DossierStep.code, DossierStep.date)
        .where(DossierStep.dossier_id == dossier_id)
        .order_by(DossierStep.id)
    ).all()
    parent = {step.id: step.parent_id for step in steps}

    def root_of(step_id: int) -> int:
        while parent[step_id] is not None:
            step_id = parent[step_id]
        return step_id

    start: dict[int, object] = {}
    for step in steps:
        if step.date is not None:
            root = root_of(step.id)
            start[root] = min(start.get(root, step.date), step.date)
    roots = [step for step in steps if step.parent_id is None]
    return sorted(
        ((step.label, step.code, start.get(step.id)) for step in roots),
        key=lambda item: (item[2] is None, str(item[2])),
    )


def print_dossier(session: Session, source_id: str) -> None:
    dossier = session.scalar(select(Dossier).where(Dossier.source_id == source_id))
    if dossier is None:
        print(f"\nDossier {source_id} introuvable.")
        return
    print(f"\n### Dossier {dossier.source_id} — {dossier.title}")
    print(f"  Procédure : {dossier.procedure} | dernière étape : {dossier.last_step_code} le {dossier.last_step_date}")
    print(f"  Promulgation : {dossier.promulgation_date or 'non'}")
    authors = session.execute(
        select(DocumentAuthor.role, func.count(func.distinct(DocumentAuthor.actor_source_id)))
        .join(Document, Document.id == DocumentAuthor.document_id)
        .where(Document.dossier_id == dossier.id)
        .group_by(DocumentAuthor.role)
    ).all()
    print("  Auteurs : " + ", ".join(f"{role} {count}" for role, count in authors))
    print("  Parcours (date de début de chaque étape) :")
    for label, code, date in _root_steps_with_start_date(session, dossier.id):
        print(f"    {date or '—'!s:<10}  {label or code}")
    kinds = session.execute(
        select(VoteEvent.subject_kind, func.count())
        .where(VoteEvent.dossier_id == dossier.id)
        .group_by(VoteEvent.subject_kind)
        .order_by(func.count().desc())
    ).all()
    print("  Scrutins rattachés : " + (", ".join(f"{k.value} {n}" for k, n in kinds) or "aucun"))
    print_dossier_debate(session, dossier.id)
    whole_votes = session.scalars(
        select(VoteEvent.source_id)
        .where(VoteEvent.dossier_id == dossier.id, VoteEvent.subject_kind == SubjectKind.WHOLE)
        .order_by(VoteEvent.date.desc().nulls_last())
        .limit(MAX_WHOLE_VOTES_SHOWN)
    ).all()
    for vote in whole_votes:
        print_vote_event(session, vote)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--db-url", help="URL SQLAlchemy (défaut : $DATABASE_URL ou sqlite:///data/parlement.db)")
    parser.add_argument("--scrutin", action="append", help="identifiant de scrutin à détailler (répétable)")
    parser.add_argument("--dossier", action="append", help="identifiant de dossier à détailler (répétable)")
    parser.add_argument("--sample-size", type=int, default=20, help="rattachements « par le titre » à afficher")
    args = parser.parse_args(argv)
    show_defaults = not (args.scrutin or args.dossier)

    engine = get_engine(args.db_url)
    with Session(engine) as session:
        print_summary(session)
        print_consistency(session)
        print_links(session)
        print_title_link_sample(session, args.sample_size)
        print_debates(session)
        for source_id in args.scrutin or (default_vote_examples(session) if show_defaults else []):
            print_vote_event(session, source_id)
        for source_id in args.dossier or (default_dossier_examples(session) if show_defaults else []):
            print_dossier(session, source_id)
    engine.dispose()
    return 0


if __name__ == "__main__":
    sys.exit(main())
