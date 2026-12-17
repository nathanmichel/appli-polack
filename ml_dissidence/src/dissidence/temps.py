"""Approfondissement 2 : la performance tient-elle dans le temps ?

**Validation temporelle à fenêtre croissante.** On découpe la législature en périodes successives (par exemple
de 2 mois). Pour chaque période : on entraîne sur **tout ce qui précède** (fenêtre d'apprentissage qui grandit),
puis on évalue sur la période elle-même. On répète en avançant. Contrairement à la validation croisée aléatoire,
le modèle est toujours évalué sur des scrutins **futurs** par rapport à ce qu'il a appris : c'est la situation
réelle d'utilisation.

On compare aussi un **modèle figé** (entraîné une seule fois sur le début de la législature et jamais mis à jour)
à ces modèles réentraînés : l'écart dit s'il faut réentraîner régulièrement.

Les hyperparamètres sont ceux retenus au notebook 03 (aucun nouveau réglage).
"""

from __future__ import annotations

from itertools import pairwise

import pandas as pd

from dissidence.evaluation import CIBLE, Methode, metriques


def fenetres_croissantes(dates: pd.Series, debut: str | pd.Timestamp, pas_mois: int) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """Périodes de validation [début, fin[ successives de `pas_mois` mois, de `debut` à la dernière date."""
    debut = pd.Timestamp(debut)
    fin_donnees = dates.max() + pd.Timedelta(days=1)
    bornes = list(pd.date_range(debut, fin_donnees, freq=pd.DateOffset(months=pas_mois)))
    if bornes[-1] < fin_donnees:
        bornes.append(fin_donnees)
    return list(pairwise(bornes))


def evaluer_fenetres(
    donnees: pd.DataFrame,
    methodes: dict[str, Methode],
    fenetres: list[tuple[pd.Timestamp, pd.Timestamp]],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Entraîne chaque méthode sur tout ce qui précède chaque période et l'évalue sur la période.

    Renvoie (scores : une ligne par période et par méthode, prédictions : la probabilité donnée à chaque vote
    par le modèle entraîné sur son passé — chaque vote n'est prédit qu'une fois).
    """
    scores, predictions = [], []
    for debut, fin in fenetres:
        apprentissage = donnees[donnees["date"] < debut]
        validation = donnees[(donnees["date"] >= debut) & (donnees["date"] < fin)]
        if validation.empty or validation[CIBLE].nunique() < 2:
            continue
        sortie = validation[["scrutin_id", "depute_id", "date", CIBLE]].copy()
        for nom, methode in methodes.items():
            proba = methode(apprentissage, validation)[1]
            sortie[f"proba_{nom}"] = proba
            scores.append({
                "debut": debut, "fin": fin, "methode": nom,
                "votes_apprentissage": len(apprentissage), "votes_validation": len(validation),
                "taux_dissidence": float(validation[CIBLE].mean()),
                **metriques(validation[CIBLE].to_numpy(), proba, seuil=0.5),
            })
        predictions.append(sortie)
    colonnes = ["debut", "fin", "methode", "votes_apprentissage", "votes_validation", "taux_dissidence", "pr_auc",
                "roc_auc", "brier"]
    return pd.DataFrame(scores)[colonnes], pd.concat(predictions, ignore_index=True)
