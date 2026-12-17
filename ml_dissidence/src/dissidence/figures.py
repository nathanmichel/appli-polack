"""Style commun des graphiques (lisibles en soutenance) et sauvegarde dans figures/."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt

from dissidence.config import FIGURES

# Couleurs officielles approximatives des groupes, pour des graphiques reconnaissables.
COULEURS_GROUPES = {
    "RN": "#0D378A", "EPR": "#FFD600", "LFI-NFP": "#CC2443", "SOC": "#E4007C", "DR": "#0066CC",
    "EcoS": "#00A95C", "Dem": "#FF9900", "HOR": "#0001B8", "LIOT": "#A6A6A6", "GDR": "#DD0000",
    "UDR": "#1C3F94",
}
BLEU = "#2F5C9F"
ORANGE = "#E0894F"


def style() -> None:
    plt.rcParams.update(
        {
            "figure.figsize": (9, 5),
            "figure.dpi": 110,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.titlesize": 14,
            "axes.titleweight": "bold",
            "axes.labelsize": 12,
            "xtick.labelsize": 11,
            "ytick.labelsize": 11,
            "legend.frameon": False,
        }
    )


def sauver(figure: plt.Figure, nom: str, dossier: Path = FIGURES) -> Path:
    """Enregistre la figure en PNG (150 dpi) dans figures/ et renvoie son chemin."""
    dossier.mkdir(parents=True, exist_ok=True)
    chemin = dossier / f"{nom}.png"
    figure.savefig(chemin, dpi=150, bbox_inches="tight")
    return chemin
