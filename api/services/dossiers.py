"""Fiche loi (dossier législatif) : parcours, auteurs, votes importants, explications de vote."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api import schemas
from api.services.common import (
    IMPORTANT_KINDS,
    current_groups,
    dossier_link,
    dossier_summary,
    excerpt,
    full_name,
    group_ref,
    member_refs,
    not_found,
    paginate,
    votes_with_groups,
)
from db.queries import root_steps_with_start_date
from models.schema import (
    AgendaItem,
    Document,
    DocumentAuthor,
    Dossier,
    DossierStep,
    Member,
    Sitting,
    Speech,
    SpeechKind,
    VoteEvent,
)

MAX_AUTHORS = 5
MAX_IMPORTANT_VOTES = 10
MAX_EXPLANATIONS = 12
EXPLANATION_EXCERPT_LENGTH = 600
LAW_PROCEDURE_PATTERN = "%loi%"  # projets et propositions de loi (ordinaires, organiques, de finances…)


def get_dossier(session: Session, source_id: str) -> Dossier:
    dossier = session.scalar(select(Dossier).where(Dossier.source_id == source_id))
    if dossier is None:
        raise not_found("Dossier")
    return dossier


def _authors(session: Session, dossier_id: int) -> list[schemas.DeputeRef]:
    rows = session.execute(
        select(Member, func.min(Document.deposit_date))
        .join(DocumentAuthor, DocumentAuthor.member_id == Member.id)
        .join(Document, Document.id == DocumentAuthor.document_id)
        .where(Document.dossier_id == dossier_id, DocumentAuthor.role == "auteur")
        .group_by(Member.id)
        .order_by(func.min(Document.deposit_date).nulls_last(), Member.id)
        .limit(MAX_AUTHORS)
    ).all()
    return member_refs(session, [member for member, _first in rows])


def _vote_explanations(session: Session, dossier_id: int) -> list[schemas.ExplicationVote]:
    """La dernière explication de vote de chaque groupe (un orateur par groupe)."""
    rows = session.execute(
        select(Speech, Member, Sitting.date)
        .join(AgendaItem, AgendaItem.id == Speech.agenda_item_id)
        .join(Sitting, Sitting.id == Speech.sitting_id)
        .join(Member, Member.id == Speech.member_id)
        .where(
            AgendaItem.dossier_id == dossier_id,
            AgendaItem.title.ilike("%xplications de vote%"),
            Speech.kind == SpeechKind.SPEECH,
            Speech.presiding.is_(False),
        )
        .order_by(Sitting.date.desc(), Speech.position)
    ).all()
    groups = current_groups(session, {member.id for _speech, member, _date in rows})
    seen: set[int | None] = set()
    explanations: list[schemas.ExplicationVote] = []
    for speech, member, date in rows:
        if speech.group_id in seen:
            continue
        seen.add(speech.group_id)
        explanations.append(
            schemas.ExplicationVote(
                depute=schemas.DeputeRef(
                    id=member.source_id, nom_complet=full_name(member), groupe=group_ref(groups.get(member.id))
                ),
                date=date,
                extrait=excerpt(speech.text, EXPLANATION_EXCERPT_LENGTH),
            )
        )
        if len(explanations) == MAX_EXPLANATIONS:
            break
    return explanations


def dossier_detail(session: Session, source_id: str) -> schemas.DossierDetail:
    dossier = get_dossier(session, source_id)
    last_step = session.scalar(
        select(DossierStep.label)
        .where(DossierStep.dossier_id == dossier.id, DossierStep.code == dossier.last_step_code)
        .limit(1)
    )
    important = list(
        session.scalars(
            select(VoteEvent)
            .where(VoteEvent.dossier_id == dossier.id, VoteEvent.subject_kind.in_(IMPORTANT_KINDS))
            .order_by(VoteEvent.date.desc().nulls_last(), VoteEvent.number.desc().nulls_last())
            .limit(MAX_IMPORTANT_VOTES)
        )
    )
    return schemas.DossierDetail(
        **dossier_summary(dossier).model_dump(),
        derniere_etape=last_step,
        parcours=[
            schemas.Etape(code=code, libelle=label or code, date=date)
            for label, code, date in root_steps_with_start_date(session, dossier.id)
        ],
        auteurs=_authors(session, dossier.id),
        nombre_scrutins=session.scalar(
            select(func.count()).select_from(VoteEvent).where(VoteEvent.dossier_id == dossier.id)
        )
        or 0,
        scrutins_importants=votes_with_groups(session, important),
        explications_de_vote=_vote_explanations(session, dossier.id),
        lien_source=dossier_link(session, dossier),
    )


def dossier_list(
    session: Session, text: str | None, promulgated_only: bool, laws_only: bool, limit: int, offset: int
) -> schemas.Page[schemas.DossierResume]:
    query = select(Dossier).order_by(
        func.coalesce(Dossier.promulgation_date, Dossier.last_step_date).desc().nulls_last(), Dossier.id.desc()
    )
    if text:
        query = query.where(Dossier.title.icontains(text, autoescape=True))
    if promulgated_only:
        query = query.where(Dossier.promulgation_date.is_not(None))
    if laws_only:
        query = query.where(Dossier.procedure.ilike(LAW_PROCEDURE_PATTERN))
    total, rows = paginate(session, query, limit, offset)
    return schemas.Page(total=total, elements=[dossier_summary(dossier) for (dossier,) in rows])
