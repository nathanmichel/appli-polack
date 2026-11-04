"""Tests du parsing des comptes rendus de séance et du rattachement des points aux dossiers."""

from __future__ import annotations

import datetime as dt

import pytest

from ingestion import fr_assemblee_debats, fr_assemblee_dossiers
from ingestion.fr_assemblee_debats import ParsedReport
from models.schema import LinkMethod, SpeechKind
from tests.conftest import FIXTURES_DIR, load_fixture

DRONES_REPORT = "CRSANR5L17S2025O1N059"  # séance du scrutin 499
BANKING_REPORT = "CRSANR5L17S2025O1N130"  # séance du scrutin 999 : comptes bancaires puis TikTok
DRONES = "DLR5L17N50636"
COMPTES_BANCAIRES = "DLR5L16N49852"
TIKTOK = "DLR5L17N51279"


def _report(uid: str) -> ParsedReport:
    return fr_assemblee_debats.parse_report((FIXTURES_DIR / f"compterendu_{uid}.xml").read_bytes())


def _speech(report: ParsedReport, id_syceron: str) -> fr_assemblee_debats.SpeechRecord:
    return next(s for s in report.speeches if s.source_id.endswith(f":{id_syceron}"))


def _root_title(report: ParsedReport, item_source_id: str | None) -> str | None:
    items = {item.source_id: item for item in report.items}
    item = items.get(item_source_id or "")
    while item is not None and item.parent_source_id is not None:
        item = items[item.parent_source_id]
    return item.title if item else None


# --- Séance ------------------------------------------------------------------


def test_parse_report_reads_sitting_metadata() -> None:
    sitting = _report(DRONES_REPORT).sitting

    assert sitting.source_id == "RUANR5L17S2025IDS28739"
    assert sitting.report_source_id == DRONES_REPORT
    assert sitting.legislature == "17"
    assert sitting.date == dt.date(2024, 12, 2)
    assert (sitting.number, sitting.day_number) == (59, 2)
    assert sitting.session_label == "Session ordinaire 2024-2025"
    assert sitting.president_name == "Mme Clémence Guetté"
    assert sitting.report_status == "complet"


# --- Ordre du jour -----------------------------------------------------------


def test_parse_report_builds_agenda_tree() -> None:
    report = _report(DRONES_REPORT)

    items = {item.source_id: item for item in report.items}
    roots = [item for item in report.items if item.parent_source_id is None]
    assert all(item.parent_source_id in items for item in report.items if item.parent_source_id)
    assert {"Dépôt de motions de censure", "Ordre du jour de la prochaine séance"} <= {r.title for r in roots}
    assert any(r.title.startswith("Améliorer le traitement des maladies") for r in roots)
    assert all(item.level > items[item.parent_source_id].level for item in report.items if item.parent_source_id)


def test_speech_is_attached_to_the_agenda_item_being_discussed() -> None:
    report = _report(BANKING_REPORT)

    speech = _speech(report, "3661759")

    assert _root_title(report, speech.agenda_item_source_id) == "Lutte contre les fermetures abusives de comptes bancaires"


# --- Interventions -----------------------------------------------------------


def test_parse_speech_reads_speaker_role_text_and_video_time() -> None:
    speech = _speech(_report(DRONES_REPORT), "3583021")

    assert speech.speaker_source_id == "PA722366"
    assert speech.speaker_name == "M. Jean-Luc Fugit"
    assert speech.speaker_role == "rapporteur de la commission des affaires économiques"
    assert speech.kind == SpeechKind.SPEECH
    assert speech.presiding is False
    assert speech.text.startswith("Il me semble satisfait")
    assert speech.video_time_s == pytest.approx(959.74)


def test_parse_speech_flags_chair_and_reads_article_and_amendment() -> None:
    speech = _speech(_report(DRONES_REPORT), "3583016")

    assert speech.presiding is True
    assert (speech.article_ref, speech.amendment_ref) == ("1er", "68")


def test_parse_speech_reads_interruptions() -> None:
    speech = _speech(_report(DRONES_REPORT), "3583018")

    assert speech.kind == SpeechKind.INTERRUPTION
    assert speech.speaker_source_id == "PA795136"
    assert speech.text == "Mercredi, malgré la pente, on va pulvériser le gouvernement !"


def test_parse_speech_inside_interruption_block_is_kept() -> None:
    speech = _speech(_report(DRONES_REPORT), "3583027")

    assert speech.presiding is True
    assert speech.text.startswith("La parole est à M. Mathieu Lefèvre")


def test_parse_speech_keeps_line_breaks() -> None:
    assert "\n" in _speech(_report(BANKING_REPORT), "3661759").text


