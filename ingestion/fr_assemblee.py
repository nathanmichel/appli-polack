"""Ingestion de l'Assemblée nationale (France) depuis https://data.assemblee-nationale.fr.

Deux archives de la législature :
- AMO30 « tous acteurs, tous mandats, tous organes » : députés (y compris ceux
  qui ont quitté leur siège en cours de législature), groupes politiques et
  appartenances datées ;
- « Scrutins » : un fichier JSON par scrutin, avec le vote nominatif par groupe.

Le parsing (fonctions `parse_*`) est pur et testable ; le chargement
(`import_all`) écrit en base par upsert, donc sans doublons si on relance.
"""

from __future__ import annotations

import datetime as dt
import logging
import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.upsert import prune, source_id_map, upsert
from ingestion.fr_assemblee_debats import load_debates, prune_stale_debates
from ingestion.fr_assemblee_dossiers import DossierImport, load_dossiers, prune_stale_dossiers
from ingestion.sources import (
    as_list,
    download,
    iter_zip_json,
    parse_date,
    parse_int,
    record_rows,
    with_foreign_keys,
    xml_text,
)
from models.schema import (
    IndividualVote,
    Legislature,
    Mandate,
    Member,
    Membership,
    Parliament,
    PoliticalGroup,
    SubjectKind,
    VoteEvent,
    VotePosition,
)

logger = logging.getLogger(__name__)

PARLIAMENT = {"code": "FR-AN", "name": "Assemblée nationale", "country_code": "FR", "chamber": "lower"}
DEFAULT_LEGISLATURE = "17"
REPOSITORY_URL = "https://data.assemblee-nationale.fr/static/openData/repository"
ACTORS_PATH = "amo/tous_acteurs_mandats_organes_xi_legislature/AMO30_tous_acteurs_tous_mandats_tous_organes_historique.json.zip"
VOTES_PATH = "loi/scrutins/Scrutins.json.zip"
DOSSIERS_PATH = "loi/dossiers_legislatifs/Dossiers_Legislatifs.json.zip"
DEBATES_PATH = "vp/syceronbrut/syseron.xml.zip"  # « syseron » : orthographe du portail

ASSEMBLY_ORGAN_TYPE = "ASSEMBLEE"
GROUP_ORGAN_TYPE = "GP"
VOTE_EVENT_BATCH_SIZE = 500
PROGRESS_LOG_EVERY = 2_000

# Listes nominatives d'un groupe → position. (« nonVotantsVolontaires » n'existe
# que dans les décomptes globaux, pas dans les listes nominatives.)
POSITION_LISTS = {
    "pours": VotePosition.FOR,
    "contres": VotePosition.AGAINST,
    "abstentions": VotePosition.ABSTENTION,
    "nonVotants": VotePosition.NOT_VOTING,
}


# --- Sources -----------------------------------------------------------------


@dataclass(frozen=True)
class SourceFiles:
    actors_url: str
    votes_url: str
    dossiers_url: str
    debates_url: str

    @property
    def actors_filename(self) -> str:
        return self.actors_url.rsplit("/", 1)[-1]

    @property
    def debates_filename(self) -> str:
        return self.debates_url.rsplit("/", 1)[-1]

    @property
    def votes_filename(self) -> str:
        return self.votes_url.rsplit("/", 1)[-1]

    @property
    def dossiers_filename(self) -> str:
        return self.dossiers_url.rsplit("/", 1)[-1]


def source_files(legislature: str) -> SourceFiles:
    base = f"{REPOSITORY_URL}/{legislature}"
    return SourceFiles(
        actors_url=f"{base}/{ACTORS_PATH}",
        votes_url=f"{base}/{VOTES_PATH}",
        dossiers_url=f"{base}/{DOSSIERS_PATH}",
        debates_url=f"{base}/{DEBATES_PATH}",
    )


# --- Enregistrements issus du parsing ----------------------------------------


