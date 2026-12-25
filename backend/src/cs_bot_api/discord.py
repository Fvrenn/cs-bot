"""Messages Discord par webhook (ADR 0003).

L'URL d'un webhook est un secret : elle n'apparaît dans aucun message d'erreur ni de log.
"""

import asyncio
import re
from dataclasses import dataclass

import httpx

from cs_bot_api.models import Sens, SerieAlerte

WEBHOOK_PATTERN = re.compile(
    r"https://(?:(?:canary|ptb)\.)?(?:discord|discordapp)\.com/api/webhooks/\d{1,25}/[\w-]{1,100}"
)
TIMEOUT = 10.0
# Discord renvoie 429 avec `retry_after` en secondes quand on écrit trop vite.
MAX_RETRY_AFTER = 5.0

SERIE_LABELS = {
    SerieAlerte.COURS: "cours (ventes Skinport, 7 j)",
    SerieAlerte.ANNONCE_SKINPORT: "annonce Skinport la moins chère",
}
SENS_LABELS = {Sens.AU_DESSUS: "au-dessus de", Sens.EN_DESSOUS: "en dessous de"}
# Limite de Discord pour le contenu d'un message.
MAX_CONTENT = 2000
MOUVEMENT_HEADER = "**Mouvements de prix** (cours Skinport, 7 j)"
TEST_MESSAGE = "✅ Webhook relié à CS2 Skin Tracker. Tes alertes arriveront dans ce salon."


class InvalidWebhook(Exception):
    """URL refusée, ou webhook supprimé côté Discord."""


class DiscordUnavailable(Exception):
    pass


def validate_webhook(url: str) -> str:
    url = url.strip()
    if WEBHOOK_PATTERN.fullmatch(url) is None:
        raise InvalidWebhook
    return url


def format_euros(cents: int) -> str:
    euros, rest = divmod(abs(cents), 100)
    sign = "-" if cents < 0 else ""
    return f"{sign}{euros:,}".replace(",", " ") + f",{rest:02d} €"


def alert_message(
    skin_name: str,
    sens: Sens,
    serie: SerieAlerte,
    seuil_cents: int,
    prix_cents: int,
    link: str | None,
) -> str:
    icon = "📈" if sens is Sens.AU_DESSUS else "📉"
    lines = [
        f"{icon} **{skin_name}** est passé {SENS_LABELS[sens]} {format_euros(seuil_cents)}",
        f"Prix : {format_euros(prix_cents)}, {SERIE_LABELS[serie]}",
    ]
    if link:
        lines.append(link)
    return "\n".join(lines)


@dataclass(frozen=True)
class LigneMouvement:
    skin_name: str
    avant_cents: int
    apres_cents: int
    pourcentage: float


def mouvement_line(ligne: LigneMouvement) -> str:
    icon = "📈" if ligne.apres_cents > ligne.avant_cents else "📉"
    pct = f"{ligne.pourcentage:+.1f}".replace(".", ",")
    return (
        f"{icon} **{ligne.skin_name}** {pct} % "
        f"({format_euros(ligne.avant_cents)} → {format_euros(ligne.apres_cents)})"
    )


def mouvement_messages(lignes: list[LigneMouvement], link: str | None) -> list[list[int]]:
    """Répartit les lignes en messages sous la limite de Discord.

    Renvoie les indices des lignes de chaque message ; `mouvement_content` en fait le texte.
    """
    groups: list[list[int]] = []
    size = MAX_CONTENT
    budget = MAX_CONTENT - len(MOUVEMENT_HEADER) - (len(link) + 1 if link else 0) - 1
    for index, ligne in enumerate(lignes):
        length = len(mouvement_line(ligne)) + 1
        if not groups or size + length > budget:
            groups.append([])
            size = 0
        groups[-1].append(index)
        size += length
    return groups


def mouvement_content(lignes: list[LigneMouvement], link: str | None) -> str:
    parts = [MOUVEMENT_HEADER, *(mouvement_line(ligne) for ligne in lignes)]
    if link:
        parts.append(link)
    return "\n".join(parts)


async def send(client: httpx.AsyncClient, url: str, content: str) -> None:
    payload = {"content": content, "allowed_mentions": {"parse": []}}
    for attempt in range(2):
        try:
            response = await client.post(url, json=payload, timeout=TIMEOUT)
        except httpx.HTTPError as exc:
            # Le message d'une erreur httpx contient l'URL : on ne le propage pas.
            raise DiscordUnavailable(type(exc).__name__) from None
        if response.status_code == 429 and attempt == 0:
            try:
                delay = float(response.json().get("retry_after", 1.0))
            except (ValueError, AttributeError, TypeError):
                delay = 1.0
            await asyncio.sleep(min(delay, MAX_RETRY_AFTER))
            continue
        if response.status_code in (401, 403, 404):
            raise InvalidWebhook
        if response.is_success:
            return
        raise DiscordUnavailable(f"HTTP {response.status_code}")
    raise DiscordUnavailable("HTTP 429")