@pytest.mark.parametrize(
    ("code", "kind"),
    [
        ("PAROLE_GENERIQUE", SpeechKind.SPEECH),
        ("DISC_ARTICLES_3_1", SpeechKind.SPEECH),
        ("INTERRUPTION_1_10", SpeechKind.INTERRUPTION),
        ("SCRUT_PUB_ADT_1_5", SpeechKind.VOTE_PROCEDURE),
        ("ADOP_ADT", SpeechKind.VOTE_PROCEDURE),
        ("VOTE_ENS_PPL_S_1", SpeechKind.VOTE_PROCEDURE),
        ("SUSP_SEANCE_1_1", SpeechKind.PROCEDURE),
    ],
)
def test_speech_kind_is_derived_from_code(code: str, kind: SpeechKind) -> None:
    assert fr_assemblee_debats.speech_kind(code) == kind


# --- Rattachement point → dossier --------------------------------------------


@pytest.fixture(scope="module")
def linker() -> fr_assemblee_dossiers.DossierLinker:
    dossiers = [fr_assemblee_dossiers.parse_dossier(load_fixture(p.name)) for p in FIXTURES_DIR.glob("dossier_*.json")]
    return fr_assemblee_dossiers.DossierLinker(dossiers)


def _root(report: ParsedReport, prefix: str) -> fr_assemblee_debats.AgendaItemRecord:
    return next(i for i in report.items if i.parent_source_id is None and i.title.startswith(prefix))


def test_agenda_item_of_single_dossier_sitting_is_linked_when_title_matches(
    linker: fr_assemblee_dossiers.DossierLinker,
) -> None:
    report = _report(DRONES_REPORT)

    link = linker.link_agenda_item(report.sitting.source_id, _root(report, "Améliorer").title)

    assert link is not None
    assert (link.dossier_source_id, link.method) == (DRONES, LinkMethod.SITTING)


def test_agenda_item_unrelated_to_the_sitting_dossier_is_not_linked(
    linker: fr_assemblee_dossiers.DossierLinker,
) -> None:
    report = _report(DRONES_REPORT)

    assert linker.link_agenda_item(report.sitting.source_id, "Dépôt de motions de censure") is None


def test_agenda_items_of_a_two_dossier_sitting_are_told_apart(linker: fr_assemblee_dossiers.DossierLinker) -> None:
    report = _report(BANKING_REPORT)

    banking = linker.link_agenda_item(report.sitting.source_id, _root(report, "Lutte contre").title)
    tiktok = linker.link_agenda_item(report.sitting.source_id, _root(report, "Effets psychologiques").title)

    assert banking is not None and tiktok is not None
    assert (banking.dossier_source_id, banking.method) == (COMPTES_BANCAIRES, LinkMethod.SITTING_TITLE)
    assert (tiktok.dossier_source_id, tiktok.method) == (TIKTOK, LinkMethod.SITTING_TITLE)


def test_dossier_cited_by_the_sitting_votes_becomes_a_candidate() -> None:
    # Certaines séances ne figurent pas dans les étapes du dossier, mais leurs scrutins le citent.
    dossiers = [fr_assemblee_dossiers.parse_dossier(load_fixture(p.name)) for p in FIXTURES_DIR.glob("dossier_*.json")]
    linker = fr_assemblee_dossiers.DossierLinker(dossiers)
    title = "Améliorer le traitement des maladies affectant les cultures végétales à l’aide d’aéronefs télépilotés"
    assert linker.link_agenda_item("SEANCE-SANS-ETAPE", title) is None

    linker.add_sitting_dossiers({"SEANCE-SANS-ETAPE": {DRONES}})

    link = linker.link_agenda_item("SEANCE-SANS-ETAPE", title)
    assert link is not None
    assert (link.dossier_source_id, link.step_source_id, link.method) == (DRONES, None, LinkMethod.SITTING)


def test_procedural_agenda_items_are_never_linked(linker: fr_assemblee_dossiers.DossierLinker) -> None:
    report = _report(DRONES_REPORT)
    procedural = fr_assemblee_debats.AgendaItemRecord(
        source_id="X:1:1",
        parent_source_id=None,
        position=1,
        level=1,
        code="TITRE_TEXTE_DISCUSSION",
        title="Nomination d'un rapporteur sur le traitement des maladies affectant les cultures végétales",
    )
    synthetic = fr_assemblee_debats.ParsedReport(sitting=report.sitting, items=(procedural,), speeches=())

    assert fr_assemblee_debats._item_links(synthetic, linker) == {"X:1:1": None}


def test_dossiers_cited_by_votes_do_not_change_vote_linking() -> None:
    # Le scrutin 499 (séance « drones » seule) reste rattaché par la séance, même si un autre
    # dossier est cité dans cette séance : les candidats ajoutés ne servent qu'à l'ordre du jour.
    from ingestion import fr_assemblee

    dossiers = [fr_assemblee_dossiers.parse_dossier(load_fixture(p.name)) for p in FIXTURES_DIR.glob("dossier_*.json")]
    linker = fr_assemblee_dossiers.DossierLinker(dossiers)
    vote = fr_assemblee.parse_vote_event(load_fixture("scrutin_VTANR5L17V499.json"))
    before = linker.link(vote)

    linker.add_sitting_dossiers({vote.sitting_ref: {TIKTOK}})

    assert linker.link(vote) == before
    assert before is not None and (before.dossier_source_id, before.method) == (DRONES, LinkMethod.SITTING)