@dataclass(frozen=True)
class LegislatureRecord:
    source_id: str
    number: int | None
    start_date: dt.date | None
    end_date: dt.date | None


@dataclass(frozen=True)
class GroupRecord:
    source_id: str
    name: str
    short_name: str | None
    color: str | None
    start_date: dt.date | None
    end_date: dt.date | None


@dataclass(frozen=True)
class MemberRecord:
    source_id: str
    civility: str | None
    first_name: str
    last_name: str
    birth_date: dt.date | None


@dataclass(frozen=True)
class MandateRecord:
    source_id: str
    member_source_id: str
    start_date: dt.date | None
    end_date: dt.date | None
    end_reason: str | None
    constituency: str | None


@dataclass(frozen=True)
class MembershipRecord:
    source_id: str
    member_source_id: str
    group_source_id: str
    role: str | None
    start_date: dt.date | None
    end_date: dt.date | None


@dataclass(frozen=True)
class ParsedActor:
    member: MemberRecord
    mandates: tuple[MandateRecord, ...]
    memberships: tuple[MembershipRecord, ...]


@dataclass(frozen=True)
class VoteEventRecord:
    source_id: str
    number: int | None
    date: dt.date | None
    title: str
    vote_type: str | None
    requester: str | None
    result: str | None
    voters: int | None
    expressed: int | None
    required_majority: int | None
    count_for: int | None
    count_against: int | None
    count_abstention: int | None
    count_not_voting: int | None
    subject_kind: SubjectKind


@dataclass(frozen=True)
class IndividualVoteRecord:
    member_source_id: str
    group_source_id: str | None
    position: VotePosition
    by_delegation: bool
    intended_position: VotePosition | None = None


@dataclass(frozen=True)
class ParsedVoteEvent:
    event: VoteEventRecord
    votes: tuple[IndividualVoteRecord, ...]
    # Pour le rattachement au dossier (non stockés tels quels) :
    sitting_ref: str | None = None
    dossier_ref: str | None = None


@dataclass(frozen=True)
class ImportStats:
    members: int = 0
    mandates: int = 0
    groups: int = 0
    memberships: int = 0
    skipped_memberships: int = 0
    vote_events: int = 0
    individual_votes: int = 0
    resolved_group_refs: int = 0
    unresolved_groups: int = 0
    unknown_members: int = 0
    duplicate_votes: int = 0
    dossiers: int = 0
    dossier_steps: int = 0
    documents: int = 0
    document_authors: int = 0
    withdrawn_cosignatures: int = 0
    links_source: int = 0
    links_seance: int = 0
    links_seance_titre: int = 0
    unlinked_vote_events: int = 0
    sittings: int = 0
    agenda_items: int = 0
    linked_agenda_items: int = 0
    speeches: int = 0
    pruned_rows: int = 0


# --- Parsing -----------------------------------------------------------------








def _organ_ref(mandat: dict[str, Any]) -> str | None:
    refs = as_list((mandat.get("organes") or {}).get("organeRef"))
    return refs[0] if refs else None


def _constituency(mandat: dict[str, Any]) -> str | None:
    place = (mandat.get("election") or {}).get("lieu") or {}
    department = place.get("departement")
    if not department:
        return None
    label = f"{department} ({place['numDepartement']})" if place.get("numDepartement") else department
    return f"{label} – circonscription {place['numCirco']}" if place.get("numCirco") else label


def parse_legislature(organe_doc: dict[str, Any], legislature: str) -> LegislatureRecord | None:
    organe = organe_doc["organe"]
    if organe.get("codeType") != ASSEMBLY_ORGAN_TYPE or organe.get("legislature") != legislature:
        return None
    period = organe.get("viMoDe") or {}
    return LegislatureRecord(
        source_id=legislature,
        number=parse_int(legislature),
        start_date=parse_date(period.get("dateDebut")),
        end_date=parse_date(period.get("dateFin")),
    )


