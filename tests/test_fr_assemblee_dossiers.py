"""Tests du parsing des dossiers législatifs et du rattachement des scrutins à leur dossier."""

from __future__ import annotations

import copy
import datetime as dt

import pytest

from ingestion import fr_assemblee, fr_assemblee_dossiers
from ingestion.fr_assemblee_dossiers import DossierLinker
from models.schema import LinkMethod, SubjectKind
from tests.conftest import FIXTURES_DIR, load_fixture

DRONES = "DLR5L17N50636"  # PPL drones agricoles : seul dossier de la séance du scrutin 499
COMPTES_BANCAIRES = "DLR5L16N49852"  # PPL ouverte sous la 16e législature, scrutin 999
TIKTOK = "DLR5L17N51279"  # débattu dans la même séance que le scrutin 999
PLF_2027 = "DLR5L17N54629"  # projet de loi de finances, scrutin 9578 (lien explicite)


def _dossier(uid: str) -> fr_assemblee_dossiers.ParsedDossier:
    return fr_assemblee_dossiers.parse_dossier(load_fixture(f"dossier_{uid}.json"))


@pytest.fixture(scope="module")
def linker() -> DossierLinker:
    return DossierLinker([_dossier(p.name[8:-5]) for p in FIXTURES_DIR.glob("dossier_*.json")])


def _vote(uid: str) -> fr_assemblee.ParsedVoteEvent:
    return fr_assemblee.parse_vote_event(load_fixture(f"scrutin_{uid}.json"))


# --- Dossiers ----------------------------------------------------------------


def test_parse_dossier_reads_title_procedure_and_path() -> None:
    record = _dossier(DRONES).dossier

    assert record.source_id == DRONES
    assert record.legislature == "17"
    assert record.title.startswith("Améliorer le traitement des maladies")
    assert record.procedure == "Proposition de loi ordinaire"
    assert record.url_path


def test_parse_dossier_flattens_step_tree_with_parent_links() -> None:
    steps = _dossier(DRONES).steps

    by_id = {step.source_id: step for step in steps}
    roots = [step for step in steps if step.parent_source_id is None]
    assert roots, "au moins une étape racine (ex. 1re lecture)"
    assert all(step.parent_source_id in by_id for step in steps if step.parent_source_id)
    assert "AN1-DEPOT" in {step.code for step in steps}


def test_parse_dossier_reads_step_dates_and_last_step() -> None:
    parsed = _dossier(DRONES)

    dates = [step.date for step in parsed.steps if step.date]
    assert all(isinstance(d, dt.date) for d in dates)
    assert parsed.dossier.last_step_date == max(dates)
    assert parsed.dossier.last_step_code


def test_parse_dossier_links_deposit_step_to_its_text() -> None:
    deposit = next(step for step in _dossier(DRONES).steps if step.code == "AN1-DEPOT")

    assert deposit.document_source_id is not None
    assert deposit.document_source_id.startswith("PION")


# --- Documents ---------------------------------------------------------------


def _deposited_text_doc() -> dict:
    deposit = next(step for step in _dossier(DRONES).steps if step.code == "AN1-DEPOT")
    return load_fixture(f"document_{deposit.document_source_id}.json")


def test_parse_document_reads_metadata() -> None:
    record = fr_assemblee_dossiers.parse_document(_deposited_text_doc()).document

    assert record.dossier_source_id == DRONES
    assert record.type == "Proposition de loi"
    assert record.title
    assert isinstance(record.deposit_date, dt.date)


def test_parse_document_reads_authors_and_cosignatories() -> None:
    authors = fr_assemblee_dossiers.parse_document(_deposited_text_doc()).authors

    roles = {author.role for author in authors}
    assert "auteur" in roles
    assert "cosignataire" in roles
    assert all(author.actor_source_id.startswith("PA") for author in authors)


