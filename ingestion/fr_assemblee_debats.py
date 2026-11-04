"""Comptes rendus intégraux des séances publiques de l'Assemblée nationale.

Archive « syseron.xml.zip » de la législature : un fichier XML par séance, avec
l'ordre du jour (arbre de points : texte discuté → discussion générale →
article…) et chaque paragraphe du compte rendu (orateur, qualité, texte,
horodatage vidéo, article et amendement discutés).

Le XML est lu avec defusedxml (protection contre les fichiers XML piégés).
Les points sont tantôt imbriqués, tantôt à plat : l'arbre est reconstruit dans
l'ordre du document à partir du niveau (`nivpoint`) de chaque point.
"""

from __future__ import annotations

import datetime as dt
import logging
import re
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from xml.etree.ElementTree import Element

from defusedxml import ElementTree as SafeElementTree
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from db.upsert import chunked, prune, source_id_map, upsert
from ingestion.fr_assemblee_dossiers import DossierLinker
from ingestion.sources import iter_zip_files, parse_int, record_rows
from models.schema import AgendaItem, Sitting, Speech, SpeechKind, VoteEvent

logger = logging.getLogger(__name__)

NS = "{http://schemas.assemblee-nationale.fr/referentiel}"
REPORTS_PREFIX = "xml/compteRendu/"
REPORT_BATCH_SIZE = 25
IN_CLAUSE_CHUNK = 900
DOSSIER_TITLE_CODE_PREFIX = "TITRE_TEXTE"
PRESIDENT_PREFIX = "Présidence de "

# Points d'ordre du jour de pure procédure, jamais rattachés à un dossier même si leur titre
# partage des mots avec lui (« Nomination d'un vice-président de l'Assemblée nationale »…).
_PROCEDURAL_TITLE = re.compile(
    r"^(questions?|souhaits|démissions?|modification de l.ordre|hommage|éloge|déclaration|dépôt|"
    r"nomination|fixation|ordre du jour|communication|élection|rappels? au règlement|clôture|ouverture|"
    r"suspension|remplacement|cessation|décès|annonce|retrait)",
    re.IGNORECASE,
)
_PRESIDING = re.compile(r"^(M\.|Mme) (le|la) présidente?$", re.IGNORECASE)
_VOTE_CODES = re.compile(r"^(SCR|SCyRUT|ANN_SCR|ADOP_|REJET_|RETRAIT_|ADT_SORTS|AM8ENDSORT|SORT_|ART_SORT|VOTE_|AUTRE_VOTE)")
_SPEECH_CODES = re.compile(r"^(PAROLE_|DISC_|QOSD|QG|RAP_REGLEMENT|MOTION_|EXPL_VOTE)")


# --- Enregistrements issus du parsing ----------------------------------------


@dataclass(frozen=True)
class SittingRecord:
    source_id: str
    report_source_id: str
    legislature: str | None
    date: dt.date | None
    number: int | None
    day_number: int | None
    session_label: str | None
    president_name: str | None
    report_status: str | None


@dataclass(frozen=True)
class AgendaItemRecord:
    source_id: str
    parent_source_id: str | None
    position: int | None
    level: int
    code: str | None
    title: str


@dataclass(frozen=True)
class SpeechRecord:
    source_id: str
    agenda_item_source_id: str | None
    position: int | None
    speaker_source_id: str | None
    speaker_name: str | None
    speaker_role: str | None
    presiding: bool
    kind: SpeechKind
    code: str | None
    text: str
    video_time_s: float | None
    article_ref: str | None
    amendment_ref: str | None


@dataclass(frozen=True)
class ParsedReport:
    sitting: SittingRecord
    items: tuple[AgendaItemRecord, ...]
    speeches: tuple[SpeechRecord, ...]


# --- Parsing -----------------------------------------------------------------


def speech_kind(code: str | None) -> SpeechKind:
    code = code or ""
    if code.startswith("INTERRUPTION"):
        return SpeechKind.INTERRUPTION
    if _VOTE_CODES.match(code):
        return SpeechKind.VOTE_PROCEDURE
    if _SPEECH_CODES.match(code):
        return SpeechKind.SPEECH
    return SpeechKind.PROCEDURE


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _one_line(text: str | None) -> str:
    return " ".join((text or "").replace("\xa0", " ").split())


