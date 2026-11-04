"""Dossiers législatifs de l'Assemblée nationale et rattachement des scrutins.

Archive « Dossiers_Legislatifs » de la législature : un fichier par dossier
(titre, procédure, arbre des étapes du parcours) et un fichier par document
(texte déposé, rapport, texte adopté…, avec auteurs et cosignataires).

Rattachement d'un scrutin à son dossier, par ordre de préférence :
1. la référence publiée dans le scrutin (`LinkMethod.SOURCE`) ;
2. la séance du scrutin, si un seul dossier y a été débattu (`LinkMethod.SITTING`) ;
3. plusieurs dossiers débattus dans la séance : on garde celui dont le titre
   partage le plus de mots rares avec l'intitulé du scrutin, seulement s'il
   devance nettement le suivant (`LinkMethod.SITTING_TITLE`) ; sinon, pas de lien.
"""

from __future__ import annotations

import datetime as dt
import logging
import math
import re
import unicodedata
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from db.upsert import chunked, prune, source_id_map, upsert
from ingestion.sources import as_list, iter_zip_json, parse_date, parse_int, record_rows
from models.schema import (
    AgendaItem,
    Document,
    DocumentAuthor,
    Dossier,
    DossierStep,
    Legislature,
    LinkMethod,
    VoteEvent,
)

if TYPE_CHECKING:
    from ingestion.fr_assemblee import ParsedVoteEvent

logger = logging.getLogger(__name__)

SITTING_STEP_SUFFIX = "DEBATS-SEANCE"
PROMULGATION_PREFIX = "PROM"
COSIGNATORY_ROLE = "cosignataire"
# Écart minimal de score (somme des IDF des mots communs) pour départager deux dossiers
# d'une même séance. Calibré sur les 935 scrutins à référence publiée débattus dans une
# séance à plusieurs dossiers (référence masquée) : 930 justes, 4 faux, 1 indécis avec 2,
# contre 20 faux avec 1,5.
TITLE_SCORE_MARGIN = 2.0
MIN_WORD_LENGTH = 3
IN_CLAUSE_CHUNK = 900


# --- Enregistrements issus du parsing ----------------------------------------


@dataclass(frozen=True)
class DossierRecord:
    source_id: str
    legislature: str | None
    title: str
    procedure: str | None
    url_path: str | None
    last_step_code: str | None
    last_step_date: dt.date | None
    promulgation_date: dt.date | None


@dataclass(frozen=True)
class StepRecord:
    source_id: str
    dossier_source_id: str
    parent_source_id: str | None
    code: str
    label: str | None
    date: dt.date | None
    organ_source_id: str | None
    document_source_id: str | None
    sitting_ref: str | None
    vote_refs: tuple[str, ...]


@dataclass(frozen=True)
class ParsedDossier:
    dossier: DossierRecord
    steps: tuple[StepRecord, ...]


@dataclass(frozen=True)
class DocumentRecord:
    source_id: str
    dossier_source_id: str | None
    legislature: str | None
    type: str | None
    subtype: str | None
    title: str | None
    short_title: str | None
    number: str | None
    deposit_date: dt.date | None


@dataclass(frozen=True)
class AuthorRecord:
    actor_source_id: str
    role: str


@dataclass(frozen=True)
class ParsedDocument:
    document: DocumentRecord
    authors: tuple[AuthorRecord, ...]
    withdrawn_cosignatures: int


@dataclass(frozen=True)
class DossierLink:
    dossier_source_id: str
    step_source_id: str | None
    method: LinkMethod


# --- Parsing -----------------------------------------------------------------


def _child_acts(act: dict[str, Any]) -> list[dict[str, Any]]:
    return as_list((act.get("actesLegislatifs") or {}).get("acteLegislatif"))


def _flatten_steps(acts: Iterable[dict[str, Any]], dossier_uid: str, parent: str | None) -> Iterator[StepRecord]:
    for act in acts:
        label = act.get("libelleActe") or {}
        yield StepRecord(
            source_id=act["uid"],
            dossier_source_id=dossier_uid,
            parent_source_id=parent,
            code=act.get("codeActe") or "",
            label=label.get("nomCanonique") or label.get("libelleCourt"),
            date=parse_date(act.get("dateActe")),
            organ_source_id=act.get("organeRef"),
            document_source_id=act.get("texteAssocie") or act.get("texteAdopte"),
            sitting_ref=act.get("reunionRef"),
            vote_refs=tuple(as_list((act.get("voteRefs") or {}).get("voteRef"))),
        )
        yield from _flatten_steps(_child_acts(act), dossier_uid, act["uid"])


