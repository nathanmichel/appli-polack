"""Variables explicatives (« features »).

Règle d'or contre la fuite de données : une variable ne peut utiliser que
- des informations sur le scrutin connues AVANT le vote (type, thème, demandeur, auteur…),
- l'historique des scrutins STRICTEMENT antérieurs (numéro de scrutin plus petit),
- et, seule information issue du vote courant, la ligne du groupe calculée SANS le député.
Le vote du député lui-même, son vote par délégation et les décomptes détaillés de son groupe
sur le scrutin courant ne sont jamais des variables. Les tests (tests/test_fuite.py) le vérifient.

L'ordre chronologique est donné par le numéro de scrutin (il croît avec la date : vérifié
sur toute la législature).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from dissidence.config import FENETRE_RECENTE, POSITIONS_EXPRIMEES
from dissidence.extraction import Sources
from dissidence.libelles import AnnuaireDeputes, analyser_auteur, analyser_demandeur
from dissidence.themes import normaliser, theme

DEBUT_LEGISLATURE = pd.Timestamp("2024-07-18")

# Variables utilisées par les modèles. Tout le reste du jeu de données sert à l'analyse.
VARIABLES_NUMERIQUES = [
    "nb_votes_passes",
    "taux_dissidence_passe",
    "taux_dissidence_recente",
    "taux_dissidence_oppose_passe",
    "taux_participation_passe",
    "division_groupe_passee",
    "division_groupe_theme_passee",
    "nb_votes_groupe_theme_passes",
    "age",
    "mois_depuis_debut",
]
VARIABLES_BINAIRES = [
    "femme",
    "groupe_au_gouvernement",
    "groupe_soutien_ambigu",
    "scrutin_solennel",
    "demandeur_mon_groupe",
    "auteur_est_le_depute",
]
VARIABLES_CATEGORIELLES = [
    "groupe",
    "ligne_groupe",
    "type_scrutin",
    "theme",
    "periode_gouvernement",
    "demandeur_categorie",
    "auteur_relation",
]
VARIABLES = VARIABLES_NUMERIQUES + VARIABLES_BINAIRES + VARIABLES_CATEGORIELLES
# Variables « de calendrier » : elles situent le vote dans le temps (étudiées dans l'approfondissement 2).
VARIABLES_CALENDRIER = ["mois_depuis_debut", "periode_gouvernement"]
VARIABLES_SANS_CALENDRIER = [v for v in VARIABLES if v not in VARIABLES_CALENDRIER]


# --- Caractéristiques du scrutin (connues avant le vote) ---------------------------------


def caracteristiques_scrutins(sources: Sources) -> pd.DataFrame:
    """Une ligne par scrutin : thème, demandeur, auteur de l'amendement, période de gouvernement."""
    scrutins = sources.scrutins
    sigle_par_nom = {normaliser(n): g for g, n in zip(sources.groupes["groupe"], sources.groupes["nom_complet"])}
    sigle_par_nom.update({normaliser(g): g for g in sources.groupes["groupe"]})
    annuaire = AnnuaireDeputes(
        list(zip(sources.deputes["depute_id"], sources.deputes["civilite"], sources.deputes["prenom"], sources.deputes["nom"]))
    )

    demandeurs = [analyser_demandeur(t, sigle_par_nom) for t in scrutins["demandeur"]]
    auteurs = [analyser_auteur(t, k) for t, k in zip(scrutins["titre"], scrutins["type_scrutin"])]
    resultat = scrutins.assign(
        theme=[theme(d, t) for d, t in zip(scrutins["dossier_titre"], scrutins["titre"])],
        scrutin_solennel=scrutins["mode_scrutin"].fillna("").str.contains("solennel").astype(int),
        demandeur_categorie=[d.categorie for d in demandeurs],
        demandeur_groupes=[d.groupes for d in demandeurs],
        auteur_categorie=[a.categorie for a in auteurs],
        auteur_id=[annuaire.trouver(a.nom, a.civilite) for a in auteurs],
        mois_depuis_debut=(scrutins["date"] - DEBUT_LEGISLATURE).dt.days / 30.44,
    )
    resultat["auteur_groupe"] = groupe_a_la_date(
        resultat[["auteur_id", "date"]].rename(columns={"auteur_id": "depute_id"}), sources.appartenances
    )
    return pd.concat([resultat, periode_gouvernement(resultat["date"], sources.gouvernements)], axis=1)


