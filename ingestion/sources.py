"""Outils communs aux modules d'ingestion : téléchargement avec cache et lecture des ZIP."""

from __future__ import annotations

import datetime as dt
import json
import logging
import os
import shutil
import zipfile
from collections.abc import Iterable, Iterator
from dataclasses import fields
from email.utils import formatdate, parsedate_to_datetime
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen

logger = logging.getLogger(__name__)

USER_AGENT = "appli-polack-pipeline/0.1"
DOWNLOAD_TIMEOUT_SECONDS = 300
HTTP_NOT_MODIFIED = 304


def as_list(value: Any) -> list[Any]:
    """Les JSON du portail viennent d'une conversion XML : un élément seul n'est pas mis en liste."""
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def xml_text(value: Any) -> Any:
    """Certaines valeurs sont des objets XML convertis : {"#text": "PA1008", …}."""
    return value.get("#text") if isinstance(value, dict) else value


def parse_date(value: Any) -> dt.date | None:
    """Date ISO (heure et fuseau ignorés) ; None si absente, nulle au sens XML ou mal formée."""
    text = xml_text(value)
    if not isinstance(text, str) or not text:
        return None
    try:
        return dt.date.fromisoformat(text[:10])
    except ValueError:
        logger.warning("Date illisible ignorée : %r", text)
        return None


def parse_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def record_rows(records: Iterable[Any], **extra: Any) -> list[dict[str, Any]]:
    """Convertit des dataclasses en lignes à insérer, avec des colonnes supplémentaires."""
    return [{**{f.name: getattr(r, f.name) for f in fields(r)}, **extra} for r in records]


def with_foreign_keys(row: dict[str, Any], references: dict[str, tuple[str, dict[str, int]]]) -> dict[str, Any]:
    """Remplace les identifiants source (ex. member_source_id) par les clés internes (ex. member_id)."""
    resolved = {fk: ids[row[source_key]] for source_key, (fk, ids) in references.items()}
    return {**{k: v for k, v in row.items() if k not in references}, **resolved}


def download(url: str, destination: Path, *, offline: bool = False) -> Path:
    """Télécharge `url` dans `destination`, seulement si la version distante est plus récente."""
    if offline:
        if not destination.exists():
            raise FileNotFoundError(f"Mode hors ligne : fichier absent du cache {destination}")
        logger.info("Hors ligne : utilisation du cache %s", destination.name)
        return destination

    destination.parent.mkdir(parents=True, exist_ok=True)
    request = Request(url, headers={"User-Agent": USER_AGENT})
    if destination.exists():
        request.add_header("If-Modified-Since", formatdate(destination.stat().st_mtime, usegmt=True))

    try:
        with urlopen(request, timeout=DOWNLOAD_TIMEOUT_SECONDS) as response:
            partial = destination.with_name(destination.name + ".part")
            with partial.open("wb") as output:
                shutil.copyfileobj(response, output)
            partial.replace(destination)
            last_modified = response.headers.get("Last-Modified")
    except HTTPError as error:
        if error.code == HTTP_NOT_MODIFIED:
            logger.info("Déjà à jour : %s", destination.name)
            return destination
        raise

    if last_modified:
        timestamp = parsedate_to_datetime(last_modified).timestamp()
        os.utime(destination, (timestamp, timestamp))
    logger.info("Téléchargé : %s (%.1f Mo)", destination.name, destination.stat().st_size / 1e6)
    return destination


def iter_zip_files(archive_path: Path, prefix: str, suffix: str) -> Iterator[tuple[str, bytes]]:
    """Parcourt (nom, contenu brut) des fichiers d'une archive : chemin commençant par `prefix`, finissant par `suffix`."""
    with zipfile.ZipFile(archive_path) as archive:
        for name in sorted(archive.namelist()):
            if name.startswith(prefix) and name.endswith(suffix):
                yield name, archive.read(name)


def iter_zip_json(archive_path: Path, prefix: str) -> Iterator[tuple[str, dict[str, Any]]]:
    """Parcourt les fichiers JSON d'une archive dont le chemin commence par `prefix`."""
    for name, content in iter_zip_files(archive_path, prefix, ".json"):
        yield name, json.loads(content)
