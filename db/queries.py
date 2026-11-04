"""Requêtes de lecture partagées par le rapport de vérification et l'API."""

from __future__ import annotations

import datetime as dt

from sqlalchemy import select
from sqlalchemy.orm import Session

from models.schema import DossierStep


def root_steps_with_start_date(session: Session, dossier_id: int) -> list[tuple[str | None, str, dt.date | None]]:
    """Étapes racines du parcours d'un dossier (libellé, code, date de début), dans l'ordre.

    La source ne date que les sous-étapes (dépôt, commission, séance…), pas les lectures :
    une étape racine est datée par la première date de sa branche.
    """
    steps = session.execute(
        select(DossierStep.id, DossierStep.parent_id, DossierStep.label, DossierStep.code, DossierStep.date)
        .where(DossierStep.dossier_id == dossier_id)
        .order_by(DossierStep.id)
    ).all()
    parent = {step.id: step.parent_id for step in steps}

    def root_of(step_id: int) -> int:
        while parent[step_id] is not None:
            step_id = parent[step_id]
        return step_id

    start: dict[int, dt.date] = {}
    for step in steps:
        if step.date is not None:
            root = root_of(step.id)
            start[root] = min(start.get(root, step.date), step.date)
    roots = [step for step in steps if step.parent_id is None]
    return sorted(
        ((step.label, step.code, start.get(step.id)) for step in roots),
        key=lambda item: (item[2] is None, str(item[2])),
    )
