"""Ligne du groupe (hors député), seuils et cibles, sur des cas calculables à la main."""

from __future__ import annotations

import pandas as pd
from dissidence.cible import observations


def _votes(*positions_par_groupe: tuple[str, list[str]]) -> pd.DataFrame:
    """Un seul scrutin ; un député par position listée."""
    lignes = []
    depute = 0
    for groupe, positions in positions_par_groupe:
        for position in positions:
            depute += 1
            lignes.append((1, depute, groupe, position, None))
    return pd.DataFrame(lignes, columns=["scrutin_id", "depute_id", "groupe", "position", "position_voulue"])


def _par_depute(obs: pd.DataFrame) -> dict[int, pd.Series]:
    return {int(r.depute_id): r for r in obs.itertuples()}


def test_group_line_excludes_the_member_himself() -> None:
    # Groupe de 4 : 3 pour, 1 contre.
    obs, _ = observations(_votes(("A", ["pour", "pour", "pour", "contre"])))
    lignes = _par_depute(obs)

    assert lignes[4].ligne_groupe == "pour" and lignes[4].dissident == 1  # 3 autres : pour
    assert (lignes[1].groupe_pour, lignes[1].groupe_contre) == (2, 1)  # sa propre voix est retirée
    assert lignes[1].ligne_groupe == "pour" and lignes[1].dissident == 0


def test_groups_with_fewer_than_three_other_voters_are_excluded() -> None:
    obs, exclusions = observations(_votes(("A", ["pour", "pour", "contre"]), ("B", ["pour"] * 4)))

    assert set(obs["groupe"]) == {"B"}
    assert exclusions["groupe_moins_de_3_votants"] == 3


def test_ties_in_the_group_line_are_excluded() -> None:
    # Pour l'abstentionniste, les autres sont 2 pour / 2 contre : ligne ambiguë.
    obs, exclusions = observations(_votes(("A", ["pour", "pour", "contre", "contre", "abstention"])))
    lignes = _par_depute(obs)

    assert 5 not in lignes
    assert exclusions["egalite_dans_le_groupe"] == 1
    assert lignes[1].ligne_groupe == "contre"  # autres : 1 pour, 2 contre, 1 abstention


def test_abstention_is_a_dissent_only_in_variant_a() -> None:
    obs, _ = observations(_votes(("A", ["pour", "pour", "pour", "abstention"])))
    abstentionniste = _par_depute(obs)[4]

    assert abstentionniste.dissident == 1
    assert abstentionniste.dissident_oppose == 0


def test_non_attached_members_and_non_voters_are_excluded() -> None:
    obs, exclusions = observations(_votes(("A", ["pour"] * 4 + ["non_votant"]), ("NI", ["contre"] * 4)))

    assert set(obs["groupe"]) == {"A"} and len(obs) == 4
    assert exclusions["non_votants"] == 1
    assert exclusions["non_inscrits_ou_sans_groupe"] == 4
