"""Session de base de données de l'API (dépendance FastAPI).

L'URL vient de API_DATABASE_URL (utilisateur en lecture seule, recommandé en production),
sinon de DATABASE_URL, sinon de la base SQLite locale du pipeline.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from db.session import get_engine


@lru_cache(maxsize=1)
def _session_factory() -> sessionmaker[Session]:
    engine: Engine = get_engine(os.environ.get("API_DATABASE_URL") or None)
    return sessionmaker(engine)


def get_session() -> Iterator[Session]:
    with _session_factory()() as session:
        yield session
