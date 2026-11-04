"""Briques communes aux services : références, résumés de scrutins, vote par groupe, pagination."""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from collections.abc import Iterable, Sequence
from typing import Any, TypeVar

from fastapi import HTTPException
from sqlalchemy import Select, case, func, select
from sqlalchemy.orm import Session

from api import schemas
from models.schema import (
    Dossier,
    IndividualVote,
    Legislature,
    Member,
    Membership,
    PoliticalGroup,
    SubjectKind,
    VoteEvent,
    VotePosition,
)

T = TypeVar("T")

AN_URL = "https://www.assemblee-nationale.fr/dyn"
IMPORTANT_KINDS = (SubjectKind.WHOLE, SubjectKind.MOTION)
POSITION_LABELS: dict[VotePosition, schemas.Position] = {
    VotePosition.FOR: "pour",
    VotePosition.AGAINST: "contre",
    VotePosition.ABSTENTION: "abstention",
    VotePosition.NOT_VOTING: "non-votant",
}
EXCERPT_LENGTH = 400
NO_GROUP_LABEL = "Sans groupe"


def not_found(entity: str) -> HTTPException:
    return HTTPException(status_code=404, detail=f"{entity} introuvable")


def excerpt(text: str, length: int = EXCERPT_LENGTH) -> str:
    one_line = " ".join(text.split())
    if len(one_line) <= length:
        return one_line
    return one_line[:length].rsplit(" ", 1)[0] + "…"


def paginate(session: Session, query: Select[Any], limit: int, offset: int) -> tuple[int, list[Any]]:
    total = session.scalar(select(func.count()).select_from(query.order_by(None).subquery())) or 0
    return total, list(session.execute(query.limit(limit).offset(offset)).all())


# --- Députés et groupes ------------------------------------------------------


def full_name(member: Member) -> str:
    return f"{member.first_name} {member.last_name}"


def group_ref(group: PoliticalGroup | None) -> schemas.GroupeRef | None:
    if group is None:
        return None
    return schemas.GroupeRef(id=group.source_id, sigle=group.short_name, nom=group.name, couleur=group.color)


def current_groups(session: Session, member_ids: Iterable[int]) -> dict[int, PoliticalGroup]:
    """Groupe actuel de chaque député : appartenance en cours, sinon la dernière (député sorti)."""
    rows = session.execute(
        select(Membership.member_id, Membership.start_date, Membership.end_date, PoliticalGroup)
        .join(PoliticalGroup, PoliticalGroup.id == Membership.group_id)
        .where(Membership.member_id.in_(list(member_ids)))
    ).all()
    best: dict[int, tuple[tuple[Any, ...], PoliticalGroup]] = {}
    for member_id, start, end, group in rows:
        # Clé de tri : en cours d'abord, puis la plus récente.
        key = (end is None, end or start or dt.date.min, start or dt.date.min)
        if member_id not in best or key > best[member_id][0]:
            best[member_id] = (key, group)
    return {member_id: group for member_id, (_key, group) in best.items()}


def member_refs(session: Session, members: Sequence[Member]) -> list[schemas.DeputeRef]:
    groups = current_groups(session, [m.id for m in members])
    return [
        schemas.DeputeRef(id=m.source_id, nom_complet=full_name(m), groupe=group_ref(groups.get(m.id))) for m in members
    ]


# --- Dossiers ----------------------------------------------------------------


def dossier_ref(dossier: Dossier | None) -> schemas.DossierRef | None:
    return schemas.DossierRef(id=dossier.source_id, titre=dossier.title) if dossier else None


def dossier_summary(dossier: Dossier) -> schemas.DossierResume:
    return schemas.DossierResume(
        id=dossier.source_id,
        titre=dossier.title,
        procedure=dossier.procedure,
        statut="promulguée" if dossier.promulgation_date else "en cours",
        date_promulgation=dossier.promulgation_date,
        date_derniere_etape=dossier.last_step_date,
    )


