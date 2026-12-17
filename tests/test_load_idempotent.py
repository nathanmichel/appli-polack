"""Tests du chargement en base : comptages, résolution des groupes, idempotence."""

from __future__ import annotations

import copy
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ingestion import fr_assemblee, fr_assemblee_debats
from models.schema import (
    Document,
    DocumentAuthor,
    AgendaItem,
    Dossier,
    DossierStep,
    IndividualVote,
    Legislature,
    LinkMethod,
    Mandate,
    Member,
    Membership,
    Parliament,
    PoliticalGroup,
    Sitting,
    Speech,
    VoteEvent,
    VotePosition,
)
from tests.conftest import FIXTURES_DIR, load_fixture, write_archives

ALL_TABLES = (
    Parliament,
    Legislature,
    Member,
    Mandate,
    PoliticalGroup,
    Membership,
    VoteEvent,
    IndividualVote,
    Dossier,
    DossierStep,
    Document,
    DocumentAuthor,
    Sitting,
    AgendaItem,
    Speech,
)


def _counts(session: Session) -> dict[str, int]:
    return {model.__tablename__: session.scalar(select(func.count()).select_from(model)) for model in ALL_TABLES}


def _fixture_voter_count() -> int:
    total = 0
    for path in FIXTURES_DIR.glob("scrutin_*.json"):
        parsed = fr_assemblee.parse_vote_event(load_fixture(path.name))
        total += len(parsed.votes)
    return total


def test_import_loads_every_entity(session: Session, raw_dir: Path) -> None:
    stats = fr_assemblee.import_all(session, raw_dir, offline=True)

    counts = _counts(session)
    assert counts["parliament"] == 1
    assert counts["legislature"] == 2  # 17e, plus la 16e pour un dossier ouvert avant
    assert counts["member"] == len(list(FIXTURES_DIR.glob("acteur_*.json")))
    assert counts["political_group"] == 14
    assert counts["vote_event"] == len(list(FIXTURES_DIR.glob("scrutin_*.json")))
    assert counts["dossier"] == len(list(FIXTURES_DIR.glob("dossier_*.json")))
    assert counts["document"] == len(list(FIXTURES_DIR.glob("document_*.json")))
    assert counts["dossier_step"] > counts["dossier"]
    assert counts["document_author"] > 0
    assert counts["individual_vote"] == _fixture_voter_count()
    assert stats.individual_votes == counts["individual_vote"]
    assert stats.unknown_members == 0


def test_import_twice_creates_no_duplicates(session: Session, raw_dir: Path) -> None:
    fr_assemblee.import_all(session, raw_dir, offline=True)
    first = _counts(session)

    fr_assemblee.import_all(session, raw_dir, offline=True)

    assert _counts(session) == first


def _without_first_voter(doc: dict) -> dict:
    """Simule une correction de la source : le premier votant du premier groupe disparaît."""
    corrected = copy.deepcopy(doc)
    group = corrected["scrutin"]["ventilationVotes"]["organe"]["groupes"]["groupe"][0]
    nominal = group["vote"]["decompteNominatif"]
    for list_name in ("pours", "contres", "abstentions", "nonVotants"):
        voters = (nominal.get(list_name) or {}).get("votant")
        if voters:
            nominal[list_name] = {"votant": voters[1:]} if isinstance(voters, list) and len(voters) > 1 else None
            return corrected
    raise AssertionError("aucun votant dans le premier groupe de l'extrait")


def test_reimport_removes_votes_deleted_upstream(session: Session, raw_dir: Path) -> None:
    fr_assemblee.import_all(session, raw_dir, offline=True)
    before = _counts(session)["individual_vote"]

    stats = fr_assemblee.import_all(session, write_archives(raw_dir, _without_first_voter), offline=True)

    removed_per_scrutin = len(list(FIXTURES_DIR.glob("scrutin_*.json")))
    assert _counts(session)["individual_vote"] == before - removed_per_scrutin
    assert stats.pruned_rows == removed_per_scrutin