def parse_group(organe_doc: dict[str, Any], legislature: str) -> GroupRecord | None:
    organe = organe_doc["organe"]
    if organe.get("codeType") != GROUP_ORGAN_TYPE or organe.get("legislature") != legislature:
        return None
    period = organe.get("viMoDe") or {}
    return GroupRecord(
        source_id=organe["uid"],
        name=organe["libelle"],
        short_name=organe.get("libelleAbrege"),
        color=organe.get("couleurAssociee"),
        start_date=parse_date(period.get("dateDebut")),
        end_date=parse_date(period.get("dateFin")),
    )


def parse_actor(acteur_doc: dict[str, Any], legislature: str) -> ParsedActor | None:
    """Renvoie le député et ses mandats, ou None s'il n'a pas siégé pendant `legislature`."""
    acteur = acteur_doc["acteur"]
    uid = xml_text(acteur["uid"])
    mandats = [m for m in as_list((acteur.get("mandats") or {}).get("mandat")) if m.get("legislature") == legislature]
    assembly_mandats = [m for m in mandats if m.get("typeOrgane") == ASSEMBLY_ORGAN_TYPE]
    if not assembly_mandats:
        return None

    civil = acteur["etatCivil"]
    ident = civil["ident"]
    member = MemberRecord(
        source_id=uid,
        civility=ident.get("civ"),
        first_name=ident["prenom"],
        last_name=ident["nom"],
        birth_date=parse_date((civil.get("infoNaissance") or {}).get("dateNais")),
    )
    mandates = tuple(
        MandateRecord(
            source_id=m["uid"],
            member_source_id=uid,
            start_date=parse_date(m.get("dateDebut")),
            end_date=parse_date(m.get("dateFin")),
            end_reason=(m.get("mandature") or {}).get("causeFin"),
            constituency=_constituency(m),
        )
        for m in assembly_mandats
    )
    memberships = tuple(
        MembershipRecord(
            source_id=m["uid"],
            member_source_id=uid,
            group_source_id=group_ref,
            role=(m.get("infosQualite") or {}).get("codeQualite"),
            start_date=parse_date(m.get("dateDebut")),
            end_date=parse_date(m.get("dateFin")),
        )
        for m in mandats
        if m.get("typeOrgane") == GROUP_ORGAN_TYPE and (group_ref := _organ_ref(m))
    )
    return ParsedActor(member=member, mandates=mandates, memberships=memberships)

# Mises au point : mêmes listes, plus les corrections pour dysfonctionnement du vote électronique.
CORRECTION_LISTS = {
    **POSITION_LISTS,
    "nonVotantsVolontaires": VotePosition.NOT_VOTING,
    "pour": VotePosition.FOR,
    "contre": VotePosition.AGAINST,
}


def _declared_corrections(scrutin: dict[str, Any]) -> dict[str, VotePosition]:
    """Député → position déclarée dans une mise au point (listes parfois imbriquées ou nulles)."""
    corrections: dict[str, VotePosition] = {}
    section = scrutin.get("miseAuPoint") or {}
    for block in (section, section.get("dysfonctionnement") or {}):
        for list_name, position in CORRECTION_LISTS.items():
            for entry in as_list(block.get(list_name)):
                for voter in as_list((entry or {}).get("votant")):
                    if voter and voter.get("acteurRef"):
                        corrections[voter["acteurRef"]] = position
    return corrections


def _nominal_voters(group: dict[str, Any], list_name: str) -> list[dict[str, Any]]:
    nominal = (group.get("vote") or {}).get("decompteNominatif") or {}
    return as_list((nominal.get(list_name) or {}).get("votant"))


_SUBJECT_PATTERNS = (
    (re.compile(r"(l'|les |le )(sous-)?amendements?\b"), SubjectKind.AMENDMENT),
    (re.compile(r"(l'|les )articles?\b"), SubjectKind.ARTICLE),
    (re.compile(r"l'ensemble\b"), SubjectKind.WHOLE),
    (re.compile(r"(la |les )motions?\b"), SubjectKind.MOTION),
)


