"""Fiche député : identité, mandat, participation, votes, interventions, textes."""

from __future__ import annotations

import datetime as dt

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from api import schemas
from api.services.common import (
    AN_URL,
    IMPORTANT_KINDS,
    POSITION_LABELS,
    current_groups,
    dossier_ref,
    excerpt,
    full_name,
    group_ref,
    not_found,
    paginate,
    vote_summaries,
)
from models.schema import (
    AgendaItem,
    Document,
    DocumentAuthor,
    Dossier,
    IndividualVote,
    Mandate,
    Member,
    Sitting,
    Speech,
    SpeechKind,
    VoteEvent,
    VotePosition,
)

MAX_AGENDA_DEPTH = 10


def get_member(session: Session, source_id: str) -> Member:
    member = session.scalar(select(Member).where(Member.source_id == source_id))
    if member is None:
        raise not_found("Député")
    return member


def _participation(session: Session, member_id: int, mandates: list[Mandate]) -> float | None:
    """Part des scrutins publics tenus pendant ses mandats où le député a voté (pour, contre ou abstention)."""
    today = dt.date.today()
    periods = [VoteEvent.date.between(m.start_date, m.end_date or today) for m in mandates if m.start_date]
    if not periods:
        return None
    held = session.scalar(select(func.count()).select_from(VoteEvent).where(or_(*periods))) or 0
    cast = session.scalar(
        select(func.count())
        .select_from(IndividualVote)
        .where(IndividualVote.member_id == member_id, IndividualVote.position != VotePosition.NOT_VOTING)
    )
    return round(cast / held, 3) if held else None


def member_profile(session: Session, source_id: str) -> schemas.Depute:
    member = get_member(session, source_id)
    mandates = list(session.scalars(select(Mandate).where(Mandate.member_id == member.id).order_by(Mandate.start_date)))
    latest = mandates[-1] if mandates else None
    speeches = session.scalar(
        select(func.count())
        .select_from(Speech)
        .where(Speech.member_id == member.id, Speech.kind == SpeechKind.SPEECH, Speech.presiding.is_(False))
    )
    return schemas.Depute(
        id=member.source_id,
        civilite=member.civility,
        prenom=member.first_name,
        nom=member.last_name,
        nom_complet=full_name(member),
        date_naissance=member.birth_date,
        groupe=group_ref(current_groups(session, [member.id]).get(member.id)),
        circonscription=latest.constituency if latest else None,
        en_fonction=bool(latest and latest.end_date is None),
        debut_mandat=mandates[0].start_date if mandates else None,
        fin_mandat=latest.end_date if latest else None,
        motif_fin_mandat=latest.end_reason if latest else None,
        participation=_participation(session, member.id, mandates),
        nombre_interventions=speeches or 0,
        lien_source=f"{AN_URL}/deputes/{member.source_id}",
    )


def member_votes(
    session: Session, source_id: str, important_only: bool, limit: int, offset: int
) -> schemas.Page[schemas.VoteDepute]:
    member = get_member(session, source_id)
    query = (
        select(VoteEvent, IndividualVote.position, IndividualVote.by_delegation)
        .join(IndividualVote, IndividualVote.vote_event_id == VoteEvent.id)
        .where(IndividualVote.member_id == member.id)
        .order_by(VoteEvent.date.desc().nulls_last(), VoteEvent.number.desc().nulls_last())
    )
    if important_only:
        query = query.where(VoteEvent.subject_kind.in_(IMPORTANT_KINDS))
    total, rows = paginate(session, query, limit, offset)
    summaries = vote_summaries(session, [event for event, _position, _delegation in rows])
    return schemas.Page(
        total=total,
        elements=[
            schemas.VoteDepute(scrutin=summary, position=POSITION_LABELS[position], par_delegation=delegation)
            for summary, (_event, position, delegation) in zip(summaries, rows)
        ],
    )


def _subjects(session: Session, item_ids: set[int]) -> dict[int, str | None]:
    """Titre du point racine (le texte ou le débat) de chaque point d'ordre du jour."""
    items: dict[int, AgendaItem] = {}
    pending = set(item_ids)
    for _ in range(MAX_AGENDA_DEPTH):
        missing = pending - items.keys()
        if not missing:
            break
        items.update({i.id: i for i in session.scalars(select(AgendaItem).where(AgendaItem.id.in_(missing)))})
        pending = {i.parent_id for i in items.values() if i.parent_id}

    def root_title(item_id: int) -> str | None:
        item = items.get(item_id)
        while item is not None and item.parent_id is not None and item.parent_id in items:
            item = items[item.parent_id]
        return item.title if item else None

    return {item_id: root_title(item_id) for item_id in item_ids}


def member_speeches(session: Session, source_id: str, limit: int, offset: int) -> schemas.Page[schemas.Intervention]:
    member = get_member(session, source_id)
    query = (
        select(Speech, Sitting.date, AgendaItem.dossier_id)
        .join(Sitting, Sitting.id == Speech.sitting_id)
        .outerjoin(AgendaItem, AgendaItem.id == Speech.agenda_item_id)
        .where(Speech.member_id == member.id, Speech.kind == SpeechKind.SPEECH, Speech.presiding.is_(False))
        .order_by(Sitting.date.desc().nulls_last(), Speech.position.desc())
    )
    total, rows = paginate(session, query, limit, offset)
    subjects = _subjects(session, {speech.agenda_item_id for speech, _d, _ds in rows if speech.agenda_item_id})
    dossiers = {
        d.id: d
        for d in session.scalars(select(Dossier).where(Dossier.id.in_({ds for _s, _d, ds in rows if ds})))
    }
    return schemas.Page(
        total=total,
        elements=[
            schemas.Intervention(
                id=speech.source_id,
                date=date,
                sujet=dossiers[dossier_id].title if dossier_id in dossiers else subjects.get(speech.agenda_item_id or -1),
                dossier=dossier_ref(dossiers.get(dossier_id)) if dossier_id else None,
                qualite=speech.speaker_role,
                extrait=excerpt(speech.text),
                texte=speech.text,
                video_secondes=speech.video_time_s,
            )
            for speech, date, dossier_id in rows
        ],
    )


def member_texts(session: Session, source_id: str, limit: int, offset: int) -> schemas.Page[schemas.TexteDepute]:
    member = get_member(session, source_id)
    query = (
        select(Document, DocumentAuthor.role, Dossier)
        .join(DocumentAuthor, DocumentAuthor.document_id == Document.id)
        .outerjoin(Dossier, Dossier.id == Document.dossier_id)
        .where(DocumentAuthor.member_id == member.id)
        .order_by(Document.deposit_date.desc().nulls_last())
    )
    total, rows = paginate(session, query, limit, offset)
    return schemas.Page(
        total=total,
        elements=[
            schemas.TexteDepute(
                id=document.source_id,
                titre=document.title,
                type=document.type,
                role=role,
                date_depot=document.deposit_date,
                dossier=dossier_ref(dossier),
            )
            for document, role, dossier in rows
        ],
    )