def test_reimport_updates_changed_values(session: Session, raw_dir: Path) -> None:
    fr_assemblee.import_all(session, raw_dir, offline=True)

    def retitle(doc: dict) -> dict:
        changed = copy.deepcopy(doc)
        changed["scrutin"]["titre"] = "Titre corrigé"
        return changed

    fr_assemblee.import_all(session, write_archives(raw_dir, retitle), offline=True)

    titles = set(session.scalars(select(VoteEvent.title)))
    assert titles == {"Titre corrigé"}


def test_import_stores_requester_and_declared_corrections(session: Session, raw_dir: Path) -> None:
    def with_correction(doc: dict) -> dict:
        changed = copy.deepcopy(doc)
        groups = changed["scrutin"]["ventilationVotes"]["organe"]["groupes"]["groupe"]
        for group in groups if isinstance(groups, list) else [groups]:
            voters = ((group["vote"].get("decompteNominatif") or {}).get("pours") or {}).get("votant")
            if voters:
                first = voters[0] if isinstance(voters, list) else voters
                changed["scrutin"]["miseAuPoint"] = {"contres": {"votant": first}}
                return changed
        return changed

    fr_assemblee.import_all(session, write_archives(raw_dir, with_correction), offline=True)

    assert session.scalar(select(func.count()).where(VoteEvent.requester.is_not(None))) >= 1
    corrected = session.scalars(select(IndividualVote).where(IndividualVote.intended_position.is_not(None))).all()
    assert corrected and all(v.intended_position == VotePosition.AGAINST for v in corrected)
    assert all(v.position == VotePosition.FOR for v in corrected)


def test_import_links_vote_events_to_dossiers(session: Session, raw_dir: Path) -> None:
    fr_assemblee.import_all(session, raw_dir, offline=True)

    links = {
        vote: (dossier, method)
        for vote, dossier, method in session.execute(
            select(VoteEvent.source_id, Dossier.source_id, VoteEvent.dossier_link_method).join(
                Dossier, Dossier.id == VoteEvent.dossier_id
            )
        )
    }
    assert links == {
        "VTANR5L17V499": ("DLR5L17N50636", LinkMethod.SITTING),
        "VTANR5L17V999": ("DLR5L16N49852", LinkMethod.SITTING_TITLE),
        "VTANR5L17V9578": ("DLR5L17N54629", LinkMethod.SOURCE),
    }
    assert session.scalar(select(func.count()).where(VoteEvent.dossier_step_id.is_not(None))) == 3


def test_reimport_removes_dossier_deleted_upstream_and_unlinks_its_votes(session: Session, raw_dir: Path) -> None:
    fr_assemblee.import_all(session, raw_dir, offline=True)
    before = _counts(session)

    drones = "DLR5L17N50636"
    fr_assemblee.import_all(session, write_archives(raw_dir, drop_dossiers=frozenset({drones})), offline=True)

    after = _counts(session)
    assert after["dossier"] == before["dossier"] - 1
    assert after["dossier_step"] < before["dossier_step"]
    assert session.scalar(select(Dossier).where(Dossier.source_id == drones)) is None
    vote = session.scalar(select(VoteEvent).where(VoteEvent.source_id == "VTANR5L17V499"))
    assert (vote.dossier_id, vote.dossier_step_id, vote.dossier_link_method) == (None, None, None)


def _fixture_paragraph_count() -> int:
    return sum(
        len(fr_assemblee_debats.parse_report(path.read_bytes()).speeches)
        for path in FIXTURES_DIR.glob("compterendu_*.xml")
    )


def test_import_loads_sittings_agenda_and_speeches(session: Session, raw_dir: Path) -> None:
    stats = fr_assemblee.import_all(session, raw_dir, offline=True)

    counts = _counts(session)
    assert counts["sitting"] == len(list(FIXTURES_DIR.glob("compterendu_*.xml")))
    assert counts["agenda_item"] > counts["sitting"]
    assert counts["speech"] == _fixture_paragraph_count() == stats.speeches


