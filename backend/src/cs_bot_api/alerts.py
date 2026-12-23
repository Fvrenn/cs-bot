"""Décision d'une alerte à seuil : pure, sans base ni réseau (ADR 0003)."""

from enum import StrEnum

from cs_bot_api.models import Sens

# Écart de l'autre côté du seuil qui réarme une alerte déclenchée (500 = 5 %).
# Sans cette marge, un prix qui oscille autour du seuil préviendrait à chaque relevé.
REARM_MARGIN_BPS = 500


class Action(StrEnum):
    DECLENCHER = "declencher"
    REARMER = "rearmer"
    RIEN = "rien"


def is_crossed(sens: Sens, seuil_cents: int, prix_cents: int) -> bool:
    if sens is Sens.AU_DESSUS:
        return prix_cents >= seuil_cents
    return prix_cents <= seuil_cents


def decide(sens: Sens, seuil_cents: int, declenchee: bool, prix_cents: int) -> Action:
    if not declenchee:
        return Action.DECLENCHER if is_crossed(sens, seuil_cents, prix_cents) else Action.RIEN
    if sens is Sens.AU_DESSUS:
        back = prix_cents * 10000 < seuil_cents * (10000 - REARM_MARGIN_BPS)
    else:
        back = prix_cents * 10000 > seuil_cents * (10000 + REARM_MARGIN_BPS)
    return Action.REARMER if back else Action.RIEN
