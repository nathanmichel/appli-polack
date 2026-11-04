# appli-polack — pipeline de données parlementaires

Ce projet récupère automatiquement les données ouvertes des parlements et les stocke dans une
base locale. Il servira de socle à une application de vulgarisation de l'activité parlementaire.

Périmètre actuel : l'Assemblée nationale (France), législature en cours (17e).

- **Étape 1** : députés, groupes politiques, appartenance datée de chaque député à un groupe, tous
  les scrutins publics et le vote nominatif de chaque député.
- **Étape 2** : dossiers législatifs (textes et parcours complet : dépôt, commissions, séances,
  Sénat, CMP, Conseil constitutionnel, promulgation), documents avec auteurs, rapporteurs et
  cosignataires, et rattachement de chaque scrutin au dossier qu'il concerne.

## Prérequis

- Python 3.11 ou plus
- [uv](https://docs.astral.sh/uv/) pour installer les dépendances (SQLAlchemy, pytest)

```bash
uv sync
```

## Lancer l'import

```bash
uv run python -m scripts.import_fr_assemblee
```

Le script :

1. crée ou met à jour le schéma de la base (migrations Alembic, voir plus bas) ;
2. télécharge les trois archives du portail dans `data/raw/`, seulement si elles ont changé depuis
   le dernier passage (en-tête HTTP `If-Modified-Since`) ;
3. lit les fichiers JSON directement dans les ZIP ;
4. écrit dans la base `data/parlement.db` (SQLite) ;
5. affiche dans le journal les nombres importés (députés, groupes, dossiers, documents, scrutins,
   votes), le rattachement des scrutins aux dossiers par méthode, et les anomalies rencontrées.

Il est **idempotent** : on peut le relancer autant de fois qu'on veut, il met à jour les lignes
existantes sans créer de doublons. Les lignes qui ont disparu de la source (vote retiré d'un
scrutin, appartenance rectifiée, scrutin supprimé) sont supprimées de la base. Un import complet
prend moins d'une minute.

Options utiles :

| Option | Effet |
|---|---|
| `--legislature 17` | législature à importer (17 par défaut) |
| `--db-url URL` | autre base (sinon variable `DATABASE_URL`, sinon `sqlite:///data/parlement.db`) |
| `--data-dir DOSSIER` | dossier du cache des archives (`data/raw` par défaut) |
| `--offline` | n'utilise que les archives déjà téléchargées |
| `--verbose` | journal détaillé |

## Vérifier le résultat

```bash
uv run python -m scripts.report
```

Affiche le nombre de lignes de chaque table, un contrôle de cohérence (décompte officiel de chaque
scrutin comparé aux votes nominatifs importés), la répartition des rattachements aux dossiers,
20 rattachements « séance + titre » tirés au hasard à vérifier à la main, le détail par groupe de
trois scrutins et trois dossiers (parcours daté, scrutins rattachés, votes sur l'ensemble).
Pour un élément précis : `--scrutin VTANR5L17V4696` ou `--dossier DLR5L17N51670` (répétables).

## Lancer les tests

```bash
uv run pytest
```

Les tests utilisent de petits extraits réels du portail (`tests/fixtures/`) : parsing d'un député,
d'un groupe, d'un scrutin, d'un dossier et d'un document, les trois méthodes de rattachement, les
cas particuliers du format, puis des imports complets en base en mémoire (relance sans doublons,
suppression des lignes disparues de la source, mise à jour des valeurs modifiées).

## Sources

Portail officiel : <https://data.assemblee-nationale.fr> (licence Ouverte / Etalab).

| Données | Archive |
|---|---|
| Députés, groupes, mandats | `…/repository/17/amo/tous_acteurs_mandats_organes_xi_legislature/AMO30_tous_acteurs_tous_mandats_tous_organes_historique.json.zip` |
| Scrutins | `…/repository/17/loi/scrutins/Scrutins.json.zip` |
| Dossiers législatifs et documents | `…/repository/17/loi/dossiers_legislatifs/Dossiers_Legislatifs.json.zip` |

(`…` = `https://data.assemblee-nationale.fr/static/openData/repository`)

On utilise l'archive **historique** AMO30 et non la liste des « députés actifs » (AMO10) : les
scrutins citent aussi les députés qui ont quitté leur siège en cours de législature (entrée au
gouvernement, démission, élection au Sénat…), absents d'AMO10. AMO30 contient aussi des
sénateurs et ministres : seules les personnes ayant un mandat de député dans la législature sont
importées.

### Particularités du format, gérées par le code

- Les JSON sont une conversion de XML : un élément unique n'est pas mis dans une liste (40 000
  listes de votants concernées), des champs valent `null`, les nombres sont des chaînes.
- Dans 14 scrutins (dont 12 du 2 décembre 2024), le groupe publié est `PO0`, qui n'existe pas.
  Le vote est alors rattaché au groupe auquel le député appartenait **à la date du scrutin**, d'après
  ses appartenances datées. Le journal compte ces cas.
- Le scrutin n° 1 (motion de censure du 8 octobre 2024) annonce 10 non-votants mais en liste 21 :
  incohérence de la source, signalée par `scripts.report`, laissée telle quelle.
- Les « mises au point » (rectifications de vote annoncées après coup) ne modifient pas le résultat
  officiel et ne sont pas importées.
- L'archive des dossiers contient aussi des dossiers ouverts sous des législatures précédentes et
  toujours en cours (ex. une proposition de loi de la 16e votée en 2025) : leurs législatures sont
  créées dans la table `legislature` (sans dates).
- Les cosignatures retirées (`dateRetraitCosignature`) ne sont pas importées.
- Les étapes d'un dossier ne sont datées qu'au niveau des sous-étapes, et la source inclut les
  séances **programmées** : `last_step_date` peut donc être dans le futur.

### Rattachement des scrutins à leur dossier

Le dossier n'est publié dans le scrutin que pour 39 % des scrutins (systématiquement depuis
mars 2026 seulement). Les autres sont rattachés par la séance où ils ont eu lieu, d'après les
étapes « discussion en séance » des dossiers. Chaque scrutin garde la méthode employée
(`vote_event.dossier_link_method`), ce qui permet de filtrer :

