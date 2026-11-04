"""Tests de la vérification du format de DATABASE_URL (workflow de mise à jour)."""

from __future__ import annotations

from scripts.check_database_url import problems

GOOD = "postgresql+psycopg://appli:secret@postgresql-x.database.cloud.ovh.net:20184/appli_polack?sslmode=require"


def test_valid_url_has_no_problem() -> None:
    assert problems(GOOD) == []


def test_at_sign_in_password_is_detected() -> None:
    bad = "postgresql+psycopg://appli:se@cret@postgresql-x.database.cloud.ovh.net:20184/appli_polack"

    assert any("@" in problem for problem in problems(bad))


def test_encoded_at_sign_is_accepted() -> None:
    assert problems(GOOD.replace("secret", "se%40cret")) == []


def test_missing_port_database_and_driver_are_reported() -> None:
    found = problems("postgres://appli:secret@hote")

    assert len(found) == 3


def test_empty_url_is_reported() -> None:
    assert problems("") != []