def parse_dossier(dossier_doc: dict[str, Any]) -> ParsedDossier:
    dossier = dossier_doc["dossierParlementaire"]
    uid = dossier["uid"]
    titles = dossier.get("titreDossier") or {}
    steps = tuple(_flatten_steps(as_list((dossier.get("actesLegislatifs") or {}).get("acteLegislatif")), uid, None))

    dated = [step for step in steps if step.date]
    last = max(dated, key=lambda step: step.date) if dated else None
    promulgations = [step.date for step in dated if step.code.startswith(PROMULGATION_PREFIX)]
    record = DossierRecord(
        source_id=uid,
        legislature=dossier.get("legislature"),
        title=(titles.get("titre") or "").strip(),
        procedure=(dossier.get("procedureParlementaire") or {}).get("libelle"),
        url_path=titles.get("titreChemin"),
        last_step_code=last.code if last else None,
        last_step_date=last.date if last else None,
        promulgation_date=min(promulgations) if promulgations else None,
    )
    return ParsedDossier(dossier=record, steps=steps)


def _authors(document: dict[str, Any]) -> tuple[tuple[AuthorRecord, ...], int]:
    authors = [
        AuthorRecord(actor_source_id=entry["acteur"]["acteurRef"], role=entry["acteur"].get("qualite") or "auteur")
        for entry in as_list((document.get("auteurs") or {}).get("auteur"))
        if isinstance(entry.get("acteur"), dict) and entry["acteur"].get("acteurRef")
    ]
    cosignatories = as_list((document.get("coSignataires") or {}).get("coSignataire"))
    active = [c for c in cosignatories if not c.get("dateRetraitCosignature")]
    authors += [
        AuthorRecord(actor_source_id=c["acteur"]["acteurRef"], role=COSIGNATORY_ROLE)
        for c in active
        if (c.get("acteur") or {}).get("acteurRef")
    ]
    unique = tuple(dict.fromkeys(authors))
    return unique, len(cosignatories) - len(active)


def parse_document(document_doc: dict[str, Any]) -> ParsedDocument:
    document = document_doc["document"]
    classification = document.get("classification") or {}
    titles = document.get("titres") or {}
    record = DocumentRecord(
        source_id=document["uid"],
        dossier_source_id=document.get("dossierRef"),
        legislature=document.get("legislature"),
        type=(classification.get("type") or {}).get("libelle"),
        subtype=(classification.get("sousType") or {}).get("libelle"),
        title=titles.get("titrePrincipal"),
        short_title=titles.get("titrePrincipalCourt"),
        number=(document.get("notice") or {}).get("numNotice"),
        deposit_date=parse_date(((document.get("cycleDeVie") or {}).get("chrono") or {}).get("dateDepot")),
    )
    authors, withdrawn = _authors(document)
    return ParsedDocument(document=record, authors=authors, withdrawn_cosignatures=withdrawn)


# --- Rattachement scrutin → dossier ------------------------------------------


def _words(text: str) -> frozenset[str]:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    ascii_text = "".join(char for char in decomposed if not unicodedata.combining(char))
    return frozenset(w for w in re.sub(r"[^a-z0-9]+", " ", ascii_text).split() if len(w) >= MIN_WORD_LENGTH)


# Désignation du texte dans l'intitulé d'un scrutin : « …de la proposition de loi relative à… ».
_TEXT_DESIGNATION = re.compile(r"(proposition|projet)s? de (loi|r[ée]solution)", re.IGNORECASE)


def text_designation(vote_title: str) -> str:
    """Partie de l'intitulé qui nomme le texte, sans l'auteur ni le numéro d'amendement.

    Ex. « l'amendement n° 2657 du Gouvernement à l'article 6 de la proposition de loi
    relative au droit à l'aide à mourir » → « proposition de loi relative au droit à
    l'aide à mourir ». Sans désignation reconnue, l'intitulé entier.
    """
    match = _TEXT_DESIGNATION.search(vote_title)
    return vote_title[match.start() :] if match else vote_title


