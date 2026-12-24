import logging

import httpx
import pytest
import respx

from cs_bot_api.alerts import Action, decide
from cs_bot_api.discord import (
    InvalidWebhook,
    alert_message,
    format_euros,
    send,
    validate_webhook,
)
from cs_bot_api.logs import configure_logging
from cs_bot_api.models import Sens, SerieAlerte

UP = Sens.AU_DESSUS
DOWN = Sens.EN_DESSOUS


@pytest.mark.parametrize(
    ("sens", "declenchee", "prix", "expected"),
    [
        (UP, False, 999, Action.RIEN),
        (UP, False, 1000, Action.DECLENCHER),  # seuil atteint pile
        (UP, True, 1200, Action.RIEN),  # déjà déclenchée : pas de répétition
        (UP, True, 960, Action.RIEN),  # repassé sous le seuil, mais de moins de 5 %
        (UP, True, 949, Action.REARMER),
        (DOWN, False, 1001, Action.RIEN),
        (DOWN, False, 1000, Action.DECLENCHER),
        (DOWN, True, 1040, Action.RIEN),
        (DOWN, True, 1051, Action.REARMER),
    ],
)
def test_decide(sens: Sens, declenchee: bool, prix: int, expected: Action) -> None:
    assert decide(sens, 1000, declenchee, prix) is expected


@pytest.mark.parametrize(
    "url",
    [
        "https://discord.com/api/webhooks/123456789/abc_DEF-ghi",
        "https://discordapp.com/api/webhooks/1/x",
        "https://ptb.discord.com/api/webhooks/1/x",
        "  https://discord.com/api/webhooks/1/x  ",
    ],
)
def test_valid_webhooks(url: str) -> None:
    assert validate_webhook(url) == url.strip()


@pytest.mark.parametrize(
    "url",
    [
        "http://discord.com/api/webhooks/1/x",  # pas en HTTPS
        "https://discord.com.evil.example/api/webhooks/1/x",
        "https://evil.example/https://discord.com/api/webhooks/1/x",
        "https://discord.com/api/webhooks/1/x/../../users/@me",
        "https://discord.com/api/webhooks/1/x?wait=true",
        "https://user@discord.com/api/webhooks/1/x",
        "",
    ],
)
def test_invalid_webhooks(url: str) -> None:
    with pytest.raises(InvalidWebhook):
        validate_webhook(url)


def test_format_euros() -> None:
    assert format_euros(5) == "0,05 €"
    assert format_euros(123456) == "1 234,56 €"
    assert format_euros(-250) == "-2,50 €"


def test_alert_message_names_skin_price_threshold_and_series() -> None:
    message = alert_message(
        "AK-47 | Redline (Field-Tested)",
        UP,
        SerieAlerte.COURS,
        1200,
        1234,
        "https://skins.example/skins/7",
    )
    assert message.splitlines() == [
        "📈 **AK-47 | Redline (Field-Tested)** est passé au-dessus de 12,00 €",
        "Prix : 12,34 €, cours (ventes Skinport, 7 j)",
        "https://skins.example/skins/7",
    ]
    no_link = alert_message("X", DOWN, SerieAlerte.ANNONCE_SKINPORT, 100, 90, None)
    assert no_link.splitlines()[0].startswith("📉 **X** est passé en dessous de")
    assert len(no_link.splitlines()) == 2


async def test_webhook_url_never_reaches_the_logs(caplog: pytest.LogCaptureFixture) -> None:
    configure_logging()
    url = "https://discord.com/api/webhooks/123/jeton-secret"
    with caplog.at_level(logging.DEBUG), respx.mock as mock:
        mock.post(url).mock(return_value=httpx.Response(204))
        async with httpx.AsyncClient() as client:
            await send(client, url, "test")
        assert mock.calls.call_count == 1  # respx vide le compteur en sortant du bloc
    assert "jeton-secret" not in caplog.text
