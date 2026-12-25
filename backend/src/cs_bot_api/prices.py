"""Lecture des relevés en base."""

from collections.abc import Iterable
from datetime import UTC, datetime, time

from sqlalchemy import Select, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession

from cs_bot_api.models import FenetreVentes, PrixJour, Releve, SerieJour, Source, TypePrix
from cs_bot_api.valuation import Point, Valuation, value_skin

Serie = tuple[Source, TypePrix, FenetreVentes | None]

# Le cours : médiane des ventes Skinport sur 7 jours glissants (ADR 0001).
COURS: Serie = (Source.SKINPORT, TypePrix.VENTE, FenetreVentes.J7)
ANNONCES_SKINPORT: Serie = (Source.SKINPORT, TypePrix.ANNONCE, None)
ANNONCES_MARKET_CSGO: Serie = (Source.MARKET_CSGO, TypePrix.ANNONCE, None)


def _filter(query: Select[Releve], serie: Serie) -> Select[Releve]:
    source, type_prix, fenetre = serie
    query = query.where(Releve.source == source, Releve.type_prix == type_prix)
    if fenetre is None:
        return query.where(Releve.fenetre.is_(None))
    return query.where(Releve.fenetre == fenetre)


def _point(releve: Releve) -> Point:
    return Point(
        observed_at=releve.observed_at, price_cents=releve.price_cents, volume=releve.volume
    )


async def latest_points(
    session: AsyncSession, skin_ids: Iterable[int], serie: Serie
) -> dict[int, Point]:
    ids = list(skin_ids)
    if not ids:
        return {}
    query = _filter(
        select(Releve)
        .where(Releve.skin_id.in_(ids))
        .ext(distinct_on(Releve.skin_id))
        .order_by(Releve.skin_id, Releve.observed_at.desc()),
        serie,
    )
    return {r.skin_id: _point(r) for r in await session.scalars(query)}


async def series_since(
    session: AsyncSession, skin_ids: Iterable[int], serie: Serie, since: datetime | None
) -> dict[int, list[Point]]:
    ids = list(skin_ids)
    result: dict[int, list[Point]] = {skin_id: [] for skin_id in ids}
    if not ids:
        return result
    query = _filter(select(Releve).where(Releve.skin_id.in_(ids)), serie)
    if since is not None:
        query = query.where(Releve.observed_at >= since)
    for releve in await session.scalars(query.order_by(Releve.observed_at)):
        result[releve.skin_id].append(_point(releve))
    return result


async def daily_points(session: AsyncSession, skin_id: int, serie: SerieJour) -> list[Point]:
    """Les prix journaliers d'un skin, datés de minuit UTC, du plus ancien au plus récent."""
    rows = await session.scalars(
        select(PrixJour)
        .where(PrixJour.skin_id == skin_id, PrixJour.serie == serie)
        .order_by(PrixJour.day)
    )
    return [
        Point(
            observed_at=datetime.combine(r.day, time(), tzinfo=UTC),
            price_cents=r.price_cents,
            volume=r.volume,
        )
        for r in rows
    ]


async def valuations(
    session: AsyncSession, skin_ids: Iterable[int], now: datetime
) -> dict[int, Valuation | None]:
    ids = list(skin_ids)
    cours = await latest_points(session, ids, COURS)
    annonces = await latest_points(session, ids, ANNONCES_SKINPORT)
    return {i: value_skin(cours.get(i), annonces.get(i), now) for i in ids}
