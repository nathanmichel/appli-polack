# Données

Aucune grosse donnée n'est versionnée : tout se regénère à partir des données ouvertes de l'Assemblée nationale.

| Fichier | Versionné | Contenu |
|---|---|---|
| `gouvernements.csv` | oui | Gouvernements successifs (début inclus, fin exclue) et groupes qui y participent ; une source par ligne |
| `jeu_dissidence.parquet` | non (~50 Mo) | Jeu final : une ligne par couple (député, scrutin) |
| `dictionnaire_des_variables.txt` | oui | Description de chacune des 44 colonnes (texte brut, à joindre quand on partage le jeu) |
| `jeu_dissidence.json` | non | Métadonnées du jeu : date d'extraction, exclusions, taux, découpage, liste des variables |

## Regénérer

Depuis la racine du dépôt :

```bash
uv run python -m scripts.import_fr_assemblee          # 1. base SQLite data/parlement.db (~3 min, ~120 Mo téléchargés)
uv run --group ml python -m dissidence.jeu_de_donnees # 2. data/jeu_dissidence.parquet (~30 s)
```

Pour travailler sur une autre base : `DISSIDENCE_BASE=/chemin/vers/base.db uv run --group ml python -m dissidence.jeu_de_donnees`.

Les données évoluent chaque jour (nouveaux scrutins) : la date d'extraction est enregistrée dans les métadonnées.
Pour comparer des résultats entre membres du groupe, **utilisez le même fichier Parquet** (partagez-le, par
exemple sur un drive) plutôt que de le regénérer chacun de son côté.

## Colonnes principales

- Identifiants et libellés : `scrutin_id`, `scrutin_uid`, `numero`, `date`, `titre`, `dossier_titre`,
  `depute_id`, `depute_uid`, `prenom`, `nom`.
- Vote (jamais utilisé comme variable) : `position`, `position_voulue` (mise au point),
  `groupe_pour` / `groupe_contre` / `groupe_abstention` / `groupe_votants` (décomptes du groupe hors député).
- Cibles : `dissident` (variante A, retenue), `dissident_oppose` (variante B).
- Variables du modèle : liste `VARIABLES` dans `src/dissidence/variables.py` (aussi dans le JSON).
- Découpage : `jeu` = `entrainement` ou `test`.
