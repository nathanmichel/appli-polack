"""Tests de l'API de l'application Polack, sur une base remplie avec les extraits réels."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from api.db import get_session
from api.main import create_app
from db.session import get_engine, init_db
from ingestion import fr_assemblee
from tests.conftest import write_archives

POSITIONS = {"pour", "contre", "abstention", "non-votant"}


@pytest.fixture(scope="module")
def client(tmp_path_factory: pytest.TempPathFactory) -> Iterator[TestClient]:
    directory = tmp_path_factory.mktemp("api")
    # Fichier SQLite (et non base en mémoire) : l'API sert les requêtes depuis d'autres fils.
    engine = get_engine(f"sqlite:///{directory / 'api.db'}")
    init_db(engine)
    with Session(engine) as session:
        fr_assemblee.import_all(session, write_archives(directory), offline=True)
    factory = sessionmaker(engine)

    def session_override() -> Iterator[Session]:
        with factory() as session:
            yield session

    app = create_app()
    app.dependency_overrides[get_session] = session_override
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    engine.dispose()


def test_health_reports_last_vote_date(client: TestClient) -> None:
    body = client.get("/sante").json()

    assert body["statut"] == "ok"
    assert body["dernier_scrutin"] == "2026-11-02"


def test_member_profile(client: TestClient) -> None:
    body = client.get("/deputes/PA1008").json()

    assert (body["prenom"], body["nom"]) == ("Alain", "David")
    assert body["groupe"]["sigle"] == "SOC"
    assert body["groupe"]["couleur"].startswith("#")
    assert body["circonscription"].startswith("Gironde")
    assert body["en_fonction"] is True
    assert body["lien_source"].endswith("/PA1008")


def test_unknown_member_is_a_404_in_french(client: TestClient) -> None:
    response = client.get("/deputes/PA0")

    assert response.status_code == 404
    assert response.json()["detail"] == "Député introuvable"


def test_member_votes_list_positions_in_plain_french(client: TestClient) -> None:
    body = client.get("/deputes/PA793238/votes", params={"importants": False}).json()

    assert body["total"] >= 1
    vote = body["elements"][0]
    assert vote["position"] in POSITIONS
    assert vote["scrutin"]["id"].startswith("VTANR5L17V")


def test_member_speeches(client: TestClient) -> None:
    body = client.get("/deputes/PA722366/interventions").json()

    assert body["total"] >= 1
    speech = body["elements"][0]
    assert speech["extrait"]
    assert speech["date"]


def test_vote_detail_with_group_breakdown_and_nominal_votes(client: TestClient) -> None:
    body = client.get("/scrutins/VTANR5L17V999").json()

    assert body["resultat"] == "rejeté"
    assert body["nature"] == "amendement"
    assert body["decompte"] == {"pour": 15, "contre": 31, "abstention": 1, "non_votant": 1}
    assert body["dossier"]["id"] == "DLR5L16N49852"
    assert "RN" in {g["sigle"] for g in body["groupes"]}
    nominal = [v for g in body["groupes"] for v in g["deputes"]]
    assert nominal and all(v["position"] in POSITIONS for v in nominal)


def test_dossier_detail_with_path(client: TestClient) -> None:
    body = client.get("/dossiers/DLR5L17N50636").json()

    assert body["titre"].startswith("Améliorer le traitement des maladies")
    assert body["procedure"] == "Proposition de loi ordinaire"
    assert body["parcours"] and body["parcours"][0]["date"]
    assert body["parcours"][0]["code"] == "AN1"
    assert body["nombre_scrutins"] >= 1
    assert body["lien_source"].startswith("https://www.assemblee-nationale.fr/dyn/17/dossiers/")


def test_search_finds_members_and_dossiers(client: TestClient) -> None:
    body = client.get("/recherche", params={"q": "david"}).json()

    assert "PA1008" in {d["id"] for d in body["deputes"]}
    assert client.get("/recherche", params={"q": "tiktok"}).json()["dossiers"]


def test_search_requires_two_characters(client: TestClient) -> None:
    assert client.get("/recherche", params={"q": "a"}).status_code == 422


def test_groups_list_current_groups_with_members(client: TestClient) -> None:
    groups = {g["sigle"]: g for g in client.get("/groupes").json()}

    assert groups["SOC"]["nombre_deputes"] >= 1
    assert "AD" not in groups  # groupe dissous en septembre 2024


def test_group_detail_lists_members(client: TestClient) -> None:
    body = client.get("/groupes/PO845419").json()

    assert body["sigle"] == "SOC"
    assert "PA1008" in {d["id"] for d in body["deputes"]}


def test_home_returns_sections(client: TestClient) -> None:
    body = client.get("/accueil").json()

    assert set(body) == {"derniers_votes_importants", "lois_promulguees"}


def test_pagination_limits_results(client: TestClient) -> None:
    body = client.get("/scrutins", params={"importants": False, "limite": 1}).json()

    assert body["total"] == 3
    assert len(body["elements"]) == 1


def test_api_is_read_only(client: TestClient) -> None:
    assert client.post("/deputes/PA1008").status_code == 405


def test_app_builds_without_database() -> None:
    assert create_app().title == "API Polack"
