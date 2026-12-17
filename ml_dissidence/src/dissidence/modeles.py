"""Les deux modèles comparés : régression logistique et gradient boosting (LightGBM).

Les deux reçoivent exactement les mêmes variables (`VARIABLES`, voir variables.py) et se branchent sur le
même protocole (`evaluation.valider`).

- **Régression logistique** (modèle 1) : interprétable par ses coefficients. Elle exige une préparation :
  valeurs manquantes remplacées par la médiane (avec un indicateur « était manquant »), variables numériques
  standardisées (moyenne 0, écart-type 1, pour que les coefficients soient comparables), catégories encodées en
  colonnes 0/1 (« one-hot »). Le déséquilibre est géré par la pondération des classes (`class_weight`).
- **LightGBM** (modèle 2) : des centaines de petits arbres de décision ajoutés les uns après les autres, chacun
  corrigeant les erreurs des précédents. Il gère seul les valeurs manquantes, les catégories et les interactions
  (ex. « ligne d'abstention ET thème santé »). Le déséquilibre est géré par `scale_pos_weight` (poids des
  dissidences), réglé comme un hyperparamètre.
"""

from __future__ import annotations

from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from dissidence.config import GRAINE
from dissidence.evaluation import CIBLE, Methode
from dissidence.variables import (
    VARIABLES,
    VARIABLES_BINAIRES,
    VARIABLES_CATEGORIELLES,
    VARIABLES_NUMERIQUES,
)

NB_COEURS = 4

# --- Modèle 1 : régression logistique ----------------------------------------------------


def regression_logistique(alpha: float = 1.0, poids: str | None = "balanced") -> Pipeline:
    """`alpha` : force de la régularisation (grand alpha = coefficients plus resserrés vers 0, modèle plus prudent)."""
    preparation = ColumnTransformer(
        [
            ("numeriques", make_pipeline(SimpleImputer(strategy="median", add_indicator=True), StandardScaler()),
             VARIABLES_NUMERIQUES),
            ("binaires", SimpleImputer(strategy="most_frequent"), VARIABLES_BINAIRES),
            ("categorielles", OneHotEncoder(handle_unknown="infrequent_if_exist", min_frequency=100),
             VARIABLES_CATEGORIELLES),
        ],
        verbose_feature_names_out=False,
    )
    modele = LogisticRegression(alpha=alpha, class_weight=poids, max_iter=3000, random_state=GRAINE)
    return Pipeline([("preparation", preparation), ("modele", modele)])


def methode_logistique(**parametres: Any) -> Methode:
    def methode(apprentissage: pd.DataFrame, validation: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
        modele = regression_logistique(**parametres).fit(apprentissage[VARIABLES], apprentissage[CIBLE])
        return modele.predict_proba(apprentissage[VARIABLES])[:, 1], modele.predict_proba(validation[VARIABLES])[:, 1]

    return methode


# --- Modèle 2 : LightGBM -------------------------------------------------------------------

PARAMETRES_LGBM_DEFAUT: dict[str, Any] = {
    "n_estimators": 400,
    "learning_rate": 0.05,
    "num_leaves": 63,
    "min_child_samples": 200,
    "subsample": 0.8,
    "subsample_freq": 1,
    "colsample_bytree": 0.8,
    "reg_lambda": 1.0,
    "scale_pos_weight": 1.0,
}


class PreparationLGBM:
    """Convertit les variables catégorielles au type « category » de pandas.

    Les catégories sont apprises sur les données d'apprentissage seulement ; une catégorie inconnue en
    validation devient une valeur manquante (que LightGBM sait traiter).
    """

    def __init__(self) -> None:
        self.categories: dict[str, list[str]] = {}

    def fit(self, donnees: pd.DataFrame) -> PreparationLGBM:
        self.categories = {c: sorted(donnees[c].dropna().astype(str).unique()) for c in VARIABLES_CATEGORIELLES}
        return self

    def transform(self, donnees: pd.DataFrame) -> pd.DataFrame:
        matrice = donnees[VARIABLES].copy()
        for colonne, categories in self.categories.items():
            valeurs = matrice[colonne].astype("string")
            valeurs = valeurs.where(valeurs.isin(categories))  # inconnue → manquante
            matrice[colonne] = pd.Categorical(valeurs, categories=categories)
        return matrice


def lightgbm(**parametres: Any) -> lgb.LGBMClassifier:
    return lgb.LGBMClassifier(
        objective="binary", random_state=GRAINE, n_jobs=NB_COEURS, verbose=-1,
        **{**PARAMETRES_LGBM_DEFAUT, **parametres},
    )


def entrainer_lightgbm(apprentissage: pd.DataFrame, **parametres: Any) -> tuple[PreparationLGBM, lgb.LGBMClassifier]:
    preparation = PreparationLGBM().fit(apprentissage)
    modele = lightgbm(**parametres).fit(preparation.transform(apprentissage), apprentissage[CIBLE])
    return preparation, modele


def methode_lightgbm(**parametres: Any) -> Methode:
    def methode(apprentissage: pd.DataFrame, validation: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
        preparation, modele = entrainer_lightgbm(apprentissage, **parametres)
        return (
            modele.predict_proba(preparation.transform(apprentissage))[:, 1],
            modele.predict_proba(preparation.transform(validation))[:, 1],
        )

    return methode
