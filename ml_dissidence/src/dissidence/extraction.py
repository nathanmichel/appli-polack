"""Lecture de la base SQLite du pipeline : une table pandas par type d'information.

Toutes les fonctions renvoient des noms de colonnes en français et des positions de vote en
français (« pour », « contre », « abstention », « non_votant »), pour que les notebooks se
lisent sans connaître le schéma de la base.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

POSITIONS = {"for": "pour", "against": "contre", "abstention": "abstention", "not_voting": "non_votant"}


@dataclass(frozen=True)
class Sources:
    """Les tables brutes nécessaires à la construction du jeu de données."""

    votes: pd.DataFrame  # un vote individuel par ligne (toutes positions, tous groupes)
    scrutins: pd.DataFrame  # un scrutin par ligne
    deputes: pd.DataFrame
    mandats: pd.DataFrame
    appartenances: pd.DataFrame  # périodes d'appartenance des députés aux groupes
    groupes: pd.DataFrame
    gouvernements: pd.DataFrame


def _lire(connexion: sqlite3.Connection, requete: str) -> pd.DataFrame:
    return pd.read_sql_query(requete, connexion)


def _dates(table: pd.DataFrame, *colonnes: str) -> pd.DataFrame:
    return table.assign(**{c: pd.to_datetime(table[c]) for c in colonnes})


def charger_votes(connexion: sqlite3.Connection) -> pd.DataFrame:
    votes = _lire(
        connexion,
        """
        SELECT iv.vote_event_id AS scrutin_id, iv.member_id AS depute_id,
               pg.short_name AS groupe, iv.position, iv.intended_position AS position_voulue
        FROM individual_vote iv
        LEFT JOIN political_group pg ON pg.id = iv.group_id
        """,
    )
    return votes.assign(
        position=votes["position"].map(POSITIONS),
        position_voulue=votes["position_voulue"].map(POSITIONS),
    )


def charger_scrutins(connexion: sqlite3.Connection) -> pd.DataFrame:
    scrutins = _lire(
        connexion,
        """
        SELECT ve.id AS scrutin_id, ve.source_id AS scrutin_uid, ve.number AS numero, ve.date,
               ve.title AS titre, ve.subject_kind AS type_scrutin, ve.vote_type AS mode_scrutin,
               ve.requester AS demandeur, ve.result AS resultat, d.title AS dossier_titre
        FROM vote_event ve
        LEFT JOIN dossier d ON d.id = ve.dossier_id
        """,
    )
    return _dates(scrutins, "date").sort_values("numero", ignore_index=True)


def charger_deputes(connexion: sqlite3.Connection) -> pd.DataFrame:
    deputes = _lire(
        connexion,
        """
        SELECT id AS depute_id, source_id AS depute_uid, civility AS civilite,
               first_name AS prenom, last_name AS nom, birth_date AS date_naissance
        FROM member
        """,
    )
    return _dates(deputes, "date_naissance")


def charger_mandats(connexion: sqlite3.Connection) -> pd.DataFrame:
    mandats = _lire(connexion, "SELECT member_id AS depute_id, start_date AS debut, end_date AS fin FROM mandate")
    return _dates(mandats, "debut", "fin")


def charger_appartenances(connexion: sqlite3.Connection) -> pd.DataFrame:
    appartenances = _lire(
        connexion,
        """
        SELECT m.member_id AS depute_id, pg.short_name AS groupe, m.start_date AS debut, m.end_date AS fin
        FROM membership m JOIN political_group pg ON pg.id = m.group_id
        """,
    )
    return _dates(appartenances, "debut", "fin")


def charger_groupes(connexion: sqlite3.Connection) -> pd.DataFrame:
    return _lire(connexion, "SELECT DISTINCT short_name AS groupe, name AS nom_complet FROM political_group")


def charger_gouvernements(chemin: Path) -> pd.DataFrame:
    """Gouvernements successifs (table saisie à la main, sources dans le fichier)."""
    gouvernements = pd.read_csv(chemin, dtype=str, keep_default_na=False)
    return gouvernements.assign(
        debut=pd.to_datetime(gouvernements["debut"]),
        fin=pd.to_datetime(gouvernements["fin"].replace("", None)),
        groupes_participants=gouvernements["groupes_participants"].str.split(";"),
        groupes_soutien_ambigu=gouvernements["groupes_soutien_ambigu"].apply(lambda v: v.split(";") if v else []),
    )


def charger_sources(base: Path, gouvernements: Path) -> Sources:
    if not base.exists():
        raise FileNotFoundError(f"Base SQLite introuvable : {base} (voir data/README.md pour la créer)")
    with sqlite3.connect(base) as connexion:
        return Sources(
            votes=charger_votes(connexion),
            scrutins=charger_scrutins(connexion),
            deputes=charger_deputes(connexion),
            mandats=charger_mandats(connexion),
            appartenances=charger_appartenances(connexion),
            groupes=charger_groupes(connexion),
            gouvernements=charger_gouvernements(gouvernements),
        )
