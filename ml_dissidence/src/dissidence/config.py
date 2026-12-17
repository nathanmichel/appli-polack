"""Chemins et constantes du projet, réunis ici pour être modifiés à un seul endroit."""

from __future__ import annotations

import os
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]  # dossier ml_dissidence/
DONNEES = RACINE / "data"
FIGURES = RACINE / "figures"
RESULTATS = RACINE / "results"

# Base SQLite construite par le pipeline du dépôt (voir data/README.md pour la regénérer).
BASE_SQLITE = Path(os.environ.get("DISSIDENCE_BASE", RACINE.parent / "data" / "parlement.db"))
JEU_DE_DONNEES = DONNEES / "jeu_dissidence.parquet"
GOUVERNEMENTS = DONNEES / "gouvernements.csv"

GRAINE = 42  # graine unique pour tout ce qui est aléatoire (découpages, modèles)
PART_TEST = 0.20  # derniers 20 % des scrutins, réservés à l'évaluation finale
MIN_VOTANTS_GROUPE = 3  # votants exprimés du groupe, hors député, pour définir une ligne de groupe
FENETRE_RECENTE = 50  # nombre de votes pris en compte pour la dissidence « récente »

POSITIONS_EXPRIMEES = ("pour", "contre", "abstention")
NON_INSCRITS = "NI"
