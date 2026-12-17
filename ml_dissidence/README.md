# Prédire la dissidence des députés

Projet d'apprentissage automatique (M1, groupe de 4) construit sur les données ouvertes officielles de
l'Assemblée nationale (17e législature), récupérées par le pipeline du dépôt.

## La question

**Sachant la position majoritaire de son groupe sur un scrutin, un député va-t-il voter contre elle ?**

- **Une observation** = un couple (député, scrutin) où le député a voté pour, contre ou s'est abstenu, en étant
  membre d'un groupe politique ce jour-là.
- **Sortie** : dissident (1) ou aligné (0), avec une probabilité.
- **Utilité** : repérer les textes qui divisent les groupes, mesurer la discipline de vote, et alimenter la fiche
  député de l'application de vulgarisation Polack.

> **Important : ce que le modèle sait et ne sait pas.** La seule information du scrutin courant qu'il reçoit est
> la **ligne du groupe, calculée sans le député**. Il répond donc à la question « *connaissant la ligne du
> groupe, qui va dévier ?* », et non « comment va voter tel député ? ». Toutes les autres variables sont soit
> des caractéristiques du scrutin connues avant le vote (type, thème, qui a demandé le scrutin, qui a déposé
> l'amendement), soit l'historique des scrutins **strictement antérieurs**. Des tests le vérifient
> (`tests/test_fuite.py`).

## Les données

- **Source** : [data.assemblee-nationale.fr](https://data.assemblee-nationale.fr) (députés, groupes, scrutins,
  dossiers législatifs), importée par le pipeline du dépôt dans une base SQLite (`data/parlement.db` à la racine).
- **Gouvernements successifs** : `data/gouvernements.csv`, saisi à la main (les sources ne disent pas quels
  groupes participent au gouvernement). Dates et sources dans le fichier ; à recouper sur Légifrance.
- **Jeu final** : `data/jeu_dissidence.parquet` (non versionné, ~50 Mo), avec ses métadonnées (date d'extraction,
  exclusions, découpage) dans le fichier et dans `data/jeu_dissidence.json`. Voir [data/README.md](data/README.md).

Chiffres clés (extraction du 17 décembre 2026, scrutins du 8 octobre 2024 au 16 décembre 2026) :

| | |
|---|---|
| Observations retenues | 1 449 129 (645 députés, 10 502 scrutins) |
| Exclues : non-votants / non-inscrits / groupe < 3 votants / égalité | 26 597 / 12 672 / 47 069 / 5 712 |
| Taux de dissidence (variante A, retenue) | 3,56 % |
| Taux de dissidence (variante B, contrôle) | 1,73 % |
| Jeu de test (20 % des scrutins les plus récents) | à partir du 17 juillet 2026, 261 361 observations |

### Définitions et choix

- **Ligne du groupe** : position majoritaire (pour / contre / abstention) des *autres* membres du groupe qui se
  sont exprimés. Si moins de 3 se sont exprimés, ou en cas d'égalité entre les deux premières positions, la
  ligne n'est pas fiable et l'observation est exclue (`src/dissidence/cible.py`).
- **Cible retenue (variante A)** : le vote diffère de la ligne, abstention comprise. Variante B (contrôle) :
  vote opposé seulement. Nous retenons A parce que s'abstenir contre l'avis de son groupe est déjà se démarquer
  publiquement, et qu'elle donne deux fois plus d'exemples positifs.
- **Thème** : règles de mots-clés sur le titre du texte, testées dans un ordre fixe (`src/dissidence/themes.py`) ;
  1,7 % des votes restent « autre ».

### Points discutables, signalés

- **Avis du gouvernement et de la commission** : absent de nos sources (il serait dans les données
  d'amendements, non importées). Variable écartée.
- **DR après octobre 2025** : LR refuse de participer au gouvernement Lecornu II, mais six de ses membres deviennent
  ministres. DR est codé hors gouvernement, avec un indicateur `groupe_soutien_ambigu`.
- **Mises au point** : un député peut déclarer après coup qu'il voulait voter autrement (2 676 cas). La cible
  reste le vote officiel ; environ 2,6 % des dissidences seraient « involontaires » selon les intéressés.
- **Auteur de l'amendement** : lu dans le libellé du scrutin (« l'amendement n° 12 de Mme X »), relié au député
  par son nom ; un nom ambigu n'est pas attribué (environ 4 % des amendements de députés).

## Protocole d'évaluation

- **Test final** : les 20 % de scrutins les plus récents, jamais regardés avant l'évaluation finale (même
  l'exploration ne porte que sur la période d'entraînement).
