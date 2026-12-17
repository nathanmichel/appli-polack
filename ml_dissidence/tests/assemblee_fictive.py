"""Une petite Assemblée fictive, construite pour vérifier les règles à la main."""

from __future__ import annotations

import numpy as np
import pandas as pd
from dissidence.extraction import Sources

NOMS = ["Martin", "Bernard", "Le Coq", "Dubois", "Petit", "Durand", "Leroy", "Moreau", "Simon", "Laurent"]


def sources_fictives(nb_scrutins: int = 40, graine: int = 0) -> Sources:
    """10 députés : 1 à 5 dans le groupe A, 6 à 9 dans le groupe B, 10 non inscrit.

    Les votes sont tirés au hasard, avec une forte discipline de groupe : chaque groupe a
    une ligne par scrutin, que ses membres suivent 9 fois sur 10.
    """
    rng = np.random.default_rng(graine)
    deputes = pd.DataFrame(
        {
            "depute_id": range(1, 11),
            "depute_uid": [f"PA{i}" for i in range(1, 11)],
            "civilite": ["M.", "Mme"] * 5,
            "prenom": [f"Prenom{i}" for i in range(1, 11)],
            "nom": NOMS,
            "date_naissance": pd.to_datetime("1970-01-01") + pd.to_timedelta(rng.integers(0, 9000, 10), unit="D"),
        }
    )
    groupe_de = {i: "A" if i <= 5 else "B" if i <= 9 else "NI" for i in range(1, 11)}
    dates = pd.date_range("2025-01-01", periods=nb_scrutins, freq="D")
    titres = [
        f"l'amendement n° {k} de M. {NOMS[k % 10]} à l'article 2 du projet de loi de finances pour 2025 (première lecture)."
        if k % 3
        else "l'ensemble de la proposition de loi relative à la santé (première lecture)."
        for k in range(1, nb_scrutins + 1)
    ]
    scrutins = pd.DataFrame(
        {
            "scrutin_id": range(101, 101 + nb_scrutins),
            "scrutin_uid": [f"VT{k}" for k in range(1, nb_scrutins + 1)],
            "numero": range(1, nb_scrutins + 1),
            "date": dates,
            "titre": titres,
            "type_scrutin": ["amendement" if k % 3 else "ensemble" for k in range(1, nb_scrutins + 1)],
            "mode_scrutin": "scrutin public ordinaire",
            "demandeur": 'Président du groupe "Groupe Alpha"',
            "resultat": "rejeté",
            "dossier_titre": None,
        }
    )
    positions = np.array(["pour", "contre", "abstention"])
    lignes = []
    for scrutin_id in scrutins["scrutin_id"]:
        ligne = {"A": rng.choice(positions[:2]), "B": rng.choice(positions[:2]), "NI": rng.choice(positions)}
        for depute_id, groupe in groupe_de.items():
            position = ligne[groupe] if rng.random() < 0.9 else rng.choice(positions)
            lignes.append((scrutin_id, depute_id, groupe, position, None))
    votes = pd.DataFrame(lignes, columns=["scrutin_id", "depute_id", "groupe", "position", "position_voulue"])
    debut = pd.Timestamp("2024-07-07")
    return Sources(
        votes=votes,
        scrutins=scrutins,
        deputes=deputes,
        mandats=pd.DataFrame({"depute_id": range(1, 11), "debut": debut, "fin": pd.NaT}),
        appartenances=pd.DataFrame(
            {"depute_id": list(groupe_de), "groupe": list(groupe_de.values()), "debut": debut, "fin": pd.NaT}
        ),
        groupes=pd.DataFrame({"groupe": ["A", "B", "NI"], "nom_complet": ["Groupe Alpha", "Groupe Beta", "Non inscrit"]}),
        gouvernements=pd.DataFrame(
            {
                "gouvernement": ["Fictif"],
                "debut": [pd.Timestamp("2024-01-01")],
                "fin": [pd.NaT],
                "statut": ["plein exercice"],
                "groupes_participants": [["A"]],
                "groupes_soutien_ambigu": [[]],
            }
        ),
    )