def _element_text(element: Element) -> str:
    """Texte d'un élément, où <br/> devient un saut de ligne (les autres balises sont aplaties)."""
    parts = [element.text or ""]
    for child in element:
        parts.append("\n" if _local(child.tag) == "br" else _element_text(child))
        parts.append(child.tail or "")
    return "".join(parts)


def _clean_text(text: str) -> str:
    lines = (_one_line(line) for line in text.split("\n"))
    return "\n".join(line for line in lines if line)


def _optional(value: str | None) -> str | None:
    cleaned = _one_line(value)
    return cleaned or None


def _sitting_date(value: str | None) -> dt.date | None:
    """« 20250123090000000 » → 2025-01-23."""
    try:
        return dt.datetime.strptime((value or "")[:8], "%Y%m%d").date()
    except ValueError:
        return None


def _video_time(text_element: Element | None) -> float | None:
    try:
        return float(text_element.get("stime")) if text_element is not None else None
    except (TypeError, ValueError):
        return None


def _point_title(point: Element) -> str:
    # Attention : un Element sans enfant est « faux » en Python, d'où le test explicite à None.
    text_element = point.find(f"{NS}texte")
    return _one_line(_element_text(text_element)) if text_element is not None else ""


def _parse_speech(report_uid: str, paragraph: Element, agenda_item: str | None) -> SpeechRecord:
    speaker = paragraph.find(f"{NS}orateurs/{NS}orateur")
    name = _optional(speaker.findtext(f"{NS}nom")) if speaker is not None else None
    actor = paragraph.get("id_acteur") or ""
    text_element = paragraph.find(f"{NS}texte")
    # id_syceron est unique et toujours présent dans les données actuelles ; à défaut, la position.
    paragraph_id = paragraph.get("id_syceron") or f"pos{paragraph.get('ordre_absolu_seance')}"
    return SpeechRecord(
        source_id=f"{report_uid}:{paragraph_id}",
        agenda_item_source_id=agenda_item,
        position=parse_int(paragraph.get("ordre_absolu_seance")),
        speaker_source_id=actor if actor.startswith("PA") else None,
        speaker_name=name,
        speaker_role=_optional(speaker.findtext(f"{NS}qualite")) if speaker is not None else None,
        presiding=bool(name and _PRESIDING.match(name)),
        kind=speech_kind(paragraph.get("code_grammaire")),
        code=paragraph.get("code_grammaire"),
        text=_clean_text(_element_text(text_element)) if text_element is not None else "",
        video_time_s=_video_time(text_element),
        article_ref=_optional(paragraph.get("art")),
        amendment_ref=_optional(paragraph.get("adt")),
    )


def parse_report(xml: bytes) -> ParsedReport:
    root = SafeElementTree.fromstring(xml)
    uid = root.findtext(f"{NS}uid") or ""
    meta = root.find(f"{NS}metadonnees")
    meta = meta if meta is not None else Element("metadonnees")
    president = _optional(meta.findtext(f"{NS}sommaire/{NS}presidentSeance"))
    sitting = SittingRecord(
        source_id=root.findtext(f"{NS}seanceRef") or uid,
        report_source_id=uid,
        legislature=meta.findtext(f"{NS}legislature"),
        date=_sitting_date(meta.findtext(f"{NS}dateSeance")),
        number=parse_int(meta.findtext(f"{NS}numSeance")),
        day_number=parse_int(meta.findtext(f"{NS}numSeanceJour")),
        session_label=_optional(meta.findtext(f"{NS}session")),
        president_name=president.removeprefix(PRESIDENT_PREFIX) if president else None,
        report_status=meta.findtext(f"{NS}etat"),
    )

    items: list[AgendaItemRecord] = []
    speeches: list[SpeechRecord] = []
    open_points: list[tuple[int, str]] = []  # (niveau, source_id) des points en cours, du plus large au plus fin

    def walk(element: Element) -> None:
        for child in element:
            tag = _local(child.tag)
            if tag == "point":
                level = parse_int(child.get("nivpoint")) or 1
                while open_points and open_points[-1][0] >= level:
                    open_points.pop()
                source_id = f"{uid}:{child.get('id_syceron')}:{child.get('ordre_absolu_seance')}"
                items.append(
                    AgendaItemRecord(
                        source_id=source_id,
                        parent_source_id=open_points[-1][1] if open_points else None,
                        position=parse_int(child.get("ordre_absolu_seance")),
                        level=level,
                        code=child.get("code_grammaire"),
                        title=_point_title(child),
                    )
                )
                open_points.append((level, source_id))
                walk(child)
            elif tag == "paragraphe":
                speeches.append(_parse_speech(uid, child, open_points[-1][1] if open_points else None))
            else:
                walk(child)  # contenu, interExtraction, ouvertureSeance, changementPresidence…

    content = root.find(f"{NS}contenu")
    if content is not None:
        walk(content)
    return ParsedReport(sitting=sitting, items=tuple(items), speeches=tuple(speeches))


