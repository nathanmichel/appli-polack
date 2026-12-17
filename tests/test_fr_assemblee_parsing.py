"""Tests du parsing des fichiers JSON de l'Assemblée nationale."""

from __future__ import annotations

import copy
import datetime as dt

from ingestion import fr_assemblee
from models.schema import VotePosition
from tests.conftest import load_fixture

LEGISLATURE = "17"


def _scrutin_with_groups(groups: list[dict]) -> dict:
    doc = copy.deepcopy(load_fixture("scrutin_VTANR5L17V999.json"))
    doc["scrutin"]["ventilationVotes"]["organe"]["groupes"]["groupe"] = groups
    return doc


def _voter(acteur_ref: str, delegation: str = "false") -> dict:
    return {"acteurRef": acteur_ref, "mandatRef": "PM1", "parDelegation": delegation, "numPlace": "1"}


# --- Députés -----------------------------------------------------------------


def test_parse_actor_reads_identity() -> None:
    parsed = fr_assemblee.parse_actor(load_fixture("acteur_PA1008.json"), LEGISLATURE)

    assert parsed is not None
    assert parsed.member.source_id == "PA1008"
    assert parsed.member.civility == "M."
    assert parsed.member.first_name == "Alain"
    assert parsed.member.last_name == "David"
    assert parsed.member.birth_date == dt.date(1949, 6, 2)


def test_parse_actor_reads_assembly_mandate_with_constituency() -> None:
    parsed = fr_assemblee.parse_actor(load_fixture("acteur_PA1008.json"), LEGISLATURE)

    assert parsed is not None
    (mandate,) = parsed.mandates
    assert mandate.source_id == "PM842621"
    assert mandate.start_date == dt.date(2024, 7, 7)
    assert mandate.end_date is None
    assert mandate.constituency == "Gironde (33) – circonscription 4"


def test_parse_actor_reads_group_memberships_with_dates() -> None:
    parsed = fr_assemblee.parse_actor(load_fixture("acteur_PA1008.json"), LEGISLATURE)

    assert parsed is not None
    by_group = {m.group_source_id: m for m in parsed.memberships}
    assert set(by_group) == {"PO845419", "PO840056"}
    assert by_group["PO845419"].start_date == dt.date(2024, 7, 19)
    assert by_group["PO845419"].end_date is None
    assert by_group["PO845419"].role == "Membre"
    assert by_group["PO840056"].end_date == dt.date(2024, 7, 18)


def test_parse_actor_reads_end_of_mandate_reason() -> None:
    parsed = fr_assemblee.parse_actor(load_fixture("acteur_PA793238.json"), LEGISLATURE)

    assert parsed is not None
    (mandate,) = parsed.mandates
    assert mandate.end_date == dt.date(2026, 4, 20)
    assert mandate.end_reason


def test_parse_actor_ignores_people_without_mandate_in_legislature() -> None:
    assert fr_assemblee.parse_actor(load_fixture("acteur_PA1008.json"), "12") is None


# --- Groupes et législature --------------------------------------------------


def test_parse_group_reads_names_and_color() -> None:
    group = fr_assemblee.parse_group(load_fixture("organe_PO845419.json"), LEGISLATURE)

    assert group is not None
    assert group.source_id == "PO845419"
    assert group.short_name == "SOC"
    assert group.name.startswith("Socialistes")
    assert group.color is not None and group.color.startswith("#")
    assert group.start_date == dt.date(2024, 7, 18)


def test_parse_group_ignores_other_organ_types() -> None:
    assert fr_assemblee.parse_group(load_fixture("organe_PO839429.json"), LEGISLATURE) is None
    assert fr_assemblee.parse_group(load_fixture("organe_PO838901.json"), LEGISLATURE) is None


def test_parse_legislature_reads_assembly_organ() -> None:
    legislature = fr_assemblee.parse_legislature(load_fixture("organe_PO838901.json"), LEGISLATURE)

    assert legislature is not None
    assert legislature.source_id == "17"
    assert legislature.number == 17
    assert legislature.start_date is not None


# --- Scrutins ----------------------------------------------------------------