def test_parse_document_skips_withdrawn_cosignatures() -> None:
    doc = copy.deepcopy(_deposited_text_doc())
    cosignatories = doc["document"]["coSignataires"]["coSignataire"]
    withdrawn = cosignatories[0]["acteur"]["acteurRef"]
    cosignatories[0]["dateRetraitCosignature"] = "2025-01-01+01:00"

    authors = fr_assemblee_dossiers.parse_document(doc).authors

    assert (withdrawn, "cosignataire") not in {(a.actor_source_id, a.role) for a in authors}


# --- Nature du scrutin -------------------------------------------------------


@pytest.mark.parametrize(
    ("title", "kind"),
    [
        ("le sous-amendement n° 84 de Mme Batho à l'amendement n° 45", SubjectKind.AMENDMENT),
        ("l'amendement n° 39 de M. Mattei à l'article 2", SubjectKind.AMENDMENT),
        ("l'amendement de suppression n° 12 de M. X", SubjectKind.AMENDMENT),
        ("l'article premier de la proposition de loi", SubjectKind.ARTICLE),
        ("l'ensemble du projet de loi de financement de la sécurité sociale", SubjectKind.WHOLE),
        ("la motion de censure déposée en application de l'article 49", SubjectKind.MOTION),
        ("la déclaration du Gouvernement suivie d'un débat", SubjectKind.OTHER),
    ],
)
def test_subject_kind_is_derived_from_title(title: str, kind: SubjectKind) -> None:
    assert fr_assemblee.subject_kind(title) == kind


# --- Rattachement scrutin → dossier ------------------------------------------


def test_link_uses_explicit_reference_first(linker: DossierLinker) -> None:
    link = linker.link(_vote("VTANR5L17V9578"))

    assert link is not None
    assert (link.dossier_source_id, link.method) == (PLF_2027, LinkMethod.SOURCE)


def test_link_uses_sitting_when_a_single_dossier_was_debated(linker: DossierLinker) -> None:
    link = linker.link(_vote("VTANR5L17V499"))

    assert link is not None
    assert (link.dossier_source_id, link.method) == (DRONES, LinkMethod.SITTING)
    assert link.step_source_id is not None


def _with_title(parsed: fr_assemblee.ParsedVoteEvent, title: str) -> fr_assemblee.ParsedVoteEvent:
    event = fr_assemblee.VoteEventRecord(**{**parsed.event.__dict__, "title": title})
    return fr_assemblee.ParsedVoteEvent(event=event, votes=(), sitting_ref=parsed.sitting_ref, dossier_ref=None)


def test_link_breaks_ties_between_dossiers_of_a_sitting_with_rare_title_words(linker: DossierLinker) -> None:
    # Cas réel : comptes bancaires et TikTok débattus dans la même séance ; l'intitulé
    # du scrutin 999 (« …fermetures abusives de comptes bancaires… ») tranche.
    assert linker.dossiers_debated_in(_vote("VTANR5L17V999").sitting_ref) == {COMPTES_BANCAIRES, TIKTOK}

    link = linker.link(_vote("VTANR5L17V999"))

    assert link is not None
    assert (link.dossier_source_id, link.method) == (COMPTES_BANCAIRES, LinkMethod.SITTING_TITLE)


@pytest.mark.parametrize(
    ("title", "designation"),
    [
        (
            "l'amendement n° 2657 du Gouvernement à l'article 6 de la proposition de loi relative au droit à "
            "l'aide à mourir (première lecture).",
            "proposition de loi relative au droit à l'aide à mourir (première lecture).",
        ),
        ("l'ensemble du projet de loi de finances pour 2027", "projet de loi de finances pour 2027"),
        ("la motion de censure déposée par M. X", "la motion de censure déposée par M. X"),
    ],
)
def test_text_designation_drops_author_and_amendment_number(title: str, designation: str) -> None:
    # Sans cela, « du Gouvernement » (auteur de l'amendement) faisait gagner un dossier
    # « … convention … entre le Gouvernement … » contre le dossier « Fin de vie ».
    assert fr_assemblee_dossiers.text_designation(title) == designation


def test_link_gives_up_when_title_does_not_discriminate(linker: DossierLinker) -> None:
    assert linker.link(_with_title(_vote("VTANR5L17V999"), "la motion de procédure")) is None
