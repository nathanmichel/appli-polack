"""Fuite de données : aucune variable ne doit dépendre du futur ni du vote du député lui-même."""

from __future__ import annotations

import dataclasses

import numpy as np
import pandas as pd
from assemblee_fictive import sources_fictives
from dissidence.cible import observations
from dissidence.extraction import Sources
from dissidence.variables import VARIABLES, ajouter_variables

CLE = ["scrutin_id", "depute_id"]
INTERDITES = {"position", "position_voulue", "dissident", "dissident_oppose", "groupe_pour", "groupe_contre",
              "groupe_abstention", "groupe_votants", "par_delegation", "resultat"}


def _jeu(sources: Sources) -> pd.DataFrame:
    obs, _ = observations(sources.votes)
    return ajouter_variables(obs, sources).set_index(CLE).sort_index()


def _avec_votes(sources: Sources, votes: pd.DataFrame) -> Sources:
    return dataclasses.replace(sources, votes=votes)


def test_model_variables_never_include_the_vote_or_current_group_counts() -> None:
    assert not INTERDITES & set(VARIABLES)


def test_changing_future_votes_does_not_change_past_variables(sources: Sources) -> None:
    avant = _jeu(sources)
    seuil = 101 + 25  # scrutins numérotés 1 à 40 (identifiants 101 à 140)
    votes = sources.votes.copy()
    futur = votes["scrutin_id"] > seuil
    rng = np.random.default_rng(1)
    votes.loc[futur, "position"] = rng.choice(["pour", "contre", "abstention"], futur.sum())

    apres = _jeu(_avec_votes(sources, votes))

    passe = avant.index.get_level_values("scrutin_id") <= seuil
    pd.testing.assert_frame_equal(avant.loc[passe, VARIABLES], apres.loc[apres.index.isin(avant.index[passe]), VARIABLES])


def test_changing_the_members_own_vote_does_not_change_his_variables(sources: Sources) -> None:
    avant = _jeu(sources)
    cible = (120, 3)
    votes = sources.votes.copy()
    ligne = (votes["scrutin_id"] == cible[0]) & (votes["depute_id"] == cible[1])
    ancienne = votes.loc[ligne, "position"].item()
    votes.loc[ligne, "position"] = "contre" if ancienne != "contre" else "pour"

    apres = _jeu(_avec_votes(sources, votes))

    assert avant.loc[cible, "dissident"] != apres.loc[cible, "dissident"] or ancienne == "abstention"
    pd.testing.assert_series_equal(avant.loc[cible, VARIABLES], apres.loc[cible, VARIABLES], check_names=False)


def test_history_counts_only_strictly_earlier_votes(sources: Sources) -> None:
    jeu = _jeu(sources).reset_index().sort_values(["depute_id", "scrutin_id"])
    premier = jeu.groupby("depute_id").head(1)

    assert (premier["nb_votes_passes"] == 0).all()
    assert premier["taux_dissidence_passe"].isna().all()
    assert (jeu.groupby("depute_id")["nb_votes_passes"].diff().dropna() == 1).all()

    depute = jeu[jeu["depute_id"] == 1].reset_index(drop=True)
    attendu = depute["dissident"].shift(1).expanding().mean()
    pd.testing.assert_series_equal(depute["taux_dissidence_passe"], attendu, check_names=False)


def test_group_history_is_the_same_for_every_member_on_a_given_vote(sources: Sources) -> None:
    jeu = _jeu(sources).reset_index()
    valeurs = jeu.groupby(["scrutin_id", "groupe"])["division_groupe_passee"].nunique(dropna=False)

    assert (valeurs == 1).all()


def test_scrutin_and_member_features_are_filled(sources: Sources) -> None:
    jeu = _jeu(sources)

    assert set(jeu["theme"]) <= {"budget", "sante_fin_de_vie"}
    assert set(jeu["auteur_relation"]) <= {"lui_meme", "meme_groupe", "autre_groupe", "sans_objet"}
    assert jeu.loc[jeu["groupe"] == "A", "demandeur_mon_groupe"].eq(1).all()
    assert jeu.loc[jeu["groupe"] == "A", "groupe_au_gouvernement"].eq(1).all()
    assert jeu.loc[jeu["groupe"] == "B", "groupe_au_gouvernement"].eq(0).all()
    assert jeu["taux_participation_passe"].dropna().between(0, 1).all()


def test_dataset_builds_on_other_random_assemblies() -> None:
    for graine in range(3):
        assert len(_jeu(sources_fictives(graine=graine))) > 0