| Méthode | Principe | Scrutins (nov. 2026) | Fiabilité mesurée* |
|---|---|---|---|
| `source` | référence publiée dans le scrutin | 3 752 | — |
| `seance` | un seul dossier débattu dans la séance | 4 204 | 99,5 % |
| `seance_titre` | plusieurs dossiers dans la séance, départagés par les mots rares communs au titre du texte cité dans l'intitulé et au titre du dossier (puis, à défaut, aux titres de ses textes) | 1 536 | 99,6 % |
| (aucune) | égalité ou aucune séance correspondante | 86 | — |

\* Mesurée sur les scrutins dont le dossier est publié, en masquant cette référence.

Pour ne garder que les rattachements publiés :
`… WHERE dossier_link_method = 'source'`.

## Modèle de données

Le modèle est **générique** pour accueillir ensuite le Parlement européen et les parlements
nationaux de l'UE. Chaque table porte un `parliament_id` et un `source_id` (l'identifiant d'origine
dans la source) ; le couple est unique, c'est la clé de mise à jour.

| Table | Contenu | `source_id` (exemple AN) |
|---|---|---|
| `parliament` | un parlement (code `FR-AN`) | — (clé : `code`) |
| `legislature` | une législature, ses dates | `17` |
| `member` | un élu : civilité, nom, prénom, naissance | `PA1008` |
| `mandate` | un mandat d'élu : dates, motif de fin, circonscription | `PM842621` |
| `political_group` | un groupe : nom, sigle, couleur, dates | `PO845407` |
| `membership` | appartenance élu–groupe, avec rôle et dates | `PM845793` |
| `vote_event` | un scrutin : date, objet, type, résultat, décomptes officiels, nature (`subject_kind` : amendement / article / ensemble / motion / autre), dossier et étape concernés, méthode de rattachement | `VTANR5L17V999` |
| `individual_vote` | le vote d'un élu à un scrutin : `for`, `against`, `abstention`, `not_voting`, par délégation ou non, groupe au moment du vote | `VTANR5L17V999:PA1008` |
| `dossier` | un dossier législatif : titre, procédure, dernière étape, date de promulgation | `DLR5L17N51670` |
| `dossier_step` | une étape du parcours (arbre via `parent_id`) : code, libellé, date, texte associé | `L17-VD222125S48339` |
| `document` | un document : type, titre, numéro, date de dépôt | `PIONANR5L17B1933` |
| `document_author` | auteur, rapporteur ou cosignataire d'un document (`member_id` vide si ce n'est pas un député de la base : sénateur, ministre…) | `PIONANR5L17B1933:PA1008:auteur` |

### Évolutions du schéma (migrations)

Le schéma est versionné avec [Alembic](https://alembic.sqlalchemy.org/) (`db/migrations/versions/`).
L'import applique automatiquement les migrations manquantes ; une base créée à l'étape 1 est
reconnue et mise à niveau sans perte. À la main : `uv run alembic upgrade head` (base désignée par
`DATABASE_URL`). Pour modifier le schéma : changer `models/schema.py`, puis
`uv run alembic revision --autogenerate -m "description"` et relire le fichier généré.

Pour passer à PostgreSQL : installer un pilote (`uv add "psycopg[binary]"`) puis lancer l'import
avec `--db-url postgresql+psycopg://utilisateur@hôte/base`. Le code d'upsert utilise
`INSERT … ON CONFLICT`, disponible sur les deux moteurs.

## Organisation du code

```
ingestion/
  sources.py                téléchargement avec cache, lecture des ZIP, utilitaires de parsing
  fr_assemblee.py           Assemblée nationale : députés, groupes, scrutins ; point d'entrée import_all
  fr_assemblee_dossiers.py  dossiers, étapes, documents, auteurs ; rattachement des scrutins
models/schema.py            tables SQLAlchemy du modèle générique
db/session.py               connexion à la base, application des migrations
db/migrations/              migrations Alembic du schéma
db/upsert.py                insertion ou mise à jour en lots (+ suppression des lignes disparues)
scripts/            points d'entrée : import, rapport de vérification
tests/              tests pytest et extraits réels du portail
```

Pour ajouter une source (ex. Parlement européen) : créer `ingestion/eu_parlement.py` avec ses
propres fonctions de parsing et une fonction `import_all`, en réutilisant `ingestion/sources.py`,
`db/upsert.py` et le même modèle.

## Pas encore couvert

Débats et comptes rendus, amendements (texte et auteurs), analyse NLP, interface utilisateur,
autres parlements.
