"""Construction et sauvegarde du jeu de données final.

Usage (depuis la racine du dépôt) :
    uv run --group ml python -m dissidence.jeu_de_donnees

Écrit data/jeu_dissidence.parquet ; les métadonnées (date d'extraction, dernier scrutin,
exclusions, découpage) sont stockées DANS le fichier Parquet et recopiées dans
data/jeu_dissidence.json pour être lisibles sans Python.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from dissidence.cible import observations
from dissidence.config import BASE_SQLITE, GOUVERNEMENTS, JEU_DE_DONNEES, PART_TEST
from dissidence.extraction import Sources, charger_sources
from dissidence.variables import VARIABLES, ajouter_variables

logger = logging.getLogger(__name__)

CLE_METADONNEES = b"dissidence"

# Colonnes conservées : identifiants et libellés (pour l'analyse des erreurs), cibles,
# variables, et quelques colonnes d'analyse qui ne sont PAS des variables du modèle.
COLONNES_ANALYSE = [
    "scrutin_id", "scrutin_uid", "numero", "date", "titre", "dossier_titre", "resultat",
    "depute_id", "depute_uid", "prenom", "nom", "position", "position_voulue",
    "groupe_pour", "groupe_contre", "groupe_abstention", "groupe_votants", "auteur_categorie",
]
CIBLES = ["dissident", "dissident_oppose"]


def decoupage_temporel(numeros: pd.Series, part_test: float = PART_TEST) -> pd.Series:
    """« test » pour les derniers `part_test` des scrutins (ordre chronologique), sinon « entrainement »."""
    scrutins = np.sort(numeros.unique())
    premier_test = scrutins[int(np.floor(len(scrutins) * (1 - part_test)))]
    return pd.Series(np.where(numeros >= premier_test, "test", "entrainement"), index=numeros.index)


def construire(sources: Sources) -> tuple[pd.DataFrame, dict]:
    obs, exclusions = observations(sources.votes)
    jeu = ajouter_variables(obs, sources)
    jeu["jeu"] = decoupage_temporel(jeu["numero"])
    colonnes = list(dict.fromkeys(COLONNES_ANALYSE + CIBLES + VARIABLES + ["jeu"]))
    jeu = jeu[colonnes]

    test = jeu["jeu"] == "test"
    metadonnees = {
        "date_extraction": dt.datetime.now(dt.UTC).astimezone().isoformat(timespec="seconds"),
        "premier_scrutin": str(jeu["date"].min().date()),
        "dernier_scrutin": str(jeu["date"].max().date()),
        "observations": len(jeu),
        "exclusions": exclusions,
        "taux_dissidence": float(jeu["dissident"].mean()),
        "taux_dissidence_oppose": float(jeu["dissident_oppose"].mean()),
        "test": {
            "part_des_scrutins": PART_TEST,
            "debut": str(jeu.loc[test, "date"].min().date()),
            "observations": int(test.sum()),
        },
        "variables": VARIABLES,
    }
    return jeu, metadonnees


def sauvegarder(jeu: pd.DataFrame, metadonnees: dict, chemin: Path) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    table = pa.Table.from_pandas(jeu, preserve_index=False)
    texte = json.dumps(metadonnees, ensure_ascii=False, indent=2)
    table = table.replace_schema_metadata({**(table.schema.metadata or {}), CLE_METADONNEES: texte.encode()})
    pq.write_table(table, chemin)
    chemin.with_suffix(".json").write_text(texte + "\n", encoding="utf-8")


def charger(chemin: Path = JEU_DE_DONNEES) -> tuple[pd.DataFrame, dict]:
    """Relit le jeu et ses métadonnées (à utiliser dans les notebooks)."""
    if not chemin.exists():
        raise FileNotFoundError(f"{chemin} absent : lancez `uv run --group ml python -m dissidence.jeu_de_donnees`")
    table = pq.read_table(chemin)
    return table.to_pandas(), json.loads(table.schema.metadata[CLE_METADONNEES])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", type=Path, default=BASE_SQLITE, help="base SQLite du pipeline")
    parser.add_argument("--sortie", type=Path, default=JEU_DE_DONNEES)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")

    jeu, metadonnees = construire(charger_sources(args.base, GOUVERNEMENTS))
    sauvegarder(jeu, metadonnees, args.sortie)
    logger.info(
        "%d observations, dissidence %.2f %%, test à partir du %s → %s",
        len(jeu), 100 * metadonnees["taux_dissidence"], metadonnees["test"]["debut"], args.sortie,
    )


if __name__ == "__main__":
    main()
