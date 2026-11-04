"""Points d'accès de l'API (lecture seule). Les requêtes sont dans api/services/."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from api import schemas
from api.db import get_session
from api.services import accueil, deputes, dossiers, groupes, scrutins

router = APIRouter()

Limit = Query(20, ge=1, le=100, description="Nombre d'éléments par page")
Offset = Query(0, ge=0, description="Nombre d'éléments à sauter (pagination)")


@router.get("/sante", response_model=schemas.Sante, tags=["Service"])
def get_health(session: Session = Depends(get_session)) -> schemas.Sante:
    return accueil.health(session)


@router.get("/accueil", response_model=schemas.Accueil, tags=["Accueil"])
def get_home(session: Session = Depends(get_session)) -> schemas.Accueil:
    return accueil.home(session)


@router.get("/recherche", response_model=schemas.Recherche, tags=["Accueil"])
def get_search(
    q: str = Query(..., min_length=2, max_length=100, description="Texte recherché"),
    session: Session = Depends(get_session),
) -> schemas.Recherche:
    return accueil.search(session, q)


@router.get("/deputes/{depute_id}", response_model=schemas.Depute, tags=["Députés"])
def get_member(depute_id: str, session: Session = Depends(get_session)) -> schemas.Depute:
    return deputes.member_profile(session, depute_id)


@router.get("/deputes/{depute_id}/votes", response_model=schemas.Page[schemas.VoteDepute], tags=["Députés"])
def get_member_votes(
    depute_id: str,
    importants: bool = Query(True, description="Seulement les votes sur l'ensemble d'un texte et les motions"),
    limite: int = Limit,
    decalage: int = Offset,
    session: Session = Depends(get_session),
) -> schemas.Page[schemas.VoteDepute]:
    return deputes.member_votes(session, depute_id, importants, limite, decalage)


@router.get(
    "/deputes/{depute_id}/interventions", response_model=schemas.Page[schemas.Intervention], tags=["Députés"]
)
def get_member_speeches(
    depute_id: str, limite: int = Limit, decalage: int = Offset, session: Session = Depends(get_session)
) -> schemas.Page[schemas.Intervention]:
    return deputes.member_speeches(session, depute_id, limite, decalage)


@router.get("/deputes/{depute_id}/textes", response_model=schemas.Page[schemas.TexteDepute], tags=["Députés"])
def get_member_texts(
    depute_id: str, limite: int = Limit, decalage: int = Offset, session: Session = Depends(get_session)
) -> schemas.Page[schemas.TexteDepute]:
    return deputes.member_texts(session, depute_id, limite, decalage)


@router.get("/groupes", response_model=list[schemas.Groupe], tags=["Groupes"])
def get_groups(session: Session = Depends(get_session)) -> list[schemas.Groupe]:
    return groupes.group_list(session)


@router.get("/groupes/{groupe_id}", response_model=schemas.GroupeDetail, tags=["Groupes"])
def get_group(groupe_id: str, session: Session = Depends(get_session)) -> schemas.GroupeDetail:
    return groupes.group_detail(session, groupe_id)


@router.get("/dossiers", response_model=schemas.Page[schemas.DossierResume], tags=["Lois"])
def get_dossiers(
    q: str | None = Query(None, min_length=2, max_length=100, description="Texte recherché dans le titre"),
    promulguees: bool = Query(False, description="Seulement les lois promulguées"),
    lois_seulement: bool = Query(True, description="Exclure résolutions, missions d'information…"),
    limite: int = Limit,
    decalage: int = Offset,
    session: Session = Depends(get_session),
) -> schemas.Page[schemas.DossierResume]:
    return dossiers.dossier_list(session, q, promulguees, lois_seulement, limite, decalage)


@router.get("/dossiers/{dossier_id}", response_model=schemas.DossierDetail, tags=["Lois"])
def get_dossier(dossier_id: str, session: Session = Depends(get_session)) -> schemas.DossierDetail:
    return dossiers.dossier_detail(session, dossier_id)


@router.get("/scrutins", response_model=schemas.Page[schemas.ScrutinResume], tags=["Scrutins"])
def get_votes(
    importants: bool = Query(True, description="Seulement les votes sur l'ensemble d'un texte et les motions"),
    dossier: str | None = Query(None, description="Identifiant du dossier (DLR…)"),
    limite: int = Limit,
    decalage: int = Offset,
    session: Session = Depends(get_session),
) -> schemas.Page[schemas.ScrutinResume]:
    return scrutins.vote_list(session, importants, dossier, limite, decalage)


@router.get("/scrutins/{scrutin_id}", response_model=schemas.ScrutinDetail, tags=["Scrutins"])
def get_vote(scrutin_id: str, session: Session = Depends(get_session)) -> schemas.ScrutinDetail:
    return scrutins.vote_detail(session, scrutin_id)
