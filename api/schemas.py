"""Modèles des réponses de l'API (en français, pour l'application grand public).

Les identifiants sont ceux de l'Assemblée nationale (PA… député, PO… groupe,
DLR… dossier, VTANR… scrutin) : ils restent stables d'un import à l'autre.
"""

from __future__ import annotations

import datetime as dt
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel

T = TypeVar("T")

Position = Literal["pour", "contre", "abstention", "non-votant"]
PositionMajoritaire = Literal["pour", "contre", "abstention", "partagé", "absent"]


class Page(BaseModel, Generic[T]):
    total: int
    elements: list[T]


class Sante(BaseModel):
    statut: Literal["ok"]
    dernier_scrutin: dt.date | None


class GroupeRef(BaseModel):
    id: str
    sigle: str | None
    nom: str
    couleur: str | None


class DeputeRef(BaseModel):
    id: str
    nom_complet: str
    groupe: GroupeRef | None


class DossierRef(BaseModel):
    id: str
    titre: str


class Decompte(BaseModel):
    pour: int | None
    contre: int | None
    abstention: int | None
    non_votant: int | None


class ScrutinResume(BaseModel):
    id: str
    numero: int | None
    date: dt.date | None
    titre: str
    nature: str | None  # amendement, article, ensemble, motion, autre
    resultat: str | None  # adopté, rejeté
    decompte: Decompte
    dossier: DossierRef | None


class VoteGroupe(BaseModel):
    sigle: str | None
    nom: str
    couleur: str | None
    pour: int
    contre: int
    abstention: int
    non_votant: int
    position_majoritaire: PositionMajoritaire


class ScrutinAvecGroupes(ScrutinResume):
    groupes: list[VoteGroupe]


class VoteNominatif(BaseModel):
    id: str
    nom_complet: str
    position: Position
    par_delegation: bool


class VoteGroupeDetail(VoteGroupe):
    deputes: list[VoteNominatif]


class ScrutinDetail(ScrutinResume):
    type_vote: str | None
    votants: int | None
    exprimes: int | None
    majorite_requise: int | None
    groupes: list[VoteGroupeDetail]
    lien_source: str


class Depute(BaseModel):
    id: str
    civilite: str | None
    prenom: str
    nom: str
    nom_complet: str
    date_naissance: dt.date | None
    groupe: GroupeRef | None
    circonscription: str | None
    en_fonction: bool
    debut_mandat: dt.date | None
    fin_mandat: dt.date | None
    motif_fin_mandat: str | None
    participation: float | None  # part des scrutins publics de son mandat où il a voté (0 à 1)
    nombre_interventions: int
    lien_source: str


class VoteDepute(BaseModel):
    scrutin: ScrutinResume
    position: Position
    par_delegation: bool


class Intervention(BaseModel):
    id: str
    date: dt.date | None
    sujet: str | None
    dossier: DossierRef | None
    qualite: str | None
    extrait: str
    texte: str
    video_secondes: float | None


class TexteDepute(BaseModel):
    id: str
    titre: str | None
    type: str | None
    role: str
    date_depot: dt.date | None
    dossier: DossierRef | None


class Etape(BaseModel):
    code: str  # ex. AN1 (1re lecture à l'Assemblée), SN1 (au Sénat), CMP, CC, PROM…
    libelle: str
    date: dt.date | None


class ExplicationVote(BaseModel):
    depute: DeputeRef
    date: dt.date | None
    extrait: str


class DossierResume(BaseModel):
    id: str
    titre: str
    procedure: str | None
    statut: Literal["promulguée", "en cours"]
    date_promulgation: dt.date | None
    date_derniere_etape: dt.date | None


class DossierDetail(DossierResume):
    derniere_etape: str | None
    parcours: list[Etape]
    auteurs: list[DeputeRef]
    nombre_scrutins: int
    scrutins_importants: list[ScrutinAvecGroupes]
    explications_de_vote: list[ExplicationVote]
    lien_source: str | None


class Groupe(BaseModel):
    id: str
    sigle: str | None
    nom: str
    couleur: str | None
    nombre_deputes: int


class PositionGroupe(BaseModel):
    scrutin: ScrutinResume
    position_majoritaire: PositionMajoritaire


class GroupeDetail(Groupe):
    deputes: list[DeputeRef]
    positions_recentes: list[PositionGroupe]


class Accueil(BaseModel):
    derniers_votes_importants: list[ScrutinAvecGroupes]
    lois_promulguees: list[DossierResume]


class Recherche(BaseModel):
    deputes: list[DeputeRef]
    dossiers: list[DossierResume]
    groupes: list[Groupe]