class DossierLinker:
    """Rattache un scrutin à son dossier (voir la docstring du module)."""

    def __init__(self, dossiers: Iterable[ParsedDossier], document_titles: Mapping[str, str] | None = None) -> None:
        """`document_titles` (uid → titre) enrichit le vocabulaire de chaque dossier avec les titres
        de ses textes : le dossier « Fin de vie » contient la « proposition de loi relative au droit
        à l'aide à mourir », que citent les scrutins."""
        dossiers = list(dossiers)
        titles = document_titles or {}
        self._words = {d.dossier.source_id: _words(d.dossier.title) for d in dossiers}
        # Second vocabulaire, utilisé seulement si le titre du dossier ne départage pas : avec
        # les titres des textes, deux dossiers jumeaux (loi ordinaire + loi organique) se
        # ressemblent trop, d'où son rôle de repli.
        self._extended_words = {
            uid: words.union(*(_words(titles.get(s.document_source_id or "", "")) for s in d.steps))
            for uid, words, d in zip(self._words, self._words.values(), dossiers)
        }
        self._idf = _idf(self._words.values())
        self._extended_idf = _idf(self._extended_words.values())

        self._sitting_steps: dict[str, dict[str, str]] = {}
        # Candidats supplémentaires réservés aux points d'ordre du jour (voir add_sitting_dossiers).
        self._cited_in_sitting: dict[str, set[str]] = {}
        self._vote_steps: dict[str, tuple[str, str]] = {}
        for parsed in dossiers:
            for step in parsed.steps:
                if step.sitting_ref and step.code.endswith(SITTING_STEP_SUFFIX):
                    self._sitting_steps.setdefault(step.sitting_ref, {}).setdefault(
                        step.dossier_source_id, step.source_id
                    )
                for vote_ref in step.vote_refs:
                    self._vote_steps[vote_ref] = (step.dossier_source_id, step.source_id)

    def dossiers_debated_in(self, sitting_ref: str | None) -> set[str]:
        return set(self._sitting_steps.get(sitting_ref or "", {}))

    def link(self, parsed: ParsedVoteEvent) -> DossierLink | None:
        sitting = self._sitting_steps.get(parsed.sitting_ref or "", {})
        explicit = parsed.dossier_ref
        if explicit in self._words:
            dossier_uid, step_uid = self._vote_steps.get(parsed.event.source_id, (None, None))
            step = step_uid if dossier_uid == explicit else sitting.get(explicit)
            return DossierLink(dossier_source_id=explicit, step_source_id=step, method=LinkMethod.SOURCE)
        if len(sitting) == 1:
            ((dossier_uid, step_uid),) = sitting.items()
            return DossierLink(dossier_source_id=dossier_uid, step_source_id=step_uid, method=LinkMethod.SITTING)
        if len(sitting) > 1:
            words = _words(text_designation(parsed.event.title))
            for vocabulary, idf in ((self._words, self._idf), (self._extended_words, self._extended_idf)):
                best_uid = _clear_winner(words, sitting, vocabulary, idf)
                if best_uid is not None:
                    return DossierLink(
                        dossier_source_id=best_uid, step_source_id=sitting[best_uid], method=LinkMethod.SITTING_TITLE
                    )
        return None

    def link_agenda_item(self, sitting_ref: str | None, title: str) -> DossierLink | None:
        """Rattache un point de l'ordre du jour (ex. « Lutte contre les fermetures abusives de
        comptes bancaires ») à l'un des dossiers débattus dans la séance.

        Contrairement aux scrutins, le titre doit ressembler nettement au dossier même quand
        un seul dossier a été débattu : un point « Dépôt de motions de censure » ne doit pas
        être rattaché au texte discuté ensuite.
        """
        debated: dict[str, str | None] = dict(self._sitting_steps.get(sitting_ref or "", {}))
        sitting = {**{uid: None for uid in self._cited_in_sitting.get(sitting_ref or "", ())}, **debated}
        if not sitting:
            return None
        words = _words(text_designation(title))
        if len(sitting) == 1:
            ((dossier_uid, step_uid),) = sitting.items()
            if self._resembles(words, dossier_uid):
                return DossierLink(dossier_source_id=dossier_uid, step_source_id=step_uid, method=LinkMethod.SITTING)
            return None
        for vocabulary, idf in ((self._words, self._idf), (self._extended_words, self._extended_idf)):
            best_uid = _clear_winner(words, sitting, vocabulary, idf)
            if best_uid is not None and self._resembles(words, best_uid):
                return DossierLink(
                    dossier_source_id=best_uid, step_source_id=sitting[best_uid], method=LinkMethod.SITTING_TITLE
                )
        return None

    def _resembles(self, words: frozenset[str], dossier_uid: str) -> bool:
        """Le titre ressemble au dossier : par son titre, ou à défaut par au moins deux mots rares
        des titres de ses textes (un seul mot, ex. « Gouvernement », ne suffit pas)."""
        if sum(self._idf.get(w, 0.0) for w in words & self._words[dossier_uid]) > TITLE_SCORE_MARGIN:
            return True
        shared = words & self._extended_words[dossier_uid]
        return len(shared) >= 2 and sum(self._extended_idf[w] for w in shared) > TITLE_SCORE_MARGIN

    def add_sitting_dossiers(self, dossiers_by_sitting: Mapping[str, Iterable[str]]) -> None:
        """Ajoute aux candidats d'une séance, pour les points d'ordre du jour seulement, les
        dossiers cités par ses scrutins.

        L'étape « discussion en séance » d'un dossier ne référence pas toujours la séance
        (ex. lecture d'un texte de CMP), alors que les scrutins de la séance le citent.
        Le rattachement des scrutins (`link`) n'est pas modifié : sa fiabilité a été mesurée
        sans ces candidats.
        """
        for sitting_ref, dossier_uids in dossiers_by_sitting.items():
            known = {uid for uid in dossier_uids if uid in self._words}
            if known:
                self._cited_in_sitting.setdefault(sitting_ref, set()).update(known)


