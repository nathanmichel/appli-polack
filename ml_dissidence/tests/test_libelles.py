"""Demandeur, auteur d'amendement et thème, sur des libellés au format réel de l'Assemblée."""

from __future__ import annotations

from dissidence.jeu_de_donnees import decoupage_temporel
from dissidence.libelles import AnnuaireDeputes, analyser_auteur, analyser_demandeur
from dissidence.themes import normaliser, theme

SIGLES = {normaliser("Rassemblement National"): "RN", normaliser("Les Démocrates"): "Dem"}


def test_requester_with_several_groups() -> None:
    demandeur = analyser_demandeur(
        'Présidente du groupe "Rassemblement National"\rPrésident du groupe "Les Démocrates"', SIGLES
    )

    assert demandeur.categorie == "groupe"
    assert demandeur.groupes == ("RN", "Dem")


def test_requester_other_than_a_group() -> None:
    assert analyser_demandeur("Présidente de séance", SIGLES).categorie == "presidence_seance"
    assert analyser_demandeur("Conférence des Présidents", SIGLES).categorie == "conference_presidents"
    assert analyser_demandeur(None, SIGLES).categorie == "inconnu"
    assert analyser_demandeur(float("nan"), SIGLES).categorie == "inconnu"  # valeur manquante pandas


def test_amendment_author_in_real_titles() -> None:
    cas = {
        "l'amendement n° 1762 de M. Le Coq et l'amendement identique suivant à l'article 2 du projet de loi": "le coq",
        "l'amendement de suppression n° 828 de M. Jean-Philippe Tanguy et l'amendement identique suivant": "jean-philippe tanguy",
        "l'amendement n° 29 de Mme Pirès Beaune à l'article 2 de la proposition de loi": "pires beaune",
        "l'amendement n° 27 (rect.) de M. Rivière à l'article 2 de la proposition de loi": "riviere",
        "l'amendement n° 19 (rect.) de M. Maudet après l'article premier de la proposition de loi": "maudet",
    }
    for titre, nom in cas.items():
        auteur = analyser_auteur(titre, "amendement")
        assert (auteur.categorie, auteur.nom) == ("depute", nom), titre

    assert analyser_auteur("l'amendement n° 4 du Gouvernement au projet de loi", "amendement").categorie == "gouvernement"
    assert analyser_auteur("l'ensemble du projet de loi", "ensemble").categorie == "sans_objet"


def test_directory_refuses_ambiguous_names() -> None:
    annuaire = AnnuaireDeputes([(1, "M.", "Jean", "Martin"), (2, "Mme", "Anne", "Martin"), (3, "M.", "Paul", "Martin")])

    assert annuaire.trouver("martin", "Mme") == 2  # la civilité suffit à trancher
    assert annuaire.trouver("martin", "M.") is None  # deux « M. Martin » : on n'attribue pas
    assert annuaire.trouver("paul martin", "M.") == 3


def test_theme_rules_are_applied_in_order() -> None:
    assert theme("Projet de loi de financement de la sécurité sociale pour 2026") == "budget"
    assert theme("Proposition de loi relative à l'aide à mourir") == "sante_fin_de_vie"
    assert theme(None, "la motion de censure déposée en application de l'article 49") == "institutions"
    assert theme("Proposition de loi visant à tester des règles") == "autre"
    assert theme("Projet de loi d’urgence pour la protection et la souveraineté agricoles") == "agriculture_alimentation"
    assert theme("Projet de loi spéciale prévue par l’article 45 de la loi organique relative aux lois de finances") == "budget"
    assert theme("Projet de loi visant à répondre aux phénomènes troublant l’ordre public") == "securite_justice"
    assert theme(float("nan"), "l'ensemble du projet de loi de finances pour 2026") == "budget"


def test_time_split_keeps_the_last_fifth_of_votes_for_testing() -> None:
    import pandas as pd

    numeros = pd.Series([1, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 10])
    jeu = decoupage_temporel(numeros, part_test=0.2)

    assert set(numeros[jeu == "test"]) == {9, 10}