- **Validation** : validation croisée `StratifiedGroupKFold` groupée par scrutin sur la période d'entraînement.
- **Métrique principale** : PR-AUC (adaptée au déséquilibre : 3,6 % de positifs). L'accuracy est inadaptée : un
  modèle qui répond toujours « aligné » obtient 96,4 % sans rien apprendre.
- **Graine aléatoire** : `GRAINE = 42` dans `src/dissidence/config.py`.

## Tout relancer, du début à la fin

Toutes les commandes se lancent **depuis la racine du dépôt** (le dossier `appli-polack/`), avec
[uv](https://docs.astral.sh/uv/) installé.

```bash
uv sync --group ml                                    # installe les dépendances (une fois)
uv run python -m scripts.import_fr_assemblee          # télécharge les données et construit data/parlement.db (~3 min)
uv run --group ml python -m dissidence.jeu_de_donnees # construit le jeu de données (~30 s)
```

```bash
cd ml_dissidence && uv run --project .. --group ml pytest   # tests (règles de la cible, absence de fuite)
```

Les notebooks 04, 05 et 06 réutilisent les modèles enregistrés par le 03 : il faut donc les exécuter **dans l'ordre**
(le 03 prend environ 25 minutes, le 06 environ 10). Ouvrir les notebooks dans l'ordre (par exemple dans VS Code, en choisissant l'environnement `.venv` du dépôt),
ou les ré-exécuter en ligne de commande :

```bash
cd ml_dissidence/notebooks && uv run --project ../.. --group ml jupyter nbconvert --to notebook --execute --inplace 01_exploration.ipynb
```

## Organisation

```
ml_dissidence/
├── data/            gouvernements.csv (versionné) ; jeu_dissidence.parquet (généré) ; README.md
├── src/dissidence/  données : config, extraction (SQLite), cible, variables, themes, libelles, jeu_de_donnees
│                    modèles : evaluation, baselines, modeles, reglage ; approfondissements : categories, temps
│                    figures (style commun des graphiques)
├── notebooks/       01_exploration, 02_baselines, 03_modeles, 04_erreurs,
│                    05_approfondissement_categories, 06_approfondissement_temps
├── figures/         graphiques réutilisables pour la soutenance (PNG)
├── results/         tableaux de résultats (CSV versionnés) ; modèles et prédictions (générés, non versionnés)
├── tests/           tests de la cible, de l'absence de fuite et des libellés
└── CONTRIBUTIONS.md qui a fait quoi
```

## Résultats

| Étape | Notebook | Résultat principal |
|---|---|---|
| Exploration | `01_exploration` | 3,6 % de dissidence ; de 0,8 % (LFI-NFP) à 18 % (LIOT) |
| Baselines | `02_baselines` | PR-AUC 0,036 (toujours aligné), 0,122 (dissidence passée), 0,215 (50 derniers votes) |
| Modèles | `03_modeles` | Test : **logistique 0,210**, LightGBM 0,179, meilleure baseline 0,155, hasard 0,033 |
| Erreurs | `04_erreurs` | Rappel 28 %, précision 25 % ; ratés : dissidences isolées, fins de séries |
| Approfondissement 1 | `05_approfondissement_categories` | Fiable pour les groupes divisés ; rappel nul pour RN et LFI-NFP |
| Approfondissement 2 | `06_approfondissement_temps` | Validation aléatoire trop optimiste ; réentraîner ; pas de calendrier pour les arbres |

### Synthèse

**La question** : connaissant la ligne de son groupe, un député va-t-il dévier ? Sur 1,45 million de votes de la
17e législature, 3,6 % sont dissidents : la classe est très minoritaire, d'où la PR-AUC comme métrique principale.