def _idf(vocabularies: Iterable[frozenset[str]]) -> dict[str, float]:
    """IDF lissé (toujours positif) : un mot présent dans peu de dossiers pèse lourd."""
    vocabularies = list(vocabularies)
    frequencies = Counter(word for words in vocabularies for word in words)
    return {word: math.log(1 + len(vocabularies) / (1 + count)) for word, count in frequencies.items()}


def _clear_winner(
    words: frozenset[str], candidates: Iterable[str], vocabulary: dict[str, frozenset[str]], idf: dict[str, float]
) -> str | None:
    """Le dossier qui partage le plus de mots rares avec l'intitulé, s'il devance nettement le suivant."""
    scores = sorted(((sum(idf[w] for w in words & vocabulary[uid]), uid) for uid in candidates), reverse=True)
    (best_score, best_uid), (runner_up, _) = scores[0], scores[1]
    return best_uid if best_score - runner_up > TITLE_SCORE_MARGIN else None


# --- Chargement --------------------------------------------------------------


@dataclass(frozen=True)
class DossierImport:
    linker: DossierLinker
    dossier_ids: dict[str, int]
    step_ids: dict[str, int]
    document_source_ids: frozenset[str]
    stats: Counter[str]


def _ensure_legislatures(session: Session, parliament_id: int, numbers: set[str]) -> dict[str, int]:
    """Crée les législatures manquantes (dossiers ouverts avant la législature en cours)."""
    existing = source_id_map(session, Legislature, parliament_id)
    missing = sorted(numbers - existing.keys())
    upsert(
        session,
        Legislature,
        [{"parliament_id": parliament_id, "source_id": n, "number": parse_int(n)} for n in missing],
    )
    return source_id_map(session, Legislature, parliament_id)


def _without(row: dict[str, Any], *keys: str) -> dict[str, Any]:
    return {k: v for k, v in row.items() if k not in keys}


def load_dossiers(
    session: Session, parliament_id: int, member_ids: dict[str, int], dossiers_zip: Path
) -> DossierImport:
    """Importe dossiers, documents, auteurs et étapes ; renvoie de quoi rattacher les scrutins."""
    dossiers = [parse_dossier(doc) for _name, doc in iter_zip_json(dossiers_zip, "json/dossierParlementaire/")]
    documents = [parse_document(doc) for _name, doc in iter_zip_json(dossiers_zip, "json/document/")]
    legislature_ids = _ensure_legislatures(
        session,
        parliament_id,
        {d.dossier.legislature for d in dossiers if d.dossier.legislature}
        | {d.document.legislature for d in documents if d.document.legislature},
    )

    dossier_rows = [
        {**_without(row, "legislature"), "legislature_id": legislature_ids.get(row["legislature"] or "")}
        for row in record_rows([d.dossier for d in dossiers], parliament_id=parliament_id)
    ]
    upsert(session, Dossier, dossier_rows)
    dossier_ids = source_id_map(session, Dossier, parliament_id, [d.dossier.source_id for d in dossiers])

    document_rows = [
        {
            **_without(row, "legislature", "dossier_source_id"),
            "legislature_id": legislature_ids.get(row["legislature"] or ""),
            "dossier_id": dossier_ids.get(row["dossier_source_id"] or ""),
        }
        for row in record_rows([d.document for d in documents], parliament_id=parliament_id)
    ]
    upsert(session, Document, document_rows)
    document_ids = source_id_map(session, Document, parliament_id, [d.document.source_id for d in documents])

    author_rows = [
        {
            "parliament_id": parliament_id,
            "document_id": document_ids[parsed.document.source_id],
            "member_id": member_ids.get(author.actor_source_id),
            "actor_source_id": author.actor_source_id,
            "role": author.role,
            "source_id": f"{parsed.document.source_id}:{author.actor_source_id}:{author.role}",
        }
        for parsed in documents
        for author in parsed.authors
    ]
    upsert(session, DocumentAuthor, author_rows)
    pruned = prune(session, DocumentAuthor, parliament_id, {row["source_id"] for row in author_rows})

    steps = [step for parsed in dossiers for step in parsed.steps]
    step_ids = _load_steps(session, parliament_id, steps, dossier_ids, document_ids)
    session.commit()

    stats: Counter[str] = Counter(
        dossiers=len(dossiers),
        dossier_steps=len(steps),
        documents=len(documents),
        document_authors=len(author_rows),
        withdrawn_cosignatures=sum(d.withdrawn_cosignatures for d in documents),
        pruned_rows=pruned,
    )
    logger.info(
        "%d dossiers législatifs, %d étapes, %d documents, %d auteurs et cosignataires",
        len(dossiers),
        len(steps),
        len(documents),
        len(author_rows),
    )
    return DossierImport(
        linker=DossierLinker(dossiers, {d.document.source_id: d.document.title or "" for d in documents}),
        dossier_ids=dossier_ids,
        step_ids=step_ids,
        document_source_ids=frozenset(document_ids),
        stats=stats,
    )


