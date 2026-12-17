"""Les deux baselines : des règles simples que tout modèle doit battre pour être utile.

- **Baseline 1 — « toujours aligné »** : le député suit toujours son groupe. En probabilité, on prédit pour
  tout le monde le taux moyen de dissidence (appris sur les données d'apprentissage) : toutes les lignes ont
  le même score, donc aucune n'est mieux classée qu'une autre. Sa PR-AUC est égale au taux de dissidence.
- **Baseline 2 — « dissidence passée »** : la probabilité qu'un député dévie est son propre taux de dissidence
  passé (scrutins strictement antérieurs). Pour un député sans passé, on prend le taux moyen d'apprentissage.
  Variante 2b : le taux sur ses 50 derniers votes seulement (plus réactif aux changements de comportement).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from dissidence.evaluation import CIBLE


def toujours_aligne(apprentissage: pd.DataFrame, validation: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    taux = apprentissage[CIBLE].mean()
    return np.full(len(apprentissage), taux), np.full(len(validation), taux)


def _taux_passe(colonne: str):
    def methode(apprentissage: pd.DataFrame, validation: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
        defaut = apprentissage[CIBLE].mean()
        return (
            apprentissage[colonne].fillna(defaut).to_numpy(),
            validation[colonne].fillna(defaut).to_numpy(),
        )

    methode.__name__ = f"taux_passe_{colonne}"
    return methode


dissidence_passee = _taux_passe("taux_dissidence_passe")
dissidence_recente = _taux_passe("taux_dissidence_recente")