# --- Chargement --------------------------------------------------------------


@dataclass(frozen=True)
class DebateImport:
    sitting_ids: dict[str, int]
    sitting_source_ids: frozenset[str]
    item_source_ids: frozenset[str]
    speech_source_ids: frozenset[str]
    stats: Counter[str]


def _iter_report_batches(debates_zip: Path) -> Iterator[list[ParsedReport]]:
    batch: list[ParsedReport] = []
    for _name, content in iter_zip_files(debates_zip, REPORTS_PREFIX, ".xml"):
        batch.append(parse_report(content))
        if len(batch) == REPORT_BATCH_SIZE:
            yield batch
            batch = []
    if batch:
        yield batch


def _item_links(report: ParsedReport, linker: DossierLinker) -> dict[str, Any]:
    """Dossier de chaque point : celui du point racine (« titre du texte »), hérité par ses sous-points."""
    links: dict[str, Any] = {}
    for item in report.items:  # ordre du document : un parent précède toujours ses enfants
        if item.parent_source_id is not None:
            links[item.source_id] = links.get(item.parent_source_id)
        elif (item.code or "").startswith(DOSSIER_TITLE_CODE_PREFIX) and not _PROCEDURAL_TITLE.match(item.title):
            links[item.source_id] = linker.link_agenda_item(report.sitting.source_id, item.title)
        else:
            links[item.source_id] = None
    return links


def load_debates(
    session: Session,
    parliament_id: int,
    legislature_ids: dict[str, int],
    member_ids: dict[str, int],
    resolver: Any,
    linker: DossierLinker,
    dossier_ids: dict[str, int],
    debates_zip: Path,
) -> DebateImport:
    """Importe séances, ordre du jour et interventions, par lots de comptes rendus.

    `resolver` (fr_assemblee.GroupResolver) donne le groupe d'un député à la date de la séance.
    """
    stats: Counter[str] = Counter()
    sitting_ids: dict[str, int] = {}
    kept_items: set[str] = set()
    kept_speeches: set[str] = set()
    for batch in _iter_report_batches(debates_zip):
        sitting_rows = [
            {
                **{k: v for k, v in row.items() if k != "legislature"},
                "legislature_id": legislature_ids.get(row["legislature"] or ""),
            }
            for row in record_rows([r.sitting for r in batch], parliament_id=parliament_id)
        ]
        upsert(session, Sitting, sitting_rows)
        batch_sittings = source_id_map(session, Sitting, parliament_id, [r.sitting.source_id for r in batch])
        sitting_ids.update(batch_sittings)

        item_ids = _load_agenda_items(session, parliament_id, batch, batch_sittings, linker, dossier_ids, stats)
        speech_rows = [
            _speech_row(parliament_id, report, speech, batch_sittings, item_ids, member_ids, resolver)
            for report in batch
            for speech in report.speeches
        ]
        upsert(session, Speech, speech_rows)
        session.commit()

        kept_items.update(item_ids)
        kept_speeches.update(row["source_id"] for row in speech_rows)
        stats["sittings"] += len(batch)
        stats["speeches"] += len(speech_rows)

    stats["agenda_items"] = len(kept_items)
    logger.info(
        "%d séances, %d points d'ordre du jour (%d rattachés à un dossier), %d paragraphes de compte rendu",
        stats["sittings"],
        stats["agenda_items"],
        stats["linked_agenda_items"],
        stats["speeches"],
    )
    return DebateImport(
        sitting_ids=sitting_ids,
        sitting_source_ids=frozenset(sitting_ids),
        item_source_ids=frozenset(kept_items),
        speech_source_ids=frozenset(kept_speeches),
        stats=stats,
    )


