"""Groupes politiques : liste des groupes actuels, composition, positions sur les grands votes."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api import schemas
from api.services.common import group_breakdown, important_votes_query, member_refs, not_found, vote_summaries
from models.schema import Mandate, Member, Membership, PoliticalGroup

RECENT_POSITIONS = 15


def _active_members(group_id: int):  # noqa: ANN202 (requête SQLAlchemy)
    """Députés en fonction, membres en cours du groupe."""
    return (
        select(Member)
        .join(Membership, Membership.member_id == Member.id)
        .join(Mandate, Mandate.member_id == Member.id)
        .where(Membership.group_id == group_id, Membership.end_date.is_(None), Mandate.end_date.is_(None))
        .distinct()
    )


def _summary(session: Session, group: PoliticalGroup) -> schemas.Groupe:
    count = session.scalar(select(func.count()).select_from(_active_members(group.id).subquery())) or 0
    return schemas.Groupe(
        id=group.source_id, sigle=group.short_name, nom=group.name, couleur=group.color, nombre_deputes=count
    )


def group_list(session: Session) -> list[schemas.Groupe]:
    groups = session.scalars(select(PoliticalGroup).where(PoliticalGroup.end_date.is_(None)))
    return sorted((_summary(session, g) for g in groups), key=lambda g: g.nombre_deputes, reverse=True)


def group_detail(session: Session, source_id: str) -> schemas.GroupeDetail:
    group = session.scalar(select(PoliticalGroup).where(PoliticalGroup.source_id == source_id))
    if group is None:
        raise not_found("Groupe")
    members = list(session.scalars(_active_members(group.id).order_by(Member.last_name, Member.first_name)))
    events = list(session.scalars(important_votes_query().limit(RECENT_POSITIONS)))
    breakdown = group_breakdown(session, [e.id for e in events])
    positions = []
    for event, summary in zip(events, vote_summaries(session, events)):
        own = next((g for g in breakdown.get(event.id, []) if g.sigle == group.short_name), None)
        positions.append(
            schemas.PositionGroupe(scrutin=summary, position_majoritaire=own.position_majoritaire if own else "absent")
        )
    return schemas.GroupeDetail(
        **_summary(session, group).model_dump(),
        deputes=member_refs(session, members),
        positions_recentes=positions,
    )