def groupe_a_la_date(lignes: pd.DataFrame, appartenances: pd.DataFrame) -> pd.Series:
    """Groupe de `depute_id` à `date` d'après les périodes d'appartenance (None si inconnu)."""
    cles = lignes.reset_index(names="_ligne").dropna(subset=["depute_id"])
    jointure = cles.merge(appartenances, on="depute_id", how="inner")
    dans_periode = (jointure["debut"] <= jointure["date"]) & (jointure["fin"].isna() | (jointure["date"] <= jointure["fin"]))
    trouve = jointure.loc[dans_periode].drop_duplicates("_ligne").set_index("_ligne")["groupe"]
    return trouve.reindex(range(len(lignes))).set_axis(lignes.index)


def periode_gouvernement(dates: pd.Series, gouvernements: pd.DataFrame) -> pd.DataFrame:
    """Gouvernement en fonction à chaque date (début inclus, fin exclue) et groupes qui y participent."""
    periodes = [
        (g["debut"], g["fin"] if pd.notna(g["fin"]) else pd.Timestamp.max, g) for _, g in gouvernements.iterrows()
    ]

    def en_fonction(date: pd.Timestamp) -> tuple[object, tuple[str, ...], tuple[str, ...]]:
        for debut, fin, g in periodes:
            if debut <= date < fin:
                return g["gouvernement"], tuple(g["groupes_participants"]), tuple(g["groupes_soutien_ambigu"])
        return None, (), ()

    lignes = [en_fonction(d) for d in dates]
    return pd.DataFrame(
        lignes, index=dates.index, columns=["periode_gouvernement", "groupes_gouvernement", "groupes_soutien_ambigu"]
    )


# --- Historique du député (scrutins strictement antérieurs) ------------------------------


def historique_depute(obs: pd.DataFrame) -> pd.DataFrame:
    """Nombre de votes passés et taux de dissidence passés (global, récent, opposé)."""
    obs = obs.sort_values(["depute_id", "numero"], kind="stable")
    par_depute = obs.groupby("depute_id", sort=False)
    nb = par_depute.cumcount()
    dissidences_passees = par_depute["dissident"].cumsum() - obs["dissident"]
    opposees_passees = par_depute["dissident_oppose"].cumsum() - obs["dissident_oppose"]
    recente = par_depute["dissident"].transform(
        lambda s: s.shift(1).rolling(FENETRE_RECENTE, min_periods=1).mean()
    )
    return obs.assign(
        nb_votes_passes=nb,
        taux_dissidence_passe=(dissidences_passees / nb).where(nb > 0),
        taux_dissidence_oppose_passe=(opposees_passees / nb).where(nb > 0),
        taux_dissidence_recente=recente,
    )


def participation(obs: pd.DataFrame, sources: Sources) -> pd.Series:
    """Part des scrutins passés (depuis le début du mandat) où le député s'est exprimé."""
    scrutins = sources.scrutins.sort_values("numero", ignore_index=True)
    rang = pd.Series(np.arange(len(scrutins)), index=scrutins["scrutin_id"])  # scrutins strictement antérieurs

    exprimes = sources.votes.loc[sources.votes["position"].isin(POSITIONS_EXPRIMEES), ["scrutin_id", "depute_id"]]
    exprimes = exprimes.assign(numero=exprimes["scrutin_id"].map(scrutins.set_index("scrutin_id")["numero"]))
    exprimes = exprimes.sort_values(["depute_id", "numero"])
    exprimes["exprimes_avant"] = exprimes.groupby("depute_id").cumcount()

    debut_mandat = sources.mandats.groupby("depute_id")["debut"].min()
    dates = scrutins["date"].to_numpy()
    scrutins_avant_mandat = pd.Series(
        np.searchsorted(dates, debut_mandat.to_numpy(), side="left"), index=debut_mandat.index
    )

    lignes = obs[["scrutin_id", "depute_id"]].merge(
        exprimes[["scrutin_id", "depute_id", "exprimes_avant"]], on=["scrutin_id", "depute_id"], how="left"
    )
    possibles = lignes["scrutin_id"].map(rang).to_numpy() - lignes["depute_id"].map(scrutins_avant_mandat).to_numpy()
    taux = lignes["exprimes_avant"].to_numpy() / np.where(possibles > 0, possibles, np.nan)
    return pd.Series(np.clip(taux, 0, 1), index=obs.index)