def _load_agenda_items(
    session: Session,
    parliament_id: int,
    batch: list[ParsedReport],
    sitting_ids: dict[str, int],
    linker: DossierLinker,
    dossier_ids: dict[str, int],
    stats: Counter[str],
) -> dict[str, int]:
    """Deux passes, comme pour les étapes de dossiers : les points, puis le lien vers le parent."""
    rows: list[tuple[AgendaItemRecord, dict[str, Any]]] = []
    for report in batch:
        links = _item_links(report, linker)
        for item in report.items:
            link = links[item.source_id]
            dossier_id = dossier_ids.get(link.dossier_source_id) if link else None
            if dossier_id is not None and item.parent_source_id is None:
                stats["linked_agenda_items"] += 1
            rows.append(
                (
                    item,
                    {
                        "parliament_id": parliament_id,
                        "sitting_id": sitting_ids[report.sitting.source_id],
                        "parent_id": None,
                        "source_id": item.source_id,
                        "position": item.position,
                        "level": item.level,
                        "code": item.code,
                        "title": item.title,
                        "dossier_id": dossier_id,
                        "dossier_link_method": link.method if dossier_id is not None else None,
                    },
                )
            )
    upsert(session, AgendaItem, [row for _item, row in rows])
    item_ids = source_id_map(session, AgendaItem, parliament_id, [item.source_id for item, _row in rows])
    upsert(
        session,
        AgendaItem,
        [{**row, "parent_id": item_ids.get(item.parent_source_id or "")} for item, row in rows],
    )
    return item_ids


def _speech_row(
    parliament_id: int,
    report: ParsedReport,
    speech: SpeechRecord,
    sitting_ids: dict[str, int],
    item_ids: dict[str, int],
    member_ids: dict[str, int],
    resolver: Any,
) -> dict[str, Any]:
    member_id = member_ids.get(speech.speaker_source_id or "")
    return {
        "parliament_id": parliament_id,
        "sitting_id": sitting_ids[report.sitting.source_id],
        "agenda_item_id": item_ids.get(speech.agenda_item_source_id or ""),
        "source_id": speech.source_id,
        "position": speech.position,
        "member_id": member_id,
        "speaker_source_id": speech.speaker_source_id,
        "speaker_name": speech.speaker_name,
        "speaker_role": speech.speaker_role,
        "group_id": resolver.group_at(member_id, report.sitting.date) if member_id is not None else None,
        "presiding": speech.presiding,
        "kind": speech.kind,
        "code": speech.code,
        "text": speech.text,
        "video_time_s": speech.video_time_s,
        "article_ref": speech.article_ref,
        "amendment_ref": speech.amendment_ref,
    }


def prune_stale_debates(session: Session, parliament_id: int, debates: DebateImport) -> int:
    """Supprime interventions, points et séances disparus de la source.

    Appelé après le chargement des scrutins. On détache d'abord ce qui pointe vers
    les lignes à supprimer : scrutins (séance) et sous-points (parent_id).
    """
    removed = prune(session, Speech, parliament_id, set(debates.speech_source_ids))

    stale_items = _stale_ids(session, AgendaItem, parliament_id, set(debates.item_source_ids))
    for chunk in chunked(stale_items, IN_CLAUSE_CHUNK):
        session.execute(update(AgendaItem).where(AgendaItem.parent_id.in_(chunk)).values(parent_id=None))
    removed += prune(session, AgendaItem, parliament_id, set(debates.item_source_ids))

    stale_sittings = _stale_ids(session, Sitting, parliament_id, set(debates.sitting_source_ids))
    for chunk in chunked(stale_sittings, IN_CLAUSE_CHUNK):
        session.execute(update(VoteEvent).where(VoteEvent.sitting_id.in_(chunk)).values(sitting_id=None))
    removed += prune(session, Sitting, parliament_id, set(debates.sitting_source_ids))
    session.commit()
    if stale_sittings:
        logger.warning("%d séances absentes de la source supprimées de la base", len(stale_sittings))
    return removed


def _stale_ids(session: Session, model: type[AgendaItem] | type[Sitting], parliament_id: int, keep: set[str]) -> list[int]:
    rows = session.execute(select(model.source_id, model.id).where(model.parliament_id == parliament_id))
    return [id_ for source_id, id_ in rows if source_id not in keep]