def test_import_links_votes_to_their_sitting(session: Session, raw_dir: Path) -> None:
    fr_assemblee.import_all(session, raw_dir, offline=True)

    sittings = dict(
        session.execute(
            select(VoteEvent.source_id, Sitting.source_id).outerjoin(Sitting, Sitting.id == VoteEvent.sitting_id)
        ).all()
    )
    assert sittings == {
        "VTANR5L17V499": "RUANR5L17S2025IDS28739",
        "VTANR5L17V999": "RUANR5L17S2025IDS29165",
        "VTANR5L17V9578": None,  # séance du 2 novembre 2026 : compte rendu pas encore publié
    }


def test_import_records_speaker_group_at_sitting_date(session: Session, raw_dir: Path) -> None:
    fr_assemblee.import_all(session, raw_dir, offline=True)

    groups = dict(
        session.execute(
            select(Member.source_id, PoliticalGroup.short_name)
            .join(Speech, Speech.member_id == Member.id)
            .join(PoliticalGroup, PoliticalGroup.id == Speech.group_id)
            .where(Member.source_id.in_(["PA722366", "PA720728", "PA795136"]))
            .distinct()
        ).all()
    )
    assert groups == {"PA722366": "EPR", "PA720728": "Dem", "PA795136": "LFI-NFP"}


def test_import_links_agenda_items_and_their_children_to_dossiers(session: Session, raw_dir: Path) -> None:
    fr_assemblee.import_all(session, raw_dir, offline=True)

    by_dossier = dict(
        session.execute(
            select(Dossier.source_id, func.count())
            .join(AgendaItem, AgendaItem.dossier_id == Dossier.id)
            .group_by(Dossier.source_id)
        ).all()
    )
    assert set(by_dossier) == {"DLR5L17N50636", "DLR5L16N49852", "DLR5L17N51279"}
    assert all(count > 1 for count in by_dossier.values()), "les sous-points héritent du dossier"


def test_reimport_removes_report_deleted_upstream(session: Session, raw_dir: Path) -> None:
    fr_assemblee.import_all(session, raw_dir, offline=True)

    fr_assemblee.import_all(
        session, write_archives(raw_dir, drop_reports=frozenset({"CRSANR5L17S2025O1N059"})), offline=True
    )

    assert session.scalar(select(func.count()).select_from(Sitting)) == 1
    vote = session.scalar(select(VoteEvent).where(VoteEvent.source_id == "VTANR5L17V499"))
    assert vote.sitting_id is None
    remaining = fr_assemblee_debats.parse_report((FIXTURES_DIR / "compterendu_CRSANR5L17S2025O1N130.xml").read_bytes())
    assert _counts(session)["speech"] == len(remaining.speeches)


def test_import_links_authors_to_known_members(session: Session, raw_dir: Path) -> None:
    fr_assemblee.import_all(session, raw_dir, offline=True)

    linked = session.scalar(select(func.count()).where(DocumentAuthor.member_id.is_not(None)))
    total = session.scalar(select(func.count()).select_from(DocumentAuthor))
    assert 0 < linked <= total


def test_import_resolves_po0_group_from_membership_at_vote_date(session: Session, raw_dir: Path) -> None:
    stats = fr_assemblee.import_all(session, raw_dir, offline=True)

    rows = session.execute(
        select(Member.source_id, PoliticalGroup.source_id)
        .join(IndividualVote, IndividualVote.member_id == Member.id)
        .join(VoteEvent, VoteEvent.id == IndividualVote.vote_event_id)
        .outerjoin(PoliticalGroup, PoliticalGroup.id == IndividualVote.group_id)
        .where(VoteEvent.source_id == "VTANR5L17V499")
    ).all()

    groups = dict(rows)
    assert stats.unresolved_groups == 0
    assert None not in groups.values()
    # Christophe Barthès siégeait au groupe RN le 2 décembre 2024.
    assert groups["PA793238"] == "PO845401"
    assert stats.resolved_group_refs == len(rows)
