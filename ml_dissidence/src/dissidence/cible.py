"""Ligne du groupe et variable cible (dissident ou aligné).

Pour chaque vote exprimé d'un député membre d'un groupe, on calcule la position majoritaire
des AUTRES membres de son groupe sur le même scrutin (le député lui-même est retiré du
décompte : sinon sa propre voix influencerait la ligne qu'on lui compare).

Règles documentées :
- seuls les votes exprimés comptent (pour, contre, abstention) ; les non-votants sont ignorés ;
- les non-inscrits sont exclus (ils n'ont pas de groupe, donc pas de ligne) ;
- si moins de MIN_VOTANTS_GROUPE autres membres du groupe se sont exprimés, la ligne n'est
  pas fiable : l'observation est exclue ;
- en cas d'égalité entre les deux positions les plus fréquentes, la ligne est ambiguë :
  l'observation est exclue (0,4 % des cas sur la 17e législature).

Deux cibles :
- `dissident` (variante A, retenue) : la position du député diffère de la ligne du groupe,
  abstention comprise (s'abstenir quand son groupe vote pour, c'est se démarquer) ;
- `dissident_oppose` (variante B, contrôle) : vote pour quand le groupe vote contre, ou
  l'inverse ; une abstention n'est jamais une dissidence.
"""

from __future__ import annotations

import pandas as pd

from dissidence.config import MIN_VOTANTS_GROUPE, NON_INSCRITS, POSITIONS_EXPRIMEES


def votes_eligibles(votes: pd.DataFrame) -> pd.DataFrame:
    """Votes exprimés de députés appartenant à un groupe (non-inscrits exclus)."""
    garde = votes["position"].isin(POSITIONS_EXPRIMEES) & votes["groupe"].notna() & (votes["groupe"] != NON_INSCRITS)
    return votes.loc[garde].reset_index(drop=True)


def ligne_du_groupe(votes: pd.DataFrame) -> pd.DataFrame:
    """Ajoute, pour chaque vote, les décomptes du groupe hors député et la ligne qui en découle.

    Colonnes ajoutées : groupe_pour, groupe_contre, groupe_abstention (hors député),
    groupe_votants (leur somme), ligne_groupe, egalite.
    """
    comptes = (
        pd.crosstab([votes["scrutin_id"], votes["groupe"]], votes["position"])
        .reindex(columns=list(POSITIONS_EXPRIMEES), fill_value=0)
        .add_prefix("groupe_")
        .reset_index()
    )
    resultat = votes.merge(comptes, on=["scrutin_id", "groupe"], how="left")
    for position in POSITIONS_EXPRIMEES:
        colonne = f"groupe_{position}"
        resultat[colonne] = resultat[colonne] - (resultat["position"] == position).astype(int)

    decomptes = resultat[[f"groupe_{p}" for p in POSITIONS_EXPRIMEES]].to_numpy()
    maximum = decomptes.max(axis=1)
    resultat["groupe_votants"] = decomptes.sum(axis=1)
    resultat["egalite"] = (decomptes == maximum[:, None]).sum(axis=1) > 1
    resultat["ligne_groupe"] = [POSITIONS_EXPRIMEES[i] for i in decomptes.argmax(axis=1)]
    return resultat


def ajouter_cibles(votes: pd.DataFrame) -> pd.DataFrame:
    """Ajoute les deux variantes de la cible (entiers 0 / 1)."""
    oppose = {("pour", "contre"), ("contre", "pour")}
    paires = list(zip(votes["position"], votes["ligne_groupe"]))
    return votes.assign(
        dissident=(votes["position"] != votes["ligne_groupe"]).astype(int),
        dissident_oppose=[int(p in oppose) for p in paires],
    )


def observations(votes: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    """Applique toutes les règles ; renvoie les observations retenues et le nombre d'exclusions par motif."""
    eligibles = votes_eligibles(votes)
    avec_ligne = ligne_du_groupe(eligibles)
    trop_petit = avec_ligne["groupe_votants"] < MIN_VOTANTS_GROUPE
    egalite = ~trop_petit & avec_ligne["egalite"]
    retenues = ajouter_cibles(avec_ligne.loc[~trop_petit & ~egalite].drop(columns="egalite"))
    exclusions = {
        "non_votants": int((votes["position"] == "non_votant").sum()),
        "non_inscrits_ou_sans_groupe": int(votes["position"].isin(POSITIONS_EXPRIMEES).sum() - len(eligibles)),
        "groupe_moins_de_3_votants": int(trop_petit.sum()),
        "egalite_dans_le_groupe": int(egalite.sum()),
    }
    return retenues.reset_index(drop=True), exclusions
