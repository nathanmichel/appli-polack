# Polack — l'activité parlementaire expliquée simplement

Ce dépôt contient le socle de l'application mobile **Polack** :

- un **pipeline de données** qui récupère automatiquement les données ouvertes des parlements et
  les stocke dans une base PostgreSQL (mise à jour deux fois par jour) ;
- une **API en lecture seule** (`api/`) qui sert ces données à l'application ;
- l'**application mobile** (`mobile/`, React Native avec Expo) : voir [mobile/README.md](mobile/README.md).

Périmètre actuel : l'Assemblée nationale (France), législature en cours (17e).

- **Étape 1** : députés, groupes politiques, appartenance datée de chaque député à un groupe, tous
  les scrutins publics et le vote nominatif de chaque député.
- **Étape 2** : dossiers législatifs (textes et parcours complet : dépôt, commissions, séances,
  Sénat, CMP, Conseil constitutionnel, promulgation), documents avec auteurs, rapporteurs et
  cosignataires, et rattachement de chaque scrutin au dossier qu'il concerne.
- **Étape 3** : comptes rendus intégraux des séances publiques : séances, ordre du jour (rattaché
  aux dossiers), et chaque paragraphe (orateur, qualité, groupe au moment de la prise de parole,
  texte intégral, horodatage vidéo, article et amendement discutés, interruptions).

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
2. télécharge les quatre archives du portail dans `data/raw/`, seulement si elles ont changé depuis
   le dernier passage (en-tête HTTP `If-Modified-Since`) ;
3. lit les fichiers JSON directement dans les ZIP ;
4. écrit dans la base `data/parlement.db` (SQLite) ;
5. affiche dans le journal les nombres importés (députés, groupes, dossiers, documents, scrutins,
   votes), le rattachement des scrutins aux dossiers par méthode, et les anomalies rencontrées.

Il est **idempotent** : on peut le relancer autant de fois qu'on veut, il met à jour les lignes
existantes sans créer de doublons. Les lignes qui ont disparu de la source (vote retiré d'un
scrutin, appartenance rectifiée, scrutin supprimé) sont supprimées de la base. Un import complet
prend environ 70 secondes ; la base SQLite pèse environ 450 Mo (dont 110 millions de caractères
de débats).

Options utiles :

| Option | Effet |
|---|---|
| `--legislature 17` | législature à importer (17 par défaut) |
| `--db-url URL` | autre base (sinon variable `DATABASE_URL`, sinon `sqlite:///data/parlement.db`) |
| `--data-dir DOSSIER` | dossier du cache des archives (`data/raw` par défaut) |
| `--offline` | n'utilise que les archives déjà téléchargées |
| `--verbose` | journal détaillé |

## Mise à jour automatique

> **Suspendu pour l'instant** : tant que l'application n'est pas en ligne, le lancement planifié est
> désactivé et la mise à jour se fait à la main. Pour le réactiver, décommenter les lignes
> `schedule` dans `.github/workflows/mise-a-jour.yml`.

Le portail republie ses archives chaque jour. Le workflow GitHub Actions
`.github/workflows/mise-a-jour.yml` relance l'import **deux fois par jour** (5 h 17 et 15 h 17 UTC)
vers la base de production : nouveaux scrutins, nouveaux dossiers et documents, nouveaux comptes
rendus (publiés quelques jours après chaque séance), corrections et suppressions de la source.
Le rapport de vérification est publié dans le résumé de chaque exécution (onglet **Actions**), et
GitHub envoie un e-mail en cas d'échec.

Mise en service :

1. créer une base PostgreSQL hébergée (16 ou plus) ;
2. dans le dépôt GitHub : **Settings → Secrets and variables → Actions → New repository secret**,
   nom `DATABASE_URL`, valeur
   `postgresql+psycopg://utilisateur:motdepasse@hôte:5432/base?sslmode=require` ;
3. onglet **Actions → Mise à jour des données → Run workflow** pour un premier import (environ
   3 minutes), ensuite tout est automatique.

Sur une machine à soi (base SQLite locale par exemple), l'équivalent est une tâche cron :

```
17 6,16 * * *  cd /chemin/vers/appli-polack && uv run python -m scripts.import_fr_assemblee >> data/import.log 2>&1
```

Le workflow `.github/workflows/tests.yml` lance les tests sous SQLite **et** sous PostgreSQL à
chaque envoi de code, pour qu'une modification ne casse pas la mise à jour de production.

## Vérifier le résultat

```bash
uv run python -m scripts.report
```

