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

Ouvrir les notebooks dans l'ordre (par exemple dans VS Code, en choisissant l'environnement `.venv` du dépôt),
ou les ré-exécuter en ligne de commande :

```bash
cd ml_dissidence/notebooks && uv run --project ../.. --group ml jupyter nbconvert --to notebook --execute --inplace 01_exploration.ipynb
```

## Organisation

```
ml_dissidence/
├── data/            gouvernements.csv (versionné) ; jeu_dissidence.parquet (généré) ; README.md
├── src/dissidence/  config, extraction (SQLite), cible, variables, themes, libelles, jeu_de_donnees, figures
├── notebooks/       01_exploration, 02_baselines, 03_modeles, 04_erreurs,
│                    05_approfondissement_categories, 06_approfondissement_temps
├── figures/         graphiques réutilisables pour la soutenance (PNG)
├── results/         tableaux de résultats (réglages essayés, comparatifs)
├── tests/           tests de la cible, de l'absence de fuite et des libellés
└── CONTRIBUTIONS.md qui a fait quoi
```

## Résultats

| Étape | État |
|---|---|
| 01 — Exploration | fait : voir `notebooks/01_exploration.ipynb` |
| 02 — Baselines | fait : PR-AUC 0,036 (toujours aligné), 0,122 (dissidence passée), **0,215** (50 derniers votes) |
| 03 — Modèles (régression logistique, LightGBM) | fait : test PR-AUC **0,210** (logistique), 0,179 (LightGBM), 0,155 (meilleure baseline) |
| 04 — Analyse des erreurs | fait : rappel 28 %, précision 25 % (logistique) ; erreurs typiques et variables clés |
| 05 — Approfondissement : erreurs selon les catégories | à venir |
| 06 — Approfondissement : stabilité dans le temps | à venir |

Principaux constats de l'exploration (période d'entraînement) :
- dissidence très inégale entre groupes : de 0,8 % (LFI-NFP) à 18 % (LIOT) ;
- une ligne de groupe « abstention » signale un groupe divisé : 11,3 % de dissidence ;
- santé et fin de vie sont les thèmes les plus clivants (6,8 %) ;
- la dissidence passée d'un député prédit fortement sa dissidence future (de 0,9 % à 17 % selon la tranche) ;
- un amendement de son propre groupe, ou un scrutin demandé par son groupe, divise deux fois moins.

Baselines (validation croisée groupée par scrutin, période d'entraînement) :
- « toujours aligné » : accuracy 96,4 % mais aucune dissidence détectée (PR-AUC 0,036) ;
- la dissidence sur les 50 derniers votes est la référence à battre (PR-AUC 0,215, F1 0,27) ;
- la dissidence vient en séries : après un vote dissident sur le même texte le même jour, le suivant l'est
  3 fois sur 10 (contre moins de 3 sur 100 sinon). Conséquence signalée : la validation croisée groupée par
  scrutin (et non par texte) peut être un peu optimiste ; le test temporel le vérifiera.

Modèles (validation croisée → test) :
- régression logistique : PR-AUC 0,264 → **0,210**, bien calibrée (Brier 0,029) ;
- LightGBM : PR-AUC **0,343** → 0,179 : meilleur en validation mais nettement moins stable dans le temps, et
  probabilités mal calibrées (poids des dissidences ≈ 9) ;
- les deux battent toutes les baselines sur le test (B2b : 0,155 ; hasard : 0,033). L'écart de LightGBM est étudié
  dans les notebooks 04 et 06 (hypothèses : extrapolation des variables de calendrier, changement de période).

Analyse des erreurs (test) :
- les modèles captent la ligne du groupe (une abstention de groupe signale une division), le groupe, les séries de
  dissidence et le contexte du scrutin (demandeur, auteur de l'amendement, thème) ;
- ils ratent les dissidences isolées de députés très disciplinés, sans signe avant-coureur, et ne savent pas quand
  une série s'arrête ; 3,7 % des dissidences ratées sont des « dissidences involontaires » (mises au point) ;
- `mois_depuis_debut` est la 3e variable de LightGBM (SHAP) mais la 13e de la logistique : piste d'extrapolation.
