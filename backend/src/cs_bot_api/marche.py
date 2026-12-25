"""Cours journalier de tout le catalogue et plus fortes variations du marché."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import Float, cast, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from cs_bot_api.models import FenetreVentes, PrixJour, SerieJour, Skin, TypePrix
from cs_bot_api.sources.base import Quote

# Reste sous la limite de paramètres d'une requête PostgreSQL (5 par ligne).
UPSERT_BATCH = 5000
# Sous ce prix ou ce nombre de ventes sur 7 j, une variation n'est que du bruit.
MARCHE_PRIX_MIN_CENTS = 100
MARCHE_VOLUME_MIN = 10


async def upsert_prix_jours(session: AsyncSession, rows: list[dict[str, object]]) -> None:
    """Écrit des prix journaliers : la dernière valeur d'un jour remplace la précédente."""
    for start in range(0, len(rows), UPSERT_BATCH):
        statement = insert(PrixJour).values(rows[start : start + UPSERT_BATCH])
        await session.execute(
            statement.on_conflict_do_update(
                index_elements=["skin_id", "serie", "day"],
                set_={
                    "price_cents": statement.excluded.price_cents,
                    "volume": statement.excluded.volume,
                },
            )
        )


async def record_market_day(session: AsyncSession, quotes: list[Quote], now: datetime) -> int:
    """Enregistre le cours du jour de chaque skin du catalogue. Renvoie le nombre de skins."""
    ids = {
        name: skin_id
        for name, skin_id in await session.execute(select(Skin.market_hash_name, Skin.id))
    }
    rows: list[dict[str, object]] = [
        {
            "skin_id": ids[q.market_hash_name],
            "serie": SerieJour.COURS,
            "day": now.date(),
            "price_cents": q.price_cents,
            "volume": q.volume,
        }
        for q in quotes
        if q.type_prix is TypePrix.VENTE
        and q.fenetre is FenetreVentes.J7
        and q.market_hash_name in ids
    ]
    await upsert_prix_jours(session, rows)
    return len(rows)


@dataclass(frozen=True)
class MarketMover:
    skin_id: int
    name: str
    icon_url: str | None
    prix_cents: int
    prix_reference_cents: int
    variation: float
    volume: int | None


@dataclass(frozen=True)
class MarketView:
    day: date | None
    reference_day: date | None
    hausses: list[MarketMover]
    baisses: list[MarketMover]
    en_hausse: int
    en_baisse: int
    total: int
    variation_mediane: float | None
    historique_depuis: date | None


async def market_movers(session: AsyncSession, days: int, limit: int) -> MarketView:
    """Variation du cours entre le dernier jour enregistré et le dernier jour d'au moins
    `days` jours plus tôt, sur les skins assez chers et assez vendus."""
    serie = PrixJour.serie == SerieJour.COURS
    first = await session.scalar(select(func.min(PrixJour.day)).where(serie))
    today = await session.scalar(select(func.max(PrixJour.day)).where(serie))
    reference = (
        await session.scalar(
            select(func.max(PrixJour.day)).where(
                serie, PrixJour.day <= today - timedelta(days=days)
            )
        )
        if today is not None
        else None
    )
    if today is None or reference is None:
        return MarketView(today, None, [], [], 0, 0, 0, None, first)

    ref = aliased(PrixJour)
    change = ((cast(PrixJour.price_cents, Float) - ref.price_cents) / ref.price_cents * 100).label(
        "change"
    )
    base = (
        select(
            Skin,
            PrixJour.price_cents.label("prix"),
            ref.price_cents.label("prix_reference"),
            PrixJour.volume,
            change,
        )
        .join(Skin, Skin.id == PrixJour.skin_id)
        .join(
            ref,
            (ref.skin_id == PrixJour.skin_id)
            & (ref.serie == SerieJour.COURS)
            & (ref.day == reference),
        )
        .where(
            serie,
            PrixJour.day == today,
            PrixJour.price_cents >= MARCHE_PRIX_MIN_CENTS,
            ref.price_cents >= MARCHE_PRIX_MIN_CENTS,
            PrixJour.volume >= MARCHE_VOLUME_MIN,
        )
    )

    async def top(rising: bool) -> list[MarketMover]:
        if rising:
            query = base.where(change > 0).order_by(change.desc(), Skin.id)
        else:
            query = base.where(change < 0).order_by(change.asc(), Skin.id)
        return [
            MarketMover(
                skin_id=skin.id,
                name=skin.market_hash_name,
                icon_url=skin.icon_url,
                prix_cents=prix,
                prix_reference_cents=prix_ref,
                variation=round(value, 1),
                volume=volume,
            )
            for skin, prix, prix_ref, volume, value in await session.execute(query.limit(limit))
        ]

    hausses = await top(rising=True)
    baisses = await top(rising=False)
    stats = base.subquery()
    up, down, total, median = (
        await session.execute(
            select(
                func.count().filter(stats.c.change > 0),
                func.count().filter(stats.c.change < 0),
                func.count(),
                func.percentile_cont(0.5).within_group(stats.c.change),
            )
        )
    ).one()
    return MarketView(
        day=today,
        reference_day=reference,
        hausses=hausses,
        baisses=baisses,
        en_hausse=up,
        en_baisse=down,
        total=total,
        variation_mediane=round(median, 1) if median is not None else None,
        historique_depuis=first,
    )
