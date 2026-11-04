"""Fiche scrutin : résultat, vote de chaque groupe et vote nominatif de chaque député."""

from __future__ import annotations

from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from api import schemas
from api.services.common import (
    AN_URL,
    IMPORTANT_KINDS,
    NO_GROUP_LABEL,
    POSITION_LABELS,
    full_name,
    majority_position,
    not_found,
    paginate,
    vote_summaries,
)
from models.schema import Dossier, IndividualVote, Member, PoliticalGroup, VoteEvent


def vote_detail(session: Session, source_id: str) -> schemas.ScrutinDetail:
    event = session.scalar(select(VoteEvent).where(VoteEvent.source_id == source_id))
    if event is None:
        raise not_found("Scrutin")
    rows = session.execute(
        select(IndividualVote, Member, PoliticalGroup)
        .join(Member, Member.id == IndividualVote.member_id)
        .outerjoin(PoliticalGroup, PoliticalGroup.id == IndividualVote.group_id)
        .where(IndividualVote.vote_event_id == event.id)
        .order_by(Member.last_name, Member.first_name)
    ).all()

    # Regroupement par sigle : un même groupe peut avoir deux identifiants successifs (ex. UDR).
    by_group: dict[str | None, list[tuple[IndividualVote, Member, PoliticalGroup | None]]] = defaultdict(list)
    for vote, member, group in rows:
        by_group[group.short_name if group else None].append((vote, member, group))

    groups = []
    for short_name, votes in by_group.items():
        group = next((g for _v, _m, g in votes if g is not None), None)
        counts = {label: 0 for label in POSITION_LABELS.values()}
        for vote, _member, _group in votes:
            counts[POSITION_LABELS[vote.position]] += 1
        groups.append(
            schemas.VoteGroupeDetail(
                sigle=short_name,
                nom=group.name if group else NO_GROUP_LABEL,
                couleur=group.color if group else None,
                pour=counts["pour"],
                contre=counts["contre"],
                abstention=counts["abstention"],
                non_votant=counts["non-votant"],
                position_majoritaire=majority_position(counts["pour"], counts["contre"], counts["abstention"]),
                deputes=[
                    schemas.VoteNominatif(
                        id=member.source_id,
                        nom_complet=full_name(member),
                        position=POSITION_LABELS[vote.position],
                        par_delegation=vote.by_delegation,
                    )
                    for vote, member, _group in votes
                ],
            )
        )
    groups.sort(key=lambda g: len(g.deputes), reverse=True)

    (summary,) = vote_summaries(session, [event])
    return schemas.ScrutinDetail(
        **summary.model_dump(),
        type_vote=event.vote_type,
        votants=event.voters,
        exprimes=event.expressed,
        majorite_requise=event.required_majority,
        groupes=groups,
        lien_source=f"{AN_URL}/17/scrutins/{event.number}",
    )


def vote_list(
    session: Session, important_only: bool, dossier_source_id: str | None, limit: int, offset: int
) -> schemas.Page[schemas.ScrutinResume]:
    query = select(VoteEvent).order_by(VoteEvent.date.desc().nulls_last(), VoteEvent.number.desc().nulls_last())
    if important_only:
        query = query.where(VoteEvent.subject_kind.in_(IMPORTANT_KINDS))
    if dossier_source_id:
        query = query.join(Dossier, Dossier.id == VoteEvent.dossier_id).where(Dossier.source_id == dossier_source_id)
    total, rows = paginate(session, query, limit, offset)
    return schemas.Page(total=total, elements=vote_summaries(session, [event for (event,) in rows]))