def subject_kind(title: str) -> SubjectKind:
    """Nature du scrutin d'après le début de son intitulé (« l'amendement n° 3… », « l'ensemble du… »)."""
    head = title.strip().lower().replace("’", "'")
    for pattern, kind in _SUBJECT_PATTERNS:
        if pattern.match(head):
            return kind
    return SubjectKind.OTHER


def parse_vote_event(scrutin_doc: dict[str, Any]) -> ParsedVoteEvent:
    scrutin = scrutin_doc["scrutin"]
    synthesis = scrutin.get("syntheseVote") or {}
    counts = synthesis.get("decompte") or {}
    title = scrutin.get("titre") or (scrutin.get("objet") or {}).get("libelle") or ""
    event = VoteEventRecord(
        source_id=scrutin["uid"],
        number=parse_int(scrutin.get("numero")),
        date=parse_date(scrutin.get("dateScrutin")),
        title=title.strip(),
        vote_type=(scrutin.get("typeVote") or {}).get("libelleTypeVote"),
        requester=((scrutin.get("demandeur") or {}).get("texte") or None),
        result=(scrutin.get("sort") or {}).get("code"),
        voters=parse_int(synthesis.get("nombreVotants")),
        expressed=parse_int(synthesis.get("suffragesExprimes")),
        required_majority=parse_int(synthesis.get("nbrSuffragesRequis")),
        count_for=parse_int(counts.get("pour")),
        count_against=parse_int(counts.get("contre")),
        count_abstention=parse_int(counts.get("abstentions")),
        count_not_voting=parse_int(counts.get("nonVotants")),
        subject_kind=subject_kind(title),
    )
    corrections = _declared_corrections(scrutin)
    groups = as_list((((scrutin.get("ventilationVotes") or {}).get("organe") or {}).get("groupes") or {}).get("groupe"))
    votes = tuple(
        IndividualVoteRecord(
            member_source_id=voter["acteurRef"],
            group_source_id=group.get("organeRef"),
            position=position,
            by_delegation=str(voter.get("parDelegation")).lower() == "true",
            intended_position=corrections.get(voter["acteurRef"]),
        )
        for group in groups
        for list_name, position in POSITION_LISTS.items()
        for voter in _nominal_voters(group, list_name)
    )
    return ParsedVoteEvent(
        event=event,
        votes=votes,
        sitting_ref=scrutin.get("seanceRef"),
        dossier_ref=((scrutin.get("objet") or {}).get("dossierLegislatif") or {}).get("dossierRef"),
    )


# --- Chargement --------------------------------------------------------------


class GroupResolver:
    """Retrouve le groupe d'un député à une date, à partir de ses appartenances."""

    def __init__(self, periods: Iterable[tuple[int, int, dt.date | None, dt.date | None]]) -> None:
        by_member: dict[int, list[tuple[dt.date | None, dt.date | None, int]]] = defaultdict(list)
        for member_id, group_id, start, end in periods:
            by_member[member_id].append((start, end, group_id))
        # Le plus récent d'abord, au cas où deux périodes se chevauchent.
        self._periods = {
            member_id: sorted(items, key=lambda item: item[0] or dt.date.min, reverse=True)
            for member_id, items in by_member.items()
        }

    def group_at(self, member_id: int, day: dt.date | None) -> int | None:
        if day is None:
            return None
        for start, end, group_id in self._periods.get(member_id, ()):
            if (start is None or start <= day) and (end is None or day <= end):
                return group_id
        return None






def _ensure_parliament(session: Session) -> int:
    upsert(session, Parliament, [PARLIAMENT], conflict_columns=("code",))
    return session.scalar(select(Parliament.id).where(Parliament.code == PARLIAMENT["code"]))


