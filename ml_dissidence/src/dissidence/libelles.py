"""Informations tirées du texte publié : groupe(s) demandeur(s) du scrutin et auteur de l'amendement.

Ce sont des caractéristiques du scrutin connues AVANT le vote (qui a demandé le scrutin public,
qui a déposé l'amendement) : elles ne posent pas de problème de fuite.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from dissidence.themes import normaliser

# --- Demandeur du scrutin ------------------------------------------------------

_GROUPE_DEMANDEUR = re.compile(r'groupe\s+"([^"]+)"', re.IGNORECASE)


@dataclass(frozen=True)
class Demandeur:
    categorie: str  # groupe, presidence_seance, conference_presidents, gouvernement, commission, autre, inconnu
    groupes: tuple[str, ...]  # sigles des groupes demandeurs


def analyser_demandeur(texte: str | None, sigle_par_nom: dict[str, str]) -> Demandeur:
    """« Président du groupe "Les Démocrates"\\rPrésidente du groupe "…" » → catégorie et sigles.

    `sigle_par_nom` associe le nom complet normalisé d'un groupe à son sigle.
    """
    if not isinstance(texte, str) or not texte:  # absent : None, ou NaN quand il vient de pandas
        return Demandeur("inconnu", ())
    groupes = tuple(
        dict.fromkeys(sigle_par_nom.get(normaliser(nom), nom) for nom in _GROUPE_DEMANDEUR.findall(texte))
    )
    bas = normaliser(texte)
    if groupes:
        categorie = "groupe"
    elif "seance" in bas:
        categorie = "presidence_seance"
    elif "conference des presidents" in bas:
        categorie = "conference_presidents"
    elif "gouvernement" in bas:
        categorie = "gouvernement"
    elif "commission" in bas:
        categorie = "commission"
    else:
        categorie = "autre"
    return Demandeur(categorie, groupes)


# --- Auteur de l'amendement ----------------------------------------------------------

# « l'amendement [de suppression] n° 1762 [(rect.)] de M. Le Coq et l'amendement identique… »
_AUTEUR = re.compile(
    # (le libellé est normalisé avant la recherche : « n° 12 » devient « n 12 », sans accents)
    r"amendements?\s+(?:de suppression\s+|identiques?\s+)?n\s*\d[\w-]*\s*(?:\([^)]*\)\s*)?"
    r"(?:(?P<gouvernement>du gouvernement)|(?P<commission>de la commission)"
    r"|de (?P<civilite>m\.|mme|mm\.)\s*(?P<nom>.+?)(?=\s+et\s|\s+a\s+l'|\s+a\s+la\s|\s+aux?\s|\s+apres\s|\s+avant\s"
    r"|\s+sur\s|\s+tendant|\s+portant|\s*,|\s*\(|\s+du\s+projet|\s+de\s+la\s+proposition|$))",
)


@dataclass(frozen=True)
class Auteur:
    categorie: str  # gouvernement, commission, depute, inconnu, sans_objet
    civilite: str | None = None  # « M. » ou « Mme » quand l'auteur est un député
    nom: str | None = None  # tel qu'écrit dans le libellé, normalisé (ex. « le coq », « jean-philippe tanguy »)


def analyser_auteur(titre: str, type_scrutin: str) -> Auteur:
    if type_scrutin != "amendement" or not isinstance(titre, str):
        return Auteur("sans_objet")
    trouve = _AUTEUR.search(normaliser(titre))
    if trouve is None:
        return Auteur("inconnu")
    if trouve.group("gouvernement"):
        return Auteur("gouvernement")
    if trouve.group("commission"):
        return Auteur("commission")
    civilite = "Mme" if trouve.group("civilite") == "mme" else "M."
    return Auteur("depute", civilite, trouve.group("nom").strip())


class AnnuaireDeputes:
    """Retrouve un député à partir du nom écrit dans un libellé (« Le Coq » ou « Jean-Philippe Tanguy »).

    Un nom ambigu (plusieurs députés possibles, même après filtrage par la civilité) n'est pas
    attribué : on préfère « inconnu » à une erreur.
    """

    def __init__(self, deputes: list[tuple[int, str | None, str, str]]) -> None:
        # (depute_id, civilité, prénom, nom)
        self._index: dict[str, list[tuple[int, str | None]]] = {}
        for depute_id, civilite, prenom, nom in deputes:
            for cle in {normaliser(nom), normaliser(f"{prenom} {nom}")}:
                self._index.setdefault(cle, []).append((depute_id, civilite))

    def trouver(self, nom: str | None, civilite: str | None) -> int | None:
        if not nom:
            return None
        candidats = self._index.get(nom, [])
        if len(candidats) > 1 and civilite:
            candidats = [c for c in candidats if c[1] == civilite]
        identifiants = {c[0] for c in candidats}
        return identifiants.pop() if len(identifiants) == 1 else None
