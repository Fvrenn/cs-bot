"""Palier d'un mouvement : pur, sans base ni réseau."""

from decimal import ROUND_HALF_UP, Decimal


def franchit(repere_cents: int, prix_cents: int, palier_bps: int) -> bool:
    """Le prix s'écarte du repère d'au moins un palier, à la hausse ou à la baisse.

    Mesuré depuis le repère, pas sur une grille fixe : un prix qui hésite autour
    d'un palier ne repart qu'après s'être écarté d'un palier entier du dernier message.
    """
    if repere_cents <= 0:
        return False
    return abs(prix_cents - repere_cents) * 10000 >= repere_cents * palier_bps


def pourcentage(avant_cents: int, apres_cents: int) -> float:
    change = Decimal(apres_cents - avant_cents) * 100 / avant_cents
    return float(change.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))
