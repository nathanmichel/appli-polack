"""Téléchargement des archives : une archive tronquée par le serveur ne doit pas casser l'import."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path
from typing import ClassVar, Self
from urllib.error import HTTPError

import pytest

from ingestion import sources

URL = "https://exemple.test/archive.zip"


def valid_zip() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("a.json", "{}")
    return buffer.getvalue()


TRUNCATED = valid_zip()[:20]


class FakeResponse(io.BytesIO):
    headers: ClassVar[dict[str, str]] = {}

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> list[bytes | Exception]:
    """Réponses successives du serveur ; les attentes entre essais sont supprimées."""
    responses: list[bytes | Exception] = []

    def fake_urlopen(*args: object, **kwargs: object) -> FakeResponse:
        response = responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return FakeResponse(response)

    monkeypatch.setattr(sources, "urlopen", fake_urlopen)
    monkeypatch.setattr(sources.time, "sleep", lambda seconds: None)
    return responses


def test_retries_when_server_sends_a_truncated_archive(server: list[bytes | Exception], tmp_path: Path) -> None:
    server.extend([TRUNCATED, valid_zip()])

    path = sources.download(URL, tmp_path / "archive.zip")

    assert zipfile.is_zipfile(path)
    assert not server


def test_keeps_previous_archive_when_every_attempt_is_truncated(server: list[bytes | Exception], tmp_path: Path) -> None:
    destination = tmp_path / "archive.zip"
    destination.write_bytes(valid_zip())
    server.extend([TRUNCATED] * sources.DOWNLOAD_ATTEMPTS)

    path = sources.download(URL, destination)

    assert zipfile.is_zipfile(path)
    assert not (tmp_path / "archive.zip.part").exists()


def test_fails_clearly_without_any_valid_archive(server: list[bytes | Exception], tmp_path: Path) -> None:
    server.extend([TRUNCATED] * sources.DOWNLOAD_ATTEMPTS)

    with pytest.raises(sources.InvalidArchiveError):
        sources.download(URL, tmp_path / "archive.zip")

    assert not (tmp_path / "archive.zip").exists()
    assert not (tmp_path / "archive.zip.part").exists()


def not_modified() -> HTTPError:
    return HTTPError(URL, 304, "Not Modified", None, None)  # type: ignore[arg-type]


def test_not_modified_keeps_a_valid_cache(server: list[bytes | Exception], tmp_path: Path) -> None:
    destination = tmp_path / "archive.zip"
    destination.write_bytes(valid_zip())
    server.append(not_modified())

    assert zipfile.is_zipfile(sources.download(URL, destination))


def test_corrupt_cache_is_downloaded_again(server: list[bytes | Exception], tmp_path: Path) -> None:
    destination = tmp_path / "archive.zip"
    destination.write_bytes(TRUNCATED)
    server.extend([not_modified(), valid_zip()])

    assert zipfile.is_zipfile(sources.download(URL, destination))


def test_network_interruption_is_retried(server: list[bytes | Exception], tmp_path: Path) -> None:
    server.extend([ConnectionResetError("coupure"), valid_zip()])

    assert zipfile.is_zipfile(sources.download(URL, tmp_path / "archive.zip"))
