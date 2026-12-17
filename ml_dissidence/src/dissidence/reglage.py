"""Réglage des hyperparamètres avec Optuna, sur la validation croisée groupée par scrutin.

Choix pour tenir dans un temps de calcul raisonnable (4 cœurs) : le réglage se fait sur un **sous-échantillon
de scrutins** de la période d'entraînement (tous les votes de ces scrutins), avec 3 plis. Les meilleurs réglages
sont ensuite ré-évalués sur toute la période d'entraînement avec les 5 plis habituels. Chaque essai est conservé
dans un tableau (exigence du projet : « conserver un tableau des réglages essayés et de leurs scores »).

Optuna propose les réglages successivement : les premiers au hasard, puis en se concentrant sur les zones qui ont
donné de bons scores (algorithme TPE). La graine est fixée : deux exécutions proposent les mêmes réglages.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np
import optuna
import pandas as pd

from dissidence.config import GRAINE
from dissidence.evaluation import GROUPE_CV, Methode, valider

Proposition = Callable[[optuna.Trial], dict[str, Any]]


def sous_echantillon_scrutins(donnees: pd.DataFrame, part: float, graine: int = GRAINE) -> pd.DataFrame:
    """Tous les votes d'une partie `part` des scrutins, tirés au hasard."""
    scrutins = donnees[GROUPE_CV].unique()
    rng = np.random.default_rng(graine)
    choisis = rng.choice(scrutins, size=max(1, int(len(scrutins) * part)), replace=False)
    return donnees[donnees[GROUPE_CV].isin(choisis)].reset_index(drop=True)


def proposer_logistique(essai: optuna.Trial) -> dict[str, Any]:
    return {
        "alpha": essai.suggest_float("alpha", 0.1, 1000.0, log=True),
        "poids": essai.suggest_categorical("poids", ["balanced", None]),
    }


def proposer_lightgbm(essai: optuna.Trial) -> dict[str, Any]:
    return {
        "n_estimators": essai.suggest_int("n_estimators", 100, 800, step=100),
        "learning_rate": essai.suggest_float("learning_rate", 0.02, 0.2, log=True),
        "num_leaves": essai.suggest_int("num_leaves", 15, 255, log=True),
        "min_child_samples": essai.suggest_int("min_child_samples", 20, 2000, log=True),
        "colsample_bytree": essai.suggest_float("colsample_bytree", 0.4, 1.0),
        "subsample": essai.suggest_float("subsample", 0.5, 1.0),
        "reg_lambda": essai.suggest_float("reg_lambda", 1e-3, 10.0, log=True),
        # 1 = pas de repondération ; ~27 = autant de poids total aux dissidences qu'aux votes alignés
        "scale_pos_weight": essai.suggest_float("scale_pos_weight", 1.0, 27.0, log=True),
    }


def regler(
    nom: str,
    fabrique: Callable[..., Methode],
    proposition: Proposition,
    donnees: pd.DataFrame,
    nb_essais: int,
    nb_plis: int = 3,
) -> tuple[dict[str, Any], pd.DataFrame]:
    """Cherche les hyperparamètres qui maximisent la PR-AUC moyenne ; renvoie le meilleur réglage et le tableau des essais."""
    optuna.logging.set_verbosity(optuna.logging.WARNING)

    def objectif(essai: optuna.Trial) -> float:
        parametres = proposition(essai)
        resultat = valider(nom, fabrique(**parametres), donnees, nb_plis=nb_plis)
        essai.set_user_attr("pr_auc_ecart_type", float(resultat.par_pli["pr_auc"].std()))
        essai.set_user_attr("roc_auc", float(resultat.par_pli["roc_auc"].mean()))
        return float(resultat.par_pli["pr_auc"].mean())

    etude = optuna.create_study(direction="maximize", sampler=optuna.samplers.TPESampler(seed=GRAINE))
    etude.optimize(objectif, n_trials=nb_essais)
    essais = etude.trials_dataframe(attrs=("number", "value", "params", "user_attrs", "duration"))
    essais = essais.rename(columns={"number": "essai", "value": "pr_auc"}).sort_values("pr_auc", ascending=False)
    essais["duree_s"] = essais.pop("duration").dt.total_seconds().round(1)
    essais.columns = [c.removeprefix("params_").removeprefix("user_attrs_") for c in essais.columns]
    return proposition(optuna.trial.FixedTrial(etude.best_params)), essais.reset_index(drop=True)
