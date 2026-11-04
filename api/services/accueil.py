"""Accueil, recherche et état du service."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api import schemas
from api.services.common import dossier_summary, important_votes_query, member_refs, votes_with_groups
from api.services.groupes import group_list
from models.schema import Dossier, Member, VoteEvent

HOME_VOTES = 10
HOME_LAWS = 10
SEARCH_LIMIT = 20


def health(session: Session) -> schemas.Sante:
    return schemas.Sante(statut="ok", dernier_scrutin=session.scalar(select(func.max(VoteEvent.date))))


def home(session: Session) -> schemas.Accueil:
    events = list(session.scalars(important_votes_query().limit(HOME_VOTES)))
    laws = session.scalars(
        select(Dossier)
        .where(Dossier.promulgation_date.is_not(None))
        .order_by(Dossier.promulgation_date.desc())
        .limit(HOME_LAWS)
    )
    return schemas.Accueil(
        derniers_votes_importants=votes_with_groups(session, events),
        lois_promulguees=[dossier_summary(d) for d in laws],
    )


def search(session: Session, text: str) -> schemas.Recherche:
    members = session.scalars(
        select(Member)
        .where((Member.first_name + " " + Member.last_name).icontains(text, autoescape=True))
        .order_by(Member.last_name, Member.first_name)
        .limit(SEARCH_LIMIT)
    ).all()
    dossiers = session.scalars(
        select(Dossier)
        .where(Dossier.title.icontains(text, autoescape=True))
        .order_by(func.coalesce(Dossier.promulgation_date, Dossier.last_step_date).desc().nulls_last())
        .limit(SEARCH_LIMIT)
    )
    needle = text.casefold()
    groups = [g for g in group_list(session) if needle in g.nom.casefold() or needle in (g.sigle or "").casefold()]
    return schemas.Recherche(
        deputes=member_refs(session, members),
        dossiers=[dossier_summary(d) for d in dossiers],
        groupes=groups,
    )

