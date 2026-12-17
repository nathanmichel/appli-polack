"""Modèles et réglage, sur la petite Assemblée fictive."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from assemblee_fictive import sources_fictives
from dissidence.cible import observations
from dissidence.modeles import methode_lightgbm, methode_logistique
from dissidence.reglage import (
    proposer_lightgbm,
    proposer_logistique,
    regler,
    sous_echantillon_scrutins,
)
from dissidence.variables import VARIABLES, VARIABLES_SANS_CALENDRIER, ajouter_variables

PETIT_LGBM = {"n_estimators": 20, "num_leaves": 7, "min_child_samples": 5}


@pytest.fixture(scope="module")
def jeu() -> pd.DataFrame:
    sources = sources_fictives(nb_scrutins=120)
    obs, _ = observations(sources.votes)
    return ajouter_variables(obs, sources)


def _decoupe(jeu: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    return jeu[jeu["numero"] <= 90], jeu[jeu["numero"] > 90]


@pytest.mark.parametrize("methode", [methode_logistique(), methode_lightgbm(**PETIT_LGBM)])
def test_models_return_one_probability_per_row(jeu: pd.DataFrame, methode) -> None:
    apprentissage, validation = _decoupe(jeu)
    proba_app, proba_val = methode(apprentissage, validation)

    assert proba_app.shape == (len(apprentissage),) and proba_val.shape == (len(validation),)
    assert ((proba_val >= 0) & (proba_val <= 1)).all()


@pytest.mark.parametrize("methode", [methode_logistique(), methode_lightgbm(**PETIT_LGBM)])
def test_models_only_read_the_allowed_variables(jeu: pd.DataFrame, methode) -> None:
    apprentissage, validation = _decoupe(jeu)
    reference = methode(apprentissage, validation)[1]

    # On brouille toutes les colonnes qui ne sont pas des variables, y compris la cible de validation.
    brouille = validation.copy()
    for colonne in set(validation.columns) - set(VARIABLES) - {"dissident"}:
        brouille[colonne] = brouille[colonne].sample(frac=1, random_state=0).to_numpy()
    brouille["dissident"] = 1 - brouille["dissident"]

    np.testing.assert_allclose(methode(apprentissage, brouille)[1], reference)


def test_lightgbm_is_reproducible(jeu: pd.DataFrame) -> None:
    apprentissage, validation = _decoupe(jeu)
    premier = methode_lightgbm(**PETIT_LGBM)(apprentissage, validation)[1]
    second = methode_lightgbm(**PETIT_LGBM)(apprentissage, validation)[1]
    np.testing.assert_array_equal(premier, second)


def test_unknown_categories_in_validation_are_tolerated(jeu: pd.DataFrame) -> None:
    apprentissage, validation = _decoupe(jeu)
    validation = validation.assign(theme="theme_jamais_vu", groupe="Groupe nouveau")

    for methode in (methode_logistique(), methode_lightgbm(**PETIT_LGBM)):
        assert np.isfinite(methode(apprentissage, validation)[1]).all()


def test_tuning_keeps_a_table_of_every_trial(jeu: pd.DataFrame) -> None:
    meilleur, essais = regler("logistique", methode_logistique, proposer_logistique, jeu, nb_essais=3, nb_plis=2)

    assert len(essais) == 3 and {"essai", "pr_auc", "alpha", "poids"} <= set(essais.columns)
    assert essais["pr_auc"].iloc[0] == essais["pr_auc"].max()
    assert set(meilleur) == {"alpha", "poids"}


def test_lightgbm_search_space_is_valid() -> None:
    import optuna

    parametres = proposer_lightgbm(optuna.trial.FixedTrial({
        "n_estimators": 100, "learning_rate": 0.05, "num_leaves": 31, "min_child_samples": 100,
        "colsample_bytree": 0.8, "subsample": 0.8, "reg_lambda": 1.0, "scale_pos_weight": 1.0,
    }))
    assert parametres["num_leaves"] == 31


def test_subsample_keeps_whole_votes(jeu: pd.DataFrame) -> None:
    extrait = sous_echantillon_scrutins(jeu, part=0.25)
    tailles = jeu.groupby("scrutin_id").size()

    assert extrait["scrutin_id"].nunique() == int(jeu["scrutin_id"].nunique() * 0.25)
    assert (extrait.groupby("scrutin_id").size() == tailles[extrait["scrutin_id"].unique()]).all()


@pytest.mark.parametrize("fabrique", [methode_logistique, methode_lightgbm])
def test_models_can_be_restricted_to_a_subset_of_variables(jeu: pd.DataFrame, fabrique) -> None:
    apprentissage, validation = _decoupe(jeu)
    parametres = PETIT_LGBM if fabrique is methode_lightgbm else {}
    methode = fabrique(variables=VARIABLES_SANS_CALENDRIER, **parametres)
    reference = methode(apprentissage, validation)[1]

    # Les variables retirées n'ont plus aucun effet.
    modifie = validation.assign(mois_depuis_debut=999.0, periode_gouvernement="Inconnu")
    np.testing.assert_allclose(methode(apprentissage, modifie)[1], reference)
