"""Approfondissement 1 : le modèle est-il aussi fiable pour toutes les catégories de votes ?

Pour chaque catégorie (groupe, majorité / opposition, type de scrutin, thème), on calcule sur le jeu de test :
- la **PR-AUC** (capacité à classer les dissidences en tête) ;
- le **rappel** au seuil retenu (part des dissidences retrouvées) ;
- la **calibration globale** : probabilité moyenne prédite divisée par le taux réel (1 = parfait, > 1 = le
  modèle surestime la dissidence dans cette catégorie).

**Intervalles de confiance par bootstrap groupé par scrutin.** On rejoue l'expérience 200 fois en tirant au
hasard, avec remise, des **scrutins entiers** (et non des votes isolés : les votes d'un même scrutin se
ressemblent, les tirer séparément donnerait des intervalles trop étroits). L'intervalle à 95 % va du 2,5e au
97,5e centile des 200 valeurs obtenues.

Une catégorie est jugée **trop petite pour conclure** si elle compte moins de 100 dissidences ou moins de
30 scrutins : son intervalle est alors très large.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, recall_score

from dissidence.config import GRAINE

NB_TIRAGES = 200
MIN_DISSIDENCES = 100
MIN_SCRUTINS = 30

Metrique = Callable[[np.ndarray, np.ndarray], float]


def pr_auc(y: np.ndarray, proba: np.ndarray) -> float:
    return float(average_precision_score(y, proba)) if 0 < y.sum() < len(y) else np.nan


def rappel_au_seuil(seuil: float) -> Metrique:
    def rappel(y: np.ndarray, proba: np.ndarray) -> float:
        return float(recall_score(y, proba >= seuil, zero_division=0)) if y.sum() > 0 else np.nan

    return rappel


def calibration_globale(y: np.ndarray, proba: np.ndarray) -> float:
    return float(proba.mean() / y.mean()) if y.sum() > 0 else np.nan


def intervalle_bootstrap(
    y: np.ndarray, proba: np.ndarray, scrutins: np.ndarray, metrique: Metrique,
    nb_tirages: int = NB_TIRAGES, graine: int = GRAINE,
) -> tuple[float, float, float]:
    """(estimation, borne basse, borne haute) à 95 %, en rééchantillonnant des scrutins entiers."""
    codes, uniques = pd.factorize(scrutins)
    ordre = np.argsort(codes, kind="stable")
    bornes = np.searchsorted(codes[ordre], np.arange(len(uniques) + 1))
    blocs = [ordre[bornes[k]:bornes[k + 1]] for k in range(len(uniques))]
    rng = np.random.default_rng(graine)
    valeurs = []
    for _ in range(nb_tirages):
        indices = np.concatenate([blocs[k] for k in rng.integers(0, len(blocs), len(blocs))])
        valeurs.append(metrique(y[indices], proba[indices]))
    valeurs = np.array(valeurs, dtype=float)
    if np.isnan(valeurs).all():
        return metrique(y, proba), np.nan, np.nan
    bas, haut = np.nanpercentile(valeurs, [2.5, 97.5])
    return metrique(y, proba), float(bas), float(haut)


def metriques_par_categorie(
    donnees: pd.DataFrame, colonne: str, proba: str, seuil: float,
    nb_tirages: int = NB_TIRAGES, graine: int = GRAINE,
) -> pd.DataFrame:
    """Une ligne par catégorie de `colonne` : effectifs, PR-AUC, rappel, calibration et leurs intervalles à 95 %."""
    lignes = []
    metriques = {"pr_auc": pr_auc, "rappel": rappel_au_seuil(seuil), "calibration": calibration_globale}
    for categorie, partie in donnees.groupby(colonne, observed=True):
        y, p, s = partie["dissident"].to_numpy(), partie[proba].to_numpy(), partie["scrutin_id"].to_numpy()
        ligne = {
            colonne: categorie,
            "votes": len(partie),
            "scrutins": partie["scrutin_id"].nunique(),
            "dissidences": int(y.sum()),
            "taux_dissidence": float(y.mean()),
        }
        for nom, metrique in metriques.items():
            estimation, bas, haut = intervalle_bootstrap(y, p, s, metrique, nb_tirages, graine)
            ligne |= {nom: estimation, f"{nom}_bas": bas, f"{nom}_haut": haut}
        ligne["trop_petite"] = ligne["dissidences"] < MIN_DISSIDENCES or ligne["scrutins"] < MIN_SCRUTINS
        lignes.append(ligne)
    return pd.DataFrame(lignes).sort_values("votes", ascending=False, ignore_index=True)