def _load_organs(session: Session, parliament_id: int, actors_zip: Path, legislature: str) -> tuple[int, dict[str, int]]:
    legislature_record: LegislatureRecord | None = None
    groups: list[GroupRecord] = []
    for _name, doc in iter_zip_json(actors_zip, "json/organe/"):
        legislature_record = legislature_record or parse_legislature(doc, legislature)
        if group := parse_group(doc, legislature):
            groups.append(group)
    if legislature_record is None:
        raise ValueError(
            f"Organe ASSEMBLEE de la législature {legislature} introuvable dans {actors_zip.name} : "
            "le format de la source a peut-être changé."
        )

    upsert(session, Legislature, record_rows([legislature_record], parliament_id=parliament_id))
    legislature_id = source_id_map(session, Legislature, parliament_id, [legislature])[legislature]
    upsert(session, PoliticalGroup, record_rows(groups, parliament_id=parliament_id, legislature_id=legislature_id))
    group_ids = source_id_map(session, PoliticalGroup, parliament_id, [g.source_id for g in groups])
    logger.info("Législature %s : %d groupes politiques", legislature, len(groups))
    return legislature_id, group_ids


def _load_actors(
    session: Session,
    parliament_id: int,
    legislature_id: int,
    group_ids: dict[str, int],
    actors_zip: Path,
    legislature: str,
) -> tuple[dict[str, int], GroupResolver, Counter[str]]:
    actors = [
        parsed
        for _name, doc in iter_zip_json(actors_zip, "json/acteur/")
        if (parsed := parse_actor(doc, legislature)) is not None
    ]
    upsert(session, Member, record_rows([a.member for a in actors], parliament_id=parliament_id))
    member_ids = source_id_map(session, Member, parliament_id, [a.member.source_id for a in actors])

    mandates = [m for a in actors for m in a.mandates]
    mandate_rows = [
        with_foreign_keys(row, {"member_source_id": ("member_id", member_ids)})
        for row in record_rows(mandates, parliament_id=parliament_id, legislature_id=legislature_id)
    ]
    upsert(session, Mandate, mandate_rows)
    pruned = prune(
        session, Mandate, parliament_id, {m.source_id for m in mandates}, Mandate.legislature_id == legislature_id
    )

    memberships = [m for a in actors for m in a.memberships]
    known = [m for m in memberships if m.group_source_id in group_ids]
    skipped = len(memberships) - len(known)
    if skipped:
        logger.warning("%d appartenances ignorées : groupe absent de la législature %s", skipped, legislature)
    membership_rows = [
        with_foreign_keys(
            row,
            {"member_source_id": ("member_id", member_ids), "group_source_id": ("group_id", group_ids)},
        )
        for row in record_rows(known, parliament_id=parliament_id)
    ]
    upsert(session, Membership, membership_rows)
    pruned += prune(
        session,
        Membership,
        parliament_id,
        {m.source_id for m in known},
        Membership.group_id.in_(list(group_ids.values())),
    )
    session.commit()

    resolver = GroupResolver(
        (member_ids[m.member_source_id], group_ids[m.group_source_id], m.start_date, m.end_date) for m in known
    )
    stats = Counter(
        members=len(actors),
        mandates=len(mandates),
        groups=len(group_ids),
        memberships=len(known),
        skipped_memberships=skipped,
        pruned_rows=pruned,
    )
    logger.info("%d députés, %d mandats, %d appartenances à un groupe", len(actors), len(mandates), len(known))
    return member_ids, resolver, stats


def _iter_vote_batches(votes_zip: Path) -> Iterator[list[ParsedVoteEvent]]:
    batch: list[ParsedVoteEvent] = []
    for _name, doc in iter_zip_json(votes_zip, "json/"):
        batch.append(parse_vote_event(doc))
        if len(batch) == VOTE_EVENT_BATCH_SIZE:
            yield batch
            batch = []
    if batch:
        yield batch