Affiche le nombre de lignes de chaque table, un contrôle de cohérence (décompte officiel de chaque
scrutin comparé aux votes nominatifs importés), la répartition des rattachements aux dossiers,
20 rattachements « séance + titre » tirés au hasard à vérifier à la main, un résumé des débats
(paragraphes par nature, textes discutés rattachés, députés qui interviennent le plus), le détail
par groupe de trois scrutins et trois dossiers (parcours daté, scrutins rattachés, parole et
interruptions par groupe, extrait des explications de vote, votes sur l'ensemble).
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
| Comptes rendus de séance (XML) | `…/repository/17/vp/syceronbrut/syseron.xml.zip` (« syseron » : orthographe du portail) |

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

- Les comptes rendus sont en XML uniquement, lus avec `defusedxml` (protection contre les XML
  piégés). Les points de l'ordre du jour y sont tantôt imbriqués, tantôt à plat : l'arbre est
  reconstruit dans l'ordre du document d'après leur niveau (`nivpoint`).
- Un compte rendu est publié quelques jours après la séance : les scrutins les plus récents n'ont
  pas encore de séance (`vote_event.sitting_id` vide), ils la retrouveront au prochain import.
- Le nom de l'orateur contient parfois son groupe (« Mme X (HOR) ») : il est conservé tel quel.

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

Les candidats d'une séance sont les dossiers dont une étape « discussion en séance » y renvoie.

### Rattachement des points de l'ordre du jour à leur dossier

Même principe pour les « textes discutés » (points racines des comptes rendus). Les candidats
de la séance y sont complétés par les dossiers que citent explicitement ses scrutins (certaines
lectures, notamment de textes de CMP, ne renvoient pas à la séance). Deux garde-fous : le titre du point doit ressembler nettement au dossier même quand un seul dossier a
été débattu, et les points de pure procédure (nominations, questions au Gouvernement, démissions,
souhaits de bienvenue…) ne sont jamais rattachés. Les sous-points (discussion générale, articles…)
héritent du dossier de leur point racine. Environ 60 % des textes discutés sont rattachés ; les
autres sont surtout des questions au Gouvernement, des débats thématiques et des annonces.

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
| `sitting` | une séance publique : date, numéro, session, présidence, état du compte rendu | `RUANR5L17S2025IDS28912` |
| `agenda_item` | un point de l'ordre du jour (arbre via `parent_id`), avec son dossier | `CRSANR5L17S2025O1N079:3604147:5` |
| `speech` | un paragraphe du compte rendu : orateur (`member_id`, nom, qualité), groupe au moment de la prise de parole, président de séance ou non, nature (`speech`, `interruption`, `vote_procedure`, `procedure`), texte, horodatage vidéo, article et amendement discutés | `CRSANR5L17S2025O1N079:3604151` |

`vote_event.sitting_id` relie chaque scrutin à sa séance.

### Évolutions du schéma (migrations)

Le schéma est versionné avec [Alembic](https://alembic.sqlalchemy.org/) (`db/migrations/versions/`).
L'import applique automatiquement les migrations manquantes ; une base créée à l'étape 1 est
reconnue et mise à niveau sans perte. À la main : `uv run alembic upgrade head` (base désignée par
`DATABASE_URL`). Pour modifier le schéma : changer `models/schema.py`, puis
`uv run alembic revision --autogenerate -m "description"` et relire le fichier généré.

PostgreSQL (moteur de production) : le pilote `psycopg` est installé avec le projet ; lancer
l'import avec `--db-url postgresql+psycopg://utilisateur@hôte/base` ou la variable `DATABASE_URL`.
Testé en réel : import complet et relance identiques à SQLite. Pour lancer les tests contre une
base PostgreSQL **jetable** (elle est entièrement vidée) :
`TEST_DATABASE_URL=postgresql+psycopg://… uv run pytest`.

## API de l'application

API en lecture seule (FastAPI), avec des réponses en français pensées pour l'application grand
public : libellés en clair (« pour », « contre », « adoptée »…), vote de chaque groupe déjà calculé,
identifiants officiels de l'Assemblée dans les adresses (stables d'un import à l'autre).

```bash
uv run uvicorn api.main:app --reload
```

Documentation interactive : <http://127.0.0.1:8000/docs>. Principaux points d'accès :

| Adresse | Contenu |
|---|---|
| `/accueil` | derniers votes importants (ensemble d'un texte, motions) avec le vote des groupes, dernières lois promulguées |
| `/recherche?q=…` | députés, lois et groupes |
| `/deputes/{PA…}` | fiche député : groupe, circonscription, mandat, participation aux scrutins, nombre d'interventions |
| `/deputes/{PA…}/votes`, `/interventions`, `/textes` | ses votes (importants par défaut), ses prises de parole, ses textes déposés ou cosignés |
| `/dossiers`, `/dossiers/{DLR…}` | lois : parcours daté, auteurs, votes importants par groupe, explications de vote de chaque groupe |
| `/scrutins`, `/scrutins/{VTANR…}` | scrutins : résultat, vote de chaque groupe et de chaque député |
| `/groupes`, `/groupes/{PO…}` | groupes actuels : composition, positions sur les derniers grands votes |

Variables : `API_DATABASE_URL` (base à lire ; en production, l'utilisateur en lecture seule),
`API_CORS_ORIGINS` (origines web autorisées, inutile pour l'application mobile).
Les réponses sont mises en cache 5 minutes (les données changent deux fois par jour).

### Utilisateur en lecture seule

L'API ne doit jamais pouvoir modifier la base. Le workflow **« Utilisateur lecture seule de
l'API »** (onglet Actions, lancement manuel) crée l'utilisateur PostgreSQL `polack_api`, qui peut
lire toutes les tables, y compris celles des migrations futures, et rien d'autre. Prérequis : un
secret `API_DB_PASSWORD` (16 caractères ou plus) en plus de `DATABASE_URL`.

### Déploiement

Automatique : le workflow **« Déployer l'API »** (`.github/workflows/deployer-api.yml`) installe
Docker sur le serveur si besoin, y copie le code de l'API, écrit sa configuration et la démarre
derrière HTTPS, puis vérifie `https://<domaine>/sante`. Il se relance à chaque modification de
l'API sur `main` ; tant que ses secrets manquent, il s'arrête sans erreur. Secrets à créer :

| Secret | Valeur |
|---|---|
| `DEPLOY_HOST` | adresse IP du serveur (instance OVHcloud Public Cloud, Ubuntu 24.04) |
| `DEPLOY_SSH_KEY` | clé privée SSH dont la clé publique a été donnée à l'instance |
| `API_DOMAIN` | domaine de l'API, ex. `api.polack.fr` (enregistrement DNS A vers l'IP) |
| `API_DB_PASSWORD` | mot de passe de l'utilisateur `polack_api` (créé par le workflow « Utilisateur lecture seule de l'API ») |

L'adresse de la base en lecture seule est déduite de `DATABASE_URL` (même hôte et même base).

À la main, sur une instance avec Docker et un nom de domaine pointant vers son adresse IP :

```bash
git clone https://github.com/nathanmichel/appli-polack.git && cd appli-polack
```

```bash
cp deploy/.env.exemple deploy/.env
```

Compléter `deploy/.env` (domaine de l'API, adresse de la base avec l'utilisateur `polack_api`),
puis :

```bash
docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d --build
```

Caddy obtient et renouvelle automatiquement le certificat HTTPS. Après chaque import, les
statistiques PostgreSQL sont recalculées (`ANALYZE`) : sans cela, certaines réponses de l'API
passaient de 15 ms à plusieurs secondes.

## Organisation du code

```
ingestion/
  sources.py                téléchargement avec cache, lecture des ZIP, utilitaires de parsing
  fr_assemblee.py           Assemblée nationale : députés, groupes, scrutins ; point d'entrée import_all
  fr_assemblee_dossiers.py  dossiers, étapes, documents, auteurs ; rattachement des scrutins
  fr_assemblee_debats.py    comptes rendus : séances, ordre du jour, interventions
models/schema.py            tables SQLAlchemy du modèle générique
db/session.py               connexion à la base, application des migrations
db/migrations/              migrations Alembic du schéma
db/upsert.py                insertion ou mise à jour en lots (+ suppression des lignes disparues)
db/queries.py               requêtes de lecture partagées (rapport, API)
api/                        API FastAPI : main.py (create_app), routes.py, schemas.py, services/
scripts/                    import, rapport, vérification de DATABASE_URL, utilisateur lecture seule
deploy/                     déploiement de l'API (Docker Compose + Caddy pour le HTTPS)
tests/                      tests pytest et extraits réels du portail
ml_dissidence/              projet d'apprentissage automatique : prédire la dissidence des députés
```

Le projet `ml_dissidence/` (cours de M1) s'appuie sur la base construite par ce pipeline ; il a son
propre [README](ml_dissidence/README.md) et ses dépendances dans le groupe uv `ml` (`uv sync --group ml`).

Pour ajouter une source (ex. Parlement européen) : créer `ingestion/eu_parlement.py` avec ses
propres fonctions de parsing et une fonction `import_all`, en réutilisant `ingestion/sources.py`,
`db/upsert.py` et le même modèle.

## Pas encore couvert

Amendements (texte et auteurs), lien entre l'annonce d'un résultat dans le compte rendu et le
scrutin précis, résumés des lois en langage courant, cohérence discours / votes, autres
parlements. La recherche ne tient pas encore compte des accents (« zone » ne trouve pas « zoné »).
