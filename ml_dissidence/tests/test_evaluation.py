"""Protocole d'évaluation : plis groupés par scrutin, métriques et choix du seuil."""

from __future__ import annotations

import numpy as np
import pandas as pd

from dissidence.baselines import dissidence_passee, toujours_aligne
from dissidence.evaluation import metriques, plis, seuil_optimal, valider


def _donnees(n_scrutins: int = 200, par_scrutin: int = 20, graine: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(graine)
    passe = rng.uniform(0, 0.2, n_scrutins * par_scrutin)
    return pd.DataFrame(
        {
            "scrutin_id": np.repeat(np.arange(n_scrutins), par_scrutin),
            "taux_dissidence_passe": passe,
            "taux_dissidence_recente": passe,
            "dissident": (rng.uniform(size=n_scrutins * par_scrutin) < passe).astype(int),
        }
    )


def test_a_vote_is_never_split_between_training_and_validation() -> None:
    donnees = _donnees()
    for app, val in plis(donnees):
        assert not set(donnees["scrutin_id"].iloc[app]) & set(donnees["scrutin_id"].iloc[val])


def test_folds_are_reproducible_with_the_fixed_seed() -> None:
    donnees = _donnees()
    premiers = [val for _, val in plis(donnees)]
    seconds = [val for _, val in plis(donnees)]
    assert all(np.array_equal(a, b) for a, b in zip(premiers, seconds))


def test_constant_score_has_pr_auc_equal_to_the_dissent_rate() -> None:
    y = np.array([0] * 96 + [1] * 4)
    resultat = metriques(y, np.full(100, 0.04), seuil=0.5)

    assert resultat["pr_auc"] == 0.04
    assert resultat["roc_auc"] == 0.5


def test_perfect_score_has_pr_auc_of_one_and_the_best_threshold_separates_classes() -> None:
    y = np.array([0, 0, 0, 1, 1])
    proba = np.array([0.1, 0.2, 0.3, 0.8, 0.9])
    seuil = seuil_optimal(y, proba)

    assert metriques(y, proba, seuil)["pr_auc"] == 1.0
    assert 0.3 < seuil <= 0.8
    assert metriques(y, proba, seuil)["f1"] == 1.0


def test_past_dissent_baseline_beats_always_aligned_when_the_past_is_informative() -> None:
    donnees = _donnees()
    aligne = valider("toujours aligné", toujours_aligne, donnees)
    passe = valider("dissidence passée", dissidence_passee, donnees)

    assert passe.par_pli["pr_auc"].mean() > aligne.par_pli["pr_auc"].mean()
    assert not np.isnan(passe.proba_hors_pli).any()  # chaque ligne a été prédite une fois en validation