def _prune_vote_events(session: Session, parliament_id: int, legislature_id: int, seen: set[str]) -> int:
    """Supprime les scrutins de la législature qui ont disparu de la source (et leurs votes)."""
    stale_ids = [
        event_id
        for source_id, event_id in session.execute(
            select(VoteEvent.source_id, VoteEvent.id).where(
                VoteEvent.parliament_id == parliament_id, VoteEvent.legislature_id == legislature_id
            )
        )
        if source_id not in seen
    ]
    if not stale_ids:
        return 0
    removed = prune(session, IndividualVote, parliament_id, set(), IndividualVote.vote_event_id.in_(stale_ids))
    removed += prune(session, VoteEvent, parliament_id, seen, VoteEvent.legislature_id == legislature_id)
    session.commit()
    logger.warning("%d scrutins absents de la source supprimés de la base", len(stale_ids))
    return removed


def _dossiers_cited_by_votes(votes_zip: Path) -> dict[str, set[str]]:
    """Séance → dossiers cités explicitement par ses scrutins (candidats supplémentaires au rattachement)."""
    cited: dict[str, set[str]] = defaultdict(set)
    for _name, doc in iter_zip_json(votes_zip, "json/"):
        parsed = parse_vote_event(doc)
        if parsed.sitting_ref and parsed.dossier_ref:
            cited[parsed.sitting_ref].add(parsed.dossier_ref)
    return cited


def _dossier_columns(dossiers: DossierImport, parsed: ParsedVoteEvent, stats: Counter[str]) -> dict[str, Any]:
    """Colonnes de rattachement au dossier d'un scrutin ; compte les rattachements par méthode."""
    link = dossiers.linker.link(parsed)
    dossier_id = dossiers.dossier_ids.get(link.dossier_source_id) if link else None
    if link is None or dossier_id is None:
        stats["unlinked_vote_events"] += 1
        return {"dossier_id": None, "dossier_step_id": None, "dossier_link_method": None}
    stats[f"links_{link.method.value}"] += 1
    return {
        "dossier_id": dossier_id,
        "dossier_step_id": dossiers.step_ids.get(link.step_source_id or ""),
        "dossier_link_method": link.method,
    }


def _load_votes(
    session: Session,
    parliament_id: int,
    legislature_id: int,
    member_ids: dict[str, int],
    group_ids: dict[str, int],
    resolver: GroupResolver,
    votes_zip: Path,
    dossiers: DossierImport,
    sitting_ids: dict[str, int],
) -> Counter[str]:
    stats: Counter[str] = Counter()
    unknown_refs: Counter[str] = Counter()
    seen_events: set[str] = set()
    for batch in _iter_vote_batches(votes_zip):
        events = [parsed.event for parsed in batch]
        event_rows = [
            {
                **row,
                **_dossier_columns(dossiers, parsed, stats),
                "sitting_id": sitting_ids.get(parsed.sitting_ref or ""),
            }
            for row, parsed in zip(
                record_rows(events, parliament_id=parliament_id, legislature_id=legislature_id), batch
            )
        ]
        upsert(session, VoteEvent, event_rows)
        event_ids = source_id_map(session, VoteEvent, parliament_id, [e.source_id for e in events])

        rows: list[dict[str, Any]] = []
        for parsed in batch:
            event = parsed.event
            seen: set[int] = set()
            for vote in parsed.votes:
                member_id = member_ids.get(vote.member_source_id)
                if member_id is None:
                    stats["unknown_members"] += 1
                    unknown_refs[vote.member_source_id] += 1
                    continue
                if member_id in seen:
                    stats["duplicate_votes"] += 1
                    continue
                seen.add(member_id)

                group_id = group_ids.get(vote.group_source_id or "")
                if group_id is None:
                    group_id = resolver.group_at(member_id, event.date)
                    stats["resolved_group_refs" if group_id is not None else "unresolved_groups"] += 1
                rows.append(
                    {
                        "parliament_id": parliament_id,
                        "vote_event_id": event_ids[event.source_id],
                        "member_id": member_id,
                        "group_id": group_id,
                        "source_id": f"{event.source_id}:{vote.member_source_id}",
                        "position": vote.position,
                        "by_delegation": vote.by_delegation,
                        "intended_position": vote.intended_position,
                    }
                )
        upsert(session, IndividualVote, rows)
        stats["pruned_rows"] += prune(
            session,
            IndividualVote,
            parliament_id,
            {row["source_id"] for row in rows},
            IndividualVote.vote_event_id.in_(list(event_ids.values())),
        )
        session.commit()

        seen_events.update(event_ids)
        stats["vote_events"] += len(events)
        stats["individual_votes"] += len(rows)
        if stats["vote_events"] % PROGRESS_LOG_EVERY < VOTE_EVENT_BATCH_SIZE:
            logger.info("… %d scrutins importés", stats["vote_events"])

    stats["pruned_rows"] += _prune_vote_events(session, parliament_id, legislature_id, seen_events)
    if unknown_refs:
        logger.warning(
            "%d votes ignorés : %d députés absents du référentiel (ex. %s)",
            sum(unknown_refs.values()),
            len(unknown_refs),
            ", ".join(list(unknown_refs)[:5]),
        )
    return stats


