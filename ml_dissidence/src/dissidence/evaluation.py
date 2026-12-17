"""Protocole d'évaluation commun à tous les notebooks.

- Validation croisée `StratifiedGroupKFold` sur la période d'entraînement, **groupée par scrutin** : un même
  scrutin n'est jamais à la fois dans les données d'apprentissage et de validation (sinon le modèle verrait
  les votes des collègues du même scrutin, ce qui gonflerait artificiellement les scores). « Stratifiée » :
  chaque pli garde à peu près le même taux de dissidence.
- Métrique principale : PR-AUC (précision moyenne), adaptée à une classe rare. Secondaires : ROC-AUC, score
  de Brier (qualité des probabilités), et précision / rappel / F1 sur la classe « dissident » à un seuil
  choisi **sur les plis d'apprentissage** puis appliqué tel quel au pli de validation.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.calibration import calibration_curve
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedGroupKFold

from dissidence.config import GRAINE

NB_PLIS = 5
CIBLE = "dissident"
GROUPE_CV = "scrutin_id"

# Une « méthode » reçoit (apprentissage, validation) et renvoie les probabilités de dissidence prédites
# pour l'apprentissage ET la validation (les premières servent à choisir le seuil).
Methode = Callable[[pd.DataFrame, pd.DataFrame], tuple[np.ndarray, np.ndarray]]


def plis(donnees: pd.DataFrame, nb_plis: int = NB_PLIS, graine: int = GRAINE) -> Iterator[tuple[np.ndarray, np.ndarray]]:
    """Indices (positions) d'apprentissage et de validation de chaque pli, groupés par scrutin."""
    decoupe = StratifiedGroupKFold(n_splits=nb_plis, shuffle=True, random_state=graine)
    yield from decoupe.split(np.zeros(len(donnees)), donnees[CIBLE].to_numpy(), donnees[GROUPE_CV].to_numpy())


def seuil_optimal(y: np.ndarray, proba: np.ndarray) -> float:
    """Seuil de probabilité qui maximise le F1 de la classe « dissident »."""
    precision, rappel, seuils = precision_recall_curve(y, proba)
    if len(seuils) == 0:
        return 0.5
    f1 = 2 * precision * rappel / np.clip(precision + rappel, 1e-12, None)
    return float(seuils[int(np.argmax(f1[:-1]))])


def metriques(y: np.ndarray, proba: np.ndarray, seuil: float) -> dict[str, float]:
    predit = (proba >= seuil).astype(int)
    return {
        "pr_auc": average_precision_score(y, proba),
        "roc_auc": roc_auc_score(y, proba) if len(np.unique(y)) > 1 else np.nan,
        "brier": brier_score_loss(y, proba),
        "precision": precision_score(y, predit, zero_division=0),
        "rappel": recall_score(y, predit, zero_division=0),
        "f1": f1_score(y, predit, zero_division=0),
        "seuil": seuil,
        "part_predite_dissidente": float(predit.mean()),
    }


@dataclass(frozen=True)
class ResultatCV:
    nom: str
    par_pli: pd.DataFrame  # une ligne par pli
    proba_hors_pli: np.ndarray  # probabilité prédite pour chaque ligne quand elle était en validation

    def resume(self) -> pd.Series:
        """Moyenne ± écart-type de chaque métrique sur les plis."""
        moyenne, ecart = self.par_pli.mean(numeric_only=True), self.par_pli.std(numeric_only=True)
        return pd.Series({m: f"{moyenne[m]:.4f} ± {ecart[m]:.4f}" for m in moyenne.index if m != "pli"}, name=self.nom)


def valider(
    nom: str, methode: Methode, donnees: pd.DataFrame, nb_plis: int = NB_PLIS, seuil_fixe: float | None = None
) -> ResultatCV:
    """Validation croisée groupée : entraîne sur 4 plis, choisit le seuil sur ces 4 plis, évalue sur le 5e.

    `seuil_fixe` impose le seuil (ex. 1.0 pour « toujours aligné » : personne n'est prédit dissident).
    """
    y = donnees[CIBLE].to_numpy()
    hors_pli = np.full(len(donnees), np.nan)
    lignes = []
    for numero, (app, val) in enumerate(plis(donnees, nb_plis)):
        proba_app, proba_val = methode(donnees.iloc[app], donnees.iloc[val])
        seuil = seuil_fixe if seuil_fixe is not None else seuil_optimal(y[app], proba_app)
        hors_pli[val] = proba_val
        lignes.append({"pli": numero + 1, **metriques(y[val], proba_val, seuil)})
    return ResultatCV(nom, pd.DataFrame(lignes).assign(modele=nom), hors_pli)


def tableau(resultats: list[ResultatCV]) -> pd.DataFrame:
    """Tableau comparatif (une ligne par méthode), trié par PR-AUC moyenne décroissante."""
    moyennes = pd.DataFrame({r.nom: r.par_pli.mean(numeric_only=True) for r in resultats}).T.drop(columns="pli")
    return moyennes.sort_values("pr_auc", ascending=False)


def calibration(y: np.ndarray, proba: np.ndarray, nb_classes: int = 10) -> pd.DataFrame:
    """Probabilité moyenne prédite et fréquence observée par tranche (quantiles) de probabilité."""
    observee, predite = calibration_curve(y, proba, n_bins=nb_classes, strategy="quantile")
    return pd.DataFrame({"proba_predite": predite, "frequence_observee": observee})
