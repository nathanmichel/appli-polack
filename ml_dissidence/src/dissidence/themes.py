"""Thème d'un scrutin, par règles de mots-clés sur le titre du texte examiné.

Choix : des règles plutôt qu'un clustering, parce qu'elles sont lisibles, stables d'une
exécution à l'autre et faciles à défendre à l'oral. On cherche les mots-clés dans le titre
du dossier législatif (rattaché à 99 % des scrutins) et, à défaut, dans le libellé du scrutin.

Les règles sont testées DANS L'ORDRE : la première qui correspond l'emporte. L'ordre compte,
par exemple « projet de loi de financement de la sécurité sociale » doit être classé en
« budget » avant que le mot « santé » ou « sociale » ne l'envoie ailleurs.
"""

from __future__ import annotations

import re
import unicodedata

AUTRE = "autre"

# (thème, mots-clés) — expressions régulières appliquées au titre en minuscules et sans accents.
REGLES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("budget", (r"lois? de finances", r"loi speciale", r"financement de la securite sociale", r"fin de gestion", r"programmation des finances",
                r"approbation des comptes", r"reglement du budget", r"\bimpots?\b", r"fiscal", r"\btaxe", r"budget")),
    ("institutions", (r"constitution", r"reglement de l'assemblee", r"motion de censure", r"election", r"electoral",
                      r"mandat", r"elus? locaux|elu local", r"vie publique", r"parlement", r"referendum", r"\bscrutin")),
    ("international_defense", (r"ratification", r"approbation de l'accord", r"convention entre", r"accord entre",
                               r"\btraite\b", r"militaire", r"defense", r"armee", r"ukraine", r"europeenne?\b")),
    ("securite_justice", (r"justice", r"penal", r"police", r"securite interieure", r"terroris", r"narcotrafic",
                          r"criminalite", r"delinquan", r"prison", r"penitentiaire", r"victimes", r"violences",
                          r"ordre public", r"securite(?! sociale)", r"attentat", r"retention", r"detenu", r"cyber",
                          r"recidive", r"avoirs saisis", r"fraude")),
    ("immigration", (r"immigration", r"etrangers", r"asile", r"nationalite", r"integration", r"mariages simules")),
    ("sante_fin_de_vie", (r"sante", r"medic", r"soins", r"hopita", r"fin de vie", r"aide a mourir", r"pharmac",
                          r"maladie", r"handicap", r"autonomie", r"dependance")),
    ("travail_social", (r"travail", r"emploi", r"chomage", r"retraite", r"salari", r"pouvoir d'achat", r"pauvrete",
                        r"solidarit", r"famille", r"sociale?\b", r"assurance",
                        r"enfan", r"prestations", r"sans-abri", r"titre-restaurant")),
    ("agriculture_alimentation", (r"agricol", r"agricul", r"alimentation", r"peche", r"elevage", r"foret", r"animaux",
                                  r"chiens")),
    ("environnement_energie", (r"environnement", r"climat", r"energie", r"nucleaire", r"electricite", r"eau\b",
                               r"biodiversite", r"ecolog", r"pollution", r"carbone", r"pfas")),
    ("territoires_logement", (r"logement", r"urbanisme", r"collectivites", r"communes?\b", r"outre-mer", r"corse",
                              r"nouvelle-caledonie", r"mayotte", r"territori", r"ruralite", r"transport",
                              r"locati", r"montagne")),
    ("education_culture_numerique", (r"education", r"ecole", r"enseignement", r"universit", r"etudiant", r"culture",
                                     r"patrimoine", r"sport", r"olympiques", r"numerique", r"reseaux sociaux", r"medias", r"jeunesse")),
    ("economie_entreprises", (r"entreprise", r"economi", r"commerce", r"consommat", r"concurrence", r"banc",
                              r"industri", r"simplification")),
)

_REGLES_COMPILEES = tuple((theme, re.compile("|".join(mots))) for theme, mots in REGLES)


def normaliser(texte: str) -> str:
    """Minuscules, sans accents, apostrophes droites."""
    sans_accents = unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode()
    return sans_accents.lower().replace("’", "'")


def theme(titre_dossier: str | None, titre_scrutin: str | None = None) -> str:
    """Premier thème dont un mot-clé apparaît dans le titre du dossier (sinon dans celui du scrutin)."""
    for titre in (titre_dossier, titre_scrutin):
        if not isinstance(titre, str) or not titre:  # absent : None, ou NaN quand il vient de pandas
            continue
        texte = normaliser(titre)
        for nom, motif in _REGLES_COMPILEES:
            if motif.search(texte):
                return nom
    return AUTRE