def import_all(
    session: Session,
    data_dir: Path,
    *,
    legislature: str = DEFAULT_LEGISLATURE,
    offline: bool = False,
) -> ImportStats:
    """Télécharge (si besoin) puis importe députés, groupes, dossiers, débats et scrutins d'une législature."""
    files = source_files(legislature)
    actors_zip = download(files.actors_url, data_dir / files.actors_filename, offline=offline)
    dossiers_zip = download(files.dossiers_url, data_dir / files.dossiers_filename, offline=offline)
    debates_zip = download(files.debates_url, data_dir / files.debates_filename, offline=offline)
    votes_zip = download(files.votes_url, data_dir / files.votes_filename, offline=offline)

    parliament_id = _ensure_parliament(session)
    legislature_id, group_ids = _load_organs(session, parliament_id, actors_zip, legislature)
    member_ids, resolver, reference_stats = _load_actors(
        session, parliament_id, legislature_id, group_ids, actors_zip, legislature
    )
    dossiers = load_dossiers(session, parliament_id, member_ids, dossiers_zip)
    dossiers.linker.add_sitting_dossiers(_dossiers_cited_by_votes(votes_zip))
    debates = load_debates(
        session,
        parliament_id,
        source_id_map(session, Legislature, parliament_id),
        member_ids,
        resolver,
        dossiers.linker,
        dossiers.dossier_ids,
        debates_zip,
    )
    vote_stats = _load_votes(
        session,
        parliament_id,
        legislature_id,
        member_ids,
        group_ids,
        resolver,
        votes_zip,
        dossiers,
        debates.sitting_ids,
    )
    # Débats avant dossiers : un point d'ordre du jour périmé peut encore pointer vers un dossier périmé.
    vote_stats["pruned_rows"] += prune_stale_debates(session, parliament_id, debates)
    vote_stats["pruned_rows"] += prune_stale_dossiers(session, parliament_id, dossiers)

    stats = ImportStats(**(reference_stats + dossiers.stats + debates.stats + vote_stats))
    logger.info(
        "Scrutins rattachés à un dossier : %d par référence publiée, %d par la séance, %d par séance et titre ; "
        "%d sans dossier",
        stats.links_source,
        stats.links_seance,
        stats.links_seance_titre,
        stats.unlinked_vote_events,
    )
    if stats.resolved_group_refs or stats.unresolved_groups:
        logger.warning(
            "Référence de groupe inconnue (ex. PO0) dans les scrutins : %d votes rattachés au groupe du député "
            "à la date du vote, %d sans groupe trouvé",
            stats.resolved_group_refs,
            stats.unresolved_groups,
        )
    return stats
