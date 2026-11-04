# appli-polack — pipeline de données parlementaires

Ce projet récupère automatiquement les données ouvertes des parlements et les stocke dans une
base locale. Il servira de socle à une application de vulgarisation de l'activité parlementaire.

**Étape 1 (ce dépôt aujourd'hui)** : l'Assemblée nationale (France), législature en cours (17e).
On importe les députés, les groupes politiques, l'appartenance datée de chaque député à un groupe,
tous les scrutins publics et le vote nominatif de chaque député.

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

1. télécharge les deux archives du portail dans `data/raw/`, seulement si elles ont changé depuis
   le dernier passage (en-tête HTTP `If-Modified-Since`) ;
2. lit les fichiers JSON directement dans les ZIP ;
3. écrit dans la base `data/parlement.db` (SQLite) ;
4. affiche dans le journal le nombre de députés, groupes, scrutins et votes importés, ainsi que les
   anomalies rencontrées.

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
scrutin comparé aux votes nominatifs importés) et le détail par groupe de trois scrutins. Pour un
scrutin précis : `--scrutin VTANR5L17V4696` (option répétable).

## Lancer les tests

```bash
uv run pytest
```

Les tests utilisent de petits extraits réels du portail (`tests/fixtures/`) : parsing d'un député,
d'un groupe et d'un scrutin, cas particuliers du format, puis un import complet en base en mémoire,
lancé deux fois pour vérifier l'absence de doublons.

## Sources

Portail officiel : <https://data.assemblee-nationale.fr> (licence Ouverte / Etalab).

| Données | Archive |
|---|---|
| Députés, groupes, mandats | `…/repository/17/amo/tous_acteurs_mandats_organes_xi_legislature/AMO30_tous_acteurs_tous_mandats_tous_organes_historique.json.zip` |
| Scrutins | `…/repository/17/loi/scrutins/Scrutins.json.zip` |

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
  officiel et ne sont pas importées à cette étape.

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
| `vote_event` | un scrutin : date, objet, type, résultat, décomptes officiels | `VTANR5L17V999` |
| `individual_vote` | le vote d'un élu à un scrutin : `for`, `against`, `abstention`, `not_voting`, par délégation ou non, groupe au moment du vote | `VTANR5L17V999:PA1008` |

Pour passer à PostgreSQL : installer un pilote (`uv add "psycopg[binary]"`) puis lancer l'import
avec `--db-url postgresql+psycopg://utilisateur@hôte/base`. Le code d'upsert utilise
`INSERT … ON CONFLICT`, disponible sur les deux moteurs.

## Organisation du code

```
ingestion/
  sources.py        téléchargement avec cache, lecture des ZIP (commun à toutes les sources)
  fr_assemblee.py   Assemblée nationale : parsing pur (parse_*) puis chargement (import_all)
models/schema.py    tables SQLAlchemy du modèle générique
db/session.py       connexion à la base, création des tables
db/upsert.py        insertion ou mise à jour en lots, compatible SQLite / PostgreSQL
scripts/            points d'entrée : import, rapport de vérification
tests/              tests pytest et extraits réels du portail
```

Pour ajouter une source (ex. Parlement européen) : créer `ingestion/eu_parlement.py` avec ses
propres fonctions de parsing et une fonction `import_all`, en réutilisant `ingestion/sources.py`,
`db/upsert.py` et le même modèle.

## Hors périmètre de cette étape

Débats et comptes rendus, amendements, dossiers législatifs, analyse NLP, interface utilisateur.
