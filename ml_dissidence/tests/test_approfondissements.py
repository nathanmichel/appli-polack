"""Bootstrap groupé par scrutin (approfondissement 1) et fenêtres temporelles (approfondissement 2)."""

from __future__ import annotations

from itertools import pairwise

import numpy as np
import pandas as pd
from dissidence.baselines import dissidence_recente
from dissidence.categories import intervalle_bootstrap, metriques_par_categorie, pr_auc
from dissidence.temps import evaluer_fenetres, fenetres_croissantes


def _votes(n_scrutins: int = 120, par_scrutin: int = 30, graine: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(graine)
    n = n_scrutins * par_scrutin
    proba = rng.uniform(0, 0.3, n)
    return pd.DataFrame({
        "scrutin_id": np.repeat(np.arange(n_scrutins), par_scrutin),
        "date": np.repeat(pd.date_range("2025-01-01", periods=n_scrutins, freq="3D"), par_scrutin),
        "depute_id": np.tile(np.arange(par_scrutin), n_scrutins),
        "groupe": np.where(np.arange(n) % 3 == 0, "A", "B"),
        "proba": proba,
        "taux_dissidence_recente": proba,
        "dissident": (rng.uniform(size=n) < proba).astype(int),
    })


def test_bootstrap_interval_contains_the_estimate_and_is_reproducible() -> None:
    votes = _votes()
    args = (votes["dissident"].to_numpy(), votes["proba"].to_numpy(), votes["scrutin_id"].to_numpy(), pr_auc)

    estimation, bas, haut = intervalle_bootstrap(*args, nb_tirages=50)

    assert bas <= estimation <= haut
    assert intervalle_bootstrap(*args, nb_tirages=50) == (estimation, bas, haut)


def test_bootstrap_resamples_whole_votes() -> None:
    # Un seul scrutin : tirer des scrutins entiers redonne toujours le même échantillon → intervalle nul.
    votes = _votes(n_scrutins=1, par_scrutin=200)
    _, bas, haut = intervalle_bootstrap(
        votes["dissident"].to_numpy(), votes["proba"].to_numpy(), votes["scrutin_id"].to_numpy(), pr_auc, nb_tirages=20)

    assert bas == haut


def test_small_categories_are_flagged() -> None:
    petit = metriques_par_categorie(_votes(n_scrutins=20), "groupe", "proba", seuil=0.2, nb_tirages=20)
    grand = metriques_par_categorie(_votes(n_scrutins=120), "groupe", "proba", seuil=0.2, nb_tirages=20)

    assert set(petit["groupe"]) == {"A", "B"}
    assert petit["trop_petite"].all()  # 20 scrutins seulement : trop peu pour conclure
    assert not grand["trop_petite"].any()  # 120 scrutins et plus de 100 dissidences par groupe
    assert {"pr_auc_bas", "pr_auc_haut", "rappel", "calibration"} <= set(petit.columns)


def test_windows_follow_each_other_without_overlap() -> None:
    dates = pd.Series(pd.date_range("2025-01-01", "2025-12-31", freq="D"))
    fenetres = fenetres_croissantes(dates, "2025-04-01", pas_mois=2)

    assert fenetres[0][0] == pd.Timestamp("2025-04-01")
    assert all(fin == debut_suivant for (_, fin), (debut_suivant, _) in pairwise(fenetres))
    assert fenetres[-1][1] > dates.max()


def test_each_window_is_trained_only_on_earlier_votes() -> None:
    votes = _votes()
    vus: list[tuple[pd.Timestamp, pd.Timestamp]] = []

    def espion(apprentissage: pd.DataFrame, validation: pd.DataFrame):
        vus.append((apprentissage["date"].max(), validation["date"].min()))
        return dissidence_recente(apprentissage, validation)

    scores, predictions = evaluer_fenetres(votes, {"b2b": espion}, fenetres_croissantes(votes["date"], "2025-06-01", 2))

    assert vus and all(fin_app < debut_val for fin_app, debut_val in vus)
    assert len(predictions) == predictions[["scrutin_id", "depute_id"]].drop_duplicates().shape[0]  # chaque vote une fois
    assert (scores["votes_apprentissage"].diff().dropna() > 0).all()  # la fenêtre d'apprentissage grandit
