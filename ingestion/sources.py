"""Outils communs aux modules d'ingestion : téléchargement avec cache et lecture des ZIP."""

from __future__ import annotations

import datetime as dt
import http.client
import json
import logging
import os
import shutil
import time
import zipfile
from collections.abc import Iterable, Iterator
from dataclasses import fields
from email.utils import formatdate, parsedate_to_datetime
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

logger = logging.getLogger(__name__)

USER_AGENT = "appli-polack-pipeline/0.1"
DOWNLOAD_TIMEOUT_SECONDS = 300
HTTP_NOT_MODIFIED = 304
HTTP_SERVER_ERROR = 500
# Le portail régénère ses archives en soirée : on peut alors recevoir un ZIP tronqué.
# On réessaie après une attente, le temps que la nouvelle version soit complète.
DOWNLOAD_ATTEMPTS = 3
RETRY_DELAY_SECONDS = 120


class InvalidArchiveError(RuntimeError):
    """Le serveur n'a renvoyé qu'une archive incomplète et aucune version valide n'est en cache."""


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
    """Télécharge `url` dans `destination`, seulement si la version distante est plus récente.

    Une archive ZIP reçue incomplète est retéléchargée ; si elle l'est encore au dernier essai,
    on garde la version précédente du cache (ou on lève InvalidArchiveError s'il n'y en a pas).
    """
    if offline:
        if not destination.exists():
            raise FileNotFoundError(f"Mode hors ligne : fichier absent du cache {destination}")
        logger.info("Hors ligne : utilisation du cache %s", destination.name)
        return destination

    destination.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(1, DOWNLOAD_ATTEMPTS + 1):
        if _fetch(url, destination):
            return destination
        if attempt < DOWNLOAD_ATTEMPTS:
            logger.warning(
                "Archive incomplète reçue pour %s (essai %d/%d) ; nouvel essai dans %d s",
                destination.name, attempt, DOWNLOAD_ATTEMPTS, RETRY_DELAY_SECONDS,
            )
            time.sleep(RETRY_DELAY_SECONDS)

    if destination.exists() and zipfile.is_zipfile(destination):
        logger.warning("Archive toujours incomplète : on garde la version précédente de %s", destination.name)
        return destination
    raise InvalidArchiveError(f"Archive incomplète après {DOWNLOAD_ATTEMPTS} essais : {url}")


def _fetch(url: str, destination: Path) -> bool:
    """Un essai de téléchargement. Renvoie False si l'essai est à refaire (archive incomplète,
    coupure réseau, erreur du serveur) ; le fichier en cache n'est alors jamais remplacé."""
    request = Request(url, headers={"User-Agent": USER_AGENT})
    if destination.exists():
        request.add_header("If-Modified-Since", formatdate(destination.stat().st_mtime, usegmt=True))

    partial = destination.with_name(destination.name + ".part")
    try:
        with urlopen(request, timeout=DOWNLOAD_TIMEOUT_SECONDS) as response:
            with partial.open("wb") as output:
                shutil.copyfileobj(response, output)
            last_modified = response.headers.get("Last-Modified")
        if _is_zip(destination) and not zipfile.is_zipfile(partial):
            return False
        partial.replace(destination)
    except HTTPError as error:
        if error.code == HTTP_NOT_MODIFIED:
            return _cached_copy_is_usable(destination)
        if error.code >= HTTP_SERVER_ERROR:
            logger.warning("Erreur %d du serveur pour %s", error.code, destination.name)
            return False
        raise
    except (URLError, OSError, http.client.HTTPException) as error:
        logger.warning("Téléchargement interrompu pour %s : %s", destination.name, error)
        return False
    finally:
        partial.unlink(missing_ok=True)

    if last_modified:
        timestamp = parsedate_to_datetime(last_modified).timestamp()
        os.utime(destination, (timestamp, timestamp))
    logger.info("Téléchargé : %s (%.1f Mo)", destination.name, destination.stat().st_size / 1e6)
    return True


def _is_zip(path: Path) -> bool:
    return path.suffix == ".zip"


def _cached_copy_is_usable(destination: Path) -> bool:
    """Réponse « pas modifié » : on garde le cache, sauf s'il est lui-même abîmé (on le supprime
    alors, pour que l'essai suivant retélécharge l'archive en entier)."""
    if _is_zip(destination) and not zipfile.is_zipfile(destination):
        logger.warning("Cache abîmé, nouveau téléchargement : %s", destination.name)
        destination.unlink()
        return False
    logger.info("Déjà à jour : %s", destination.name)
    return True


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