def test_parse_vote_event_reads_metadata_and_official_counts() -> None:
    parsed = fr_assemblee.parse_vote_event(load_fixture("scrutin_VTANR5L17V999.json"))
    event = parsed.event

    assert event.source_id == "VTANR5L17V999"
    assert event.number == 999
    assert event.date == dt.date(2025, 3, 13)
    assert event.vote_type == "scrutin public ordinaire"
    assert event.result == "rejeté"
    assert "amendement n° 39" in event.title
    assert (event.voters, event.expressed, event.required_majority) == (47, 46, 24)
    assert (event.count_for, event.count_against, event.count_abstention, event.count_not_voting) == (
        15,
        31,
        1,
        1,
    )


def test_parse_vote_event_maps_each_list_to_a_position() -> None:
    doc = _scrutin_with_groups(
        [
            {
                "organeRef": "PO845419",
                "vote": {
                    "decompteNominatif": {
                        "pours": {"votant": [_voter("PA1")]},
                        "contres": {"votant": [_voter("PA2")]},
                        "abstentions": {"votant": [_voter("PA3")]},
                        "nonVotants": {"votant": [_voter("PA4")]},
                    }
                },
            }
        ]
    )

    votes = {v.member_source_id: v.position for v in fr_assemblee.parse_vote_event(doc).votes}

    assert votes == {
        "PA1": VotePosition.FOR,
        "PA2": VotePosition.AGAINST,
        "PA3": VotePosition.ABSTENTION,
        "PA4": VotePosition.NOT_VOTING,
    }


def test_parse_vote_event_accepts_single_voter_given_as_object() -> None:
    doc = _scrutin_with_groups(
        [
            {
                "organeRef": "PO845419",
                "vote": {"decompteNominatif": {"pours": {"votant": _voter("PA1")}, "contres": None}},
            }
        ]
    )

    (vote,) = fr_assemblee.parse_vote_event(doc).votes

    assert vote.member_source_id == "PA1"
    assert vote.group_source_id == "PO845419"


def test_parse_vote_event_keeps_delegation_flag() -> None:
    doc = _scrutin_with_groups(
        [
            {
                "organeRef": "PO845419",
                "vote": {"decompteNominatif": {"pours": {"votant": [_voter("PA1", "true"), _voter("PA2")]}}},
            }
        ]
    )

    delegations = {v.member_source_id: v.by_delegation for v in fr_assemblee.parse_vote_event(doc).votes}

    assert delegations == {"PA1": True, "PA2": False}


def test_parse_vote_event_keeps_unknown_group_reference_as_published() -> None:
    parsed = fr_assemblee.parse_vote_event(load_fixture("scrutin_VTANR5L17V499.json"))

    assert parsed.votes
    assert {v.group_source_id for v in parsed.votes} == {"PO0"}


def test_parse_vote_event_reads_requester() -> None:
    parsed = fr_assemblee.parse_vote_event(load_fixture("scrutin_VTANR5L17V999.json"))

    assert parsed.event.requester == 'Président du groupe "Les Démocrates"'


def test_parse_vote_event_reads_declared_corrections() -> None:
    """Mises au point : un député déclare après coup qu'il voulait voter autrement."""
    doc = _scrutin_with_groups(
        [
            {
                "organeRef": "PO845419",
                "vote": {
                    "decompteNominatif": {
                        "pours": {"votant": [_voter("PA2"), _voter("PA3")]},
                        "contres": {"votant": [_voter("PA1"), _voter("PA4")]},
                    }
                },
            }
        ]
    )
    doc["scrutin"]["miseAuPoint"] = {
        "pours": {"votant": _voter("PA1")},
        "abstentions": [None, {"votant": [_voter("PA2")]}],
        "nonVotants": None,
        "dysfonctionnement": {"contre": {"votant": _voter("PA3")}, "pour": None},
    }

    intended = {v.member_source_id: v.intended_position for v in fr_assemblee.parse_vote_event(doc).votes}

    assert intended == {
        "PA1": VotePosition.FOR,
        "PA2": VotePosition.ABSTENTION,
        "PA3": VotePosition.AGAINST,
        "PA4": None,
    }