def _load_steps(
    session: Session,
    parliament_id: int,
    steps: list[StepRecord],
    dossier_ids: dict[str, int],
    document_ids: dict[str, int],
) -> dict[str, int]:
    """Deux passes : les étapes d'abord, puis le lien vers l'étape parente (l'id n'existe qu'après insertion)."""

    def row(step: StepRecord, parent_id: int | None) -> dict[str, Any]:
        return {
            "parliament_id": parliament_id,
            "dossier_id": dossier_ids[step.dossier_source_id],
            "parent_id": parent_id,
            "source_id": step.source_id,
            "code": step.code,
            "label": step.label,
            "date": step.date,
            "organ_source_id": step.organ_source_id,
            "document_id": document_ids.get(step.document_source_id or ""),
        }

    upsert(session, DossierStep, [row(step, None) for step in steps])
    step_ids = source_id_map(session, DossierStep, parliament_id, [step.source_id for step in steps])
    upsert(session, DossierStep, [row(step, step_ids.get(step.parent_source_id or "")) for step in steps])
    return step_ids


def prune_stale_dossiers(session: Session, parliament_id: int, dossiers: DossierImport) -> int:
    """Supprime étapes, documents et dossiers disparus de la source.

    Appelé après le rattachement des scrutins, pour qu'aucun scrutin ne pointe
    encore vers une étape ou un dossier supprimé. Ordre : des tables qui
    référencent vers celles qui sont référencées.
    """
    stale_steps = _stale_ids(session, DossierStep, parliament_id, set(dossiers.step_ids))
    stale_dossiers = _stale_ids(session, Dossier, parliament_id, set(dossiers.dossier_ids))
    # Détacher d'abord ce qui pointe vers les lignes à supprimer : scrutins (y compris ceux
    # d'une autre législature, non réimportés ici) et étapes filles (auto-référence parent_id).
    for chunk in chunked(stale_steps, IN_CLAUSE_CHUNK):
        session.execute(update(VoteEvent).where(VoteEvent.dossier_step_id.in_(chunk)).values(dossier_step_id=None))
        session.execute(update(DossierStep).where(DossierStep.parent_id.in_(chunk)).values(parent_id=None))
    for chunk in chunked(stale_dossiers, IN_CLAUSE_CHUNK):
        session.execute(
            update(VoteEvent)
            .where(VoteEvent.dossier_id.in_(chunk))
            .values(dossier_id=None, dossier_step_id=None, dossier_link_method=None)
        )
        session.execute(
            update(AgendaItem).where(AgendaItem.dossier_id.in_(chunk)).values(dossier_id=None, dossier_link_method=None)
        )

    removed = prune(session, DossierStep, parliament_id, set(dossiers.step_ids))
    removed += prune(session, Document, parliament_id, set(dossiers.document_source_ids))
    removed += prune(session, Dossier, parliament_id, set(dossiers.dossier_ids))
    session.commit()
    if stale_dossiers:
        logger.warning("%d dossiers absents de la source supprimés de la base", len(stale_dossiers))
    return removed


def _stale_ids(session: Session, model: type[Dossier] | type[DossierStep], parliament_id: int, keep: set[str]) -> list[int]:
    rows = session.execute(select(model.source_id, model.id).where(model.parliament_id == parliament_id))
    return [id_ for source_id, id_ in rows if source_id not in keep]