# --- Historique du groupe (scrutins strictement antérieurs) ------------------------------


def division_passee(obs: pd.DataFrame, cles: list[str]) -> pd.DataFrame:
    """Taux de dissidence passé des membres d'un groupe (éventuellement par thème).

    On agrège par scrutin, puis on cumule en excluant le scrutin courant : tous les membres
    du groupe présents sur ce scrutin reçoivent la même valeur, qui ne dépend d'aucun vote
    de ce scrutin.
    """
    par_scrutin = (
        obs.groupby(cles + ["numero"])["dissident"].agg(["sum", "size"]).reset_index().sort_values(cles + ["numero"])
    )
    cumul = par_scrutin.groupby(cles)[["sum", "size"]].cumsum() - par_scrutin[["sum", "size"]]
    return par_scrutin[cles + ["numero"]].assign(
        taux=(cumul["sum"] / cumul["size"]).where(cumul["size"] > 0), nb=cumul["size"]
    )


# --- Assemblage --------------------------------------------------------------------------


def _relation_auteur(ligne_auteur: str, auteur_id: float, auteur_groupe: object, depute_id: int, groupe: str) -> str:
    if ligne_auteur != "depute":
        return ligne_auteur  # gouvernement, commission, inconnu, sans_objet
    if pd.isna(auteur_id):
        return "depute_non_identifie"
    if int(auteur_id) == depute_id:
        return "lui_meme"
    return "meme_groupe" if auteur_groupe == groupe else "autre_groupe"


def ajouter_variables(obs: pd.DataFrame, sources: Sources) -> pd.DataFrame:
    """Ajoute toutes les variables aux observations (sorties de cible.observations)."""
    scrutins = caracteristiques_scrutins(sources)
    df = obs.merge(scrutins, on="scrutin_id", how="left", validate="many_to_one")
    df = df.merge(sources.deputes, on="depute_id", how="left", validate="many_to_one")
    df = historique_depute(df)
    df["taux_participation_passe"] = participation(df, sources)

    groupe = division_passee(df, ["groupe"]).rename(columns={"taux": "division_groupe_passee"})
    groupe_theme = division_passee(df, ["groupe", "theme"]).rename(
        columns={"taux": "division_groupe_theme_passee", "nb": "nb_votes_groupe_theme_passes"}
    )
    df = df.merge(groupe.drop(columns="nb"), on=["groupe", "numero"], how="left")
    df = df.merge(groupe_theme, on=["groupe", "theme", "numero"], how="left")

    df["femme"] = (df["civilite"] == "Mme").astype(int)
    df["age"] = (df["date"] - df["date_naissance"]).dt.days / 365.25
    df["groupe_au_gouvernement"] = [int(g in p) for g, p in zip(df["groupe"], df["groupes_gouvernement"])]
    df["groupe_soutien_ambigu"] = [int(g in p) for g, p in zip(df["groupe"], df["groupes_soutien_ambigu"])]
    df["demandeur_mon_groupe"] = [int(g in d) for g, d in zip(df["groupe"], df["demandeur_groupes"])]
    df["auteur_relation"] = [
        _relation_auteur(c, a, ag, d, g)
        for c, a, ag, d, g in zip(df["auteur_categorie"], df["auteur_id"], df["auteur_groupe"], df["depute_id"], df["groupe"])
    ]
    df["auteur_est_le_depute"] = (df["auteur_relation"] == "lui_meme").astype(int)
    return df.sort_values(["numero", "depute_id"], ignore_index=True)