def dossier_link(session: Session, dossier: Dossier) -> str | None:
    if not dossier.url_path:
        return None
    legislature = session.get(Legislature, dossier.legislature_id) if dossier.legislature_id else None
    number = legislature.number if legislature and legislature.number else 17
    return f"{AN_URL}/{number}/dossiers/{dossier.url_path}"


# --- Scrutins ----------------------------------------------------------------


def vote_summaries(session: Session, events: Sequence[VoteEvent]) -> list[schemas.ScrutinResume]:
    dossier_ids = {e.dossier_id for e in events if e.dossier_id}
    dossiers = {d.id: d for d in session.scalars(select(Dossier).where(Dossier.id.in_(dossier_ids)))}
    return [
        schemas.ScrutinResume(
            id=e.source_id,
            numero=e.number,
            date=e.date,
            titre=e.title,
            nature=e.subject_kind.value if e.subject_kind else None,
            resultat=e.result,
            decompte=schemas.Decompte(
                pour=e.count_for, contre=e.count_against, abstention=e.count_abstention, non_votant=e.count_not_voting
            ),
            dossier=dossier_ref(dossiers.get(e.dossier_id)) if e.dossier_id else None,
        )
        for e in events
    ]


def majority_position(pour: int, contre: int, abstention: int) -> schemas.PositionMajoritaire:
    counts = {"pour": pour, "contre": contre, "abstention": abstention}
    ranked = sorted(counts.items(), key=lambda item: item[1], reverse=True)
    if ranked[0][1] == 0:
        return "absent"
    if ranked[0][1] == ranked[1][1]:
        return "partagé"
    return ranked[0][0]  # type: ignore[return-value]


def _count(position: VotePosition):  # noqa: ANN202 (expression SQLAlchemy)
    return func.sum(case((IndividualVote.position == position, 1), else_=0))


def group_breakdown(session: Session, event_ids: Iterable[int]) -> dict[int, list[schemas.VoteGroupe]]:
    """Vote de chaque groupe, par scrutin (groupes regroupés par sigle : un même groupe peut avoir
    deux identifiants successifs, ex. UDR en 2025)."""
    rows = session.execute(
        select(
            IndividualVote.vote_event_id,
            PoliticalGroup.short_name,
            func.max(PoliticalGroup.name),
            func.max(PoliticalGroup.color),
            *(_count(p) for p in POSITION_LABELS),
        )
        .outerjoin(PoliticalGroup, PoliticalGroup.id == IndividualVote.group_id)
        .where(IndividualVote.vote_event_id.in_(list(event_ids)))
        .group_by(IndividualVote.vote_event_id, PoliticalGroup.short_name)
    ).all()
    breakdown: dict[int, list[schemas.VoteGroupe]] = defaultdict(list)
    for event_id, short_name, name, color, pour, contre, abstention, non_votant in rows:
        breakdown[event_id].append(
            schemas.VoteGroupe(
                sigle=short_name,
                nom=name or NO_GROUP_LABEL,
                couleur=color,
                pour=pour or 0,
                contre=contre or 0,
                abstention=abstention or 0,
                non_votant=non_votant or 0,
                position_majoritaire=majority_position(pour or 0, contre or 0, abstention or 0),
            )
        )
    for groups in breakdown.values():
        groups.sort(key=lambda g: g.pour + g.contre + g.abstention + g.non_votant, reverse=True)
    return breakdown


def votes_with_groups(session: Session, events: Sequence[VoteEvent]) -> list[schemas.ScrutinAvecGroupes]:
    breakdown = group_breakdown(session, [e.id for e in events])
    return [
        schemas.ScrutinAvecGroupes(**summary.model_dump(), groupes=breakdown.get(event.id, []))
        for event, summary in zip(events, vote_summaries(session, events))
    ]


def important_votes_query() -> Select[tuple[VoteEvent]]:
    return (
        select(VoteEvent)
        .where(VoteEvent.subject_kind.in_(IMPORTANT_KINDS))
        .order_by(VoteEvent.date.desc().nulls_last(), VoteEvent.number.desc().nulls_last())
    )