**1. Le contexte du scrutin aide à prédire la dissidence, au-delà du passé du député.** Sur le jeu de test (les
scrutins de juillet à décembre 2026), la régression logistique atteint une PR-AUC de 0,210 : 6 fois le hasard (0,033)
et nettement plus que la meilleure règle simple (0,155). Au seuil retenu, elle retrouve 28 % des dissidences et une
alerte sur quatre est juste.

**2. Ce qui annonce une dissidence** : une ligne de groupe « abstention » (le groupe est divisé), l'appartenance à un
groupe peu discipliné (LIOT, Horizons, Démocrates, DR), une **série** de dissidences en cours sur le même texte (après
un vote dissident, le suivant l'est 3 fois sur 10), les textes de santé et de fin de vie. Ce qui annonce l'alignement :
un scrutin demandé par son groupe, un amendement de son propre groupe, une motion.

**3. Ce que le modèle ne sait pas faire** : prévoir les dissidences isolées des groupes très disciplinés (RN,
LFI-NFP : rappel nul), et savoir quand une série s'arrête. 3,7 % des dissidences ratées sont d'ailleurs des erreurs
de vote reconnues par les députés eux-mêmes (mises au point).

**4. Le modèle le plus simple l'emporte, et c'est instructif.** LightGBM était le meilleur en validation croisée
aléatoire (0,343) mais pas sur le test (0,179). Les approfondissements expliquent pourquoi :
- la validation croisée aléatoire, même groupée par scrutin, est trop optimiste quand le phénomène évolue dans le
  temps ; une validation temporelle donne le même classement que le test ;
- un arbre n'extrapole pas les dates : sans les variables de calendrier, LightGBM rejoint la logistique ;
- ses probabilités sont mal calibrées, différemment selon les groupes, ce qui brouille le classement global.

**5. Le comportement change dans le temps** : un modèle figé se dégrade en quelques mois, et ce sont désormais les
votes les plus récents qui comptent le plus. Il faut réentraîner le modèle à chaque mise à jour des données.

**Pour l'application Polack** : utiliser la régression logistique (probabilités bien calibrées, stable, quelques
secondes d'entraînement), réentraînée à chaque import, pour signaler les textes susceptibles de diviser les groupes.

### Limites

- Avis du gouvernement et de la commission non disponibles dans nos sources.
- Statut de DR après octobre 2025 codé par choix (hors gouvernement, soutien ambigu).
- Hyperparamètres réglés sur un quart des scrutins et par validation croisée aléatoire ; une validation temporelle
  serait préférable (leçon de l'approfondissement 2).
- Les pistes d'amélioration (retirer le calendrier, régler par validation temporelle) n'ont **pas** été appliquées au
  test final, pour ne pas choisir un modèle après avoir vu le test.

### Graphiques pour la soutenance (20 à 30 minutes)

Tous dans `figures/`. Ordre proposé :

| # | Figure | Message |
|---|---|---|
| 1 | `01_dissidence_par_groupe.png` | Le phénomène : 3,6 % de dissidence, très inégale selon les groupes |
| 2 | `02_dissidence_type_et_ligne.png` | Une ligne de groupe « abstention » signale un groupe divisé |
| 3 | `06_dissidence_passee_vs_observee.png` | Le passé prédit l'avenir : idée des baselines |
| 4 | `07_baselines_precision_rappel.png` | Pourquoi la PR-AUC, et la barre à franchir (0,215) |
| 5 | `12_test_precision_rappel.png` | Résultat final sur le test : la logistique devant |
| 6 | `13_matrices_confusion.png` | Ce que cela veut dire concrètement : 28 % retrouvées, 1 alerte sur 4 juste |
| 7 | `14_coefficients_logistique.png` | Ce que le modèle a appris (variables clés) |
| 8 | `17_fiabilite_par_groupe.png` | Approfondissement 1 : fiable pour les groupes divisés, pas pour RN / LFI-NFP |
| 9 | `20_validation_temporelle.png` | Approfondissement 2 : validation aléatoire trop optimiste, stabilité dans le temps |
| 10 | `22_modele_fige_vs_reentraine.png` | Il faut réentraîner, surtout LightGBM |

Figures de réserve pour les questions : `11_calibration_modeles.png` (calibration), `16_shap_essaim_lightgbm.png`
(SHAP), `21_effet_variables_calendrier.png` (extrapolation), `23_importance_dans_le_temps.png` (importance qui évolue).
