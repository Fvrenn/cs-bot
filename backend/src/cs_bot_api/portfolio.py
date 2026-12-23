"""Inventaire valorisé d'un utilisateur : exemplaires actifs regroupés par skin."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from cs_bot_api.config import Settings
from cs_bot_api.models import Exemplaire, PortfolioSnapshot, Skin
from cs_bot_api.prices import valuations
from cs_bot_api.valuation import Valuation, is_excluded, net_gain


@dataclass
class Holding:
    skin: Skin
    exemplaires: list[Exemplaire]
    valuation: Valuation | None
    excluded: bool
    fee_bps: int

    @property
    def total_value_cents(self) -> int:
        return self.valuation.price_cents * len(self.exemplaires) if self.valuation else 0

    def exemplaire_gain(self, exemplaire: Exemplaire) -> int | None:
        if self.valuation is None or exemplaire.purchase_price_cents is None:
            return None
        return net_gain(self.valuation.price_cents, exemplaire.purchase_price_cents, self.fee_bps)

    @property
    def net_gain_cents(self) -> int | None:
        """Somme des plus-values nettes des exemplaires dont le prix d'achat est connu."""
        gains = [g for e in self.exemplaires if (g := self.exemplaire_gain(e)) is not None]
        return sum(gains) if gains else None


async def load_holdings(
    session: AsyncSession, user_id: int, now: datetime, settings: Settings
) -> list[Holding]:
    exemplaires = (
        await session.scalars(
            select(Exemplaire)
            .options(selectinload(Exemplaire.skin))
            .where(Exemplaire.user_id == user_id, Exemplaire.removed_at.is_(None))
            .order_by(Exemplaire.id)
        )
    ).all()
    by_skin: dict[int, list[Exemplaire]] = defaultdict(list)
    for exemplaire in exemplaires:
        by_skin[exemplaire.skin_id].append(exemplaire)
    values = await valuations(session, by_skin, now)
    holdings = [
        Holding(
            skin=group[0].skin,
            exemplaires=group,
            valuation=values[skin_id],
            excluded=is_excluded(values[skin_id], settings.exclusion_threshold_cents),
            fee_bps=settings.csfloat_sell_fee_bps,
        )
        for skin_id, group in by_skin.items()
    ]
    holdings.sort(key=lambda h: h.total_value_cents, reverse=True)
    return holdings


def totals(holdings: list[Holding]) -> tuple[int, int | None]:
    """Valeur totale et plus-value nette totale, objets exclus non compris."""
    kept = [h for h in holdings if not h.excluded]
    gains = [g for h in kept if (g := h.net_gain_cents) is not None]
    return sum(h.total_value_cents for h in kept), (sum(gains) if gains else None)


async def snapshot_portfolio(
    session: AsyncSession, user_id: int, now: datetime, settings: Settings
) -> None:
    """Enregistre la valeur du jour. Rappelé à chaque relevé : la dernière valeur du jour gagne."""
    value, gain = totals(await load_holdings(session, user_id, now, settings))
    statement = insert(PortfolioSnapshot).values(
        user_id=user_id, day=now.date(), value_cents=value, net_gain_cents=gain, updated_at=now
    )
    await session.execute(
        statement.on_conflict_do_update(
            index_elements=["user_id", "day"],
            set_={
                "value_cents": statement.excluded.value_cents,
                "net_gain_cents": statement.excluded.net_gain_cents,
                "updated_at": statement.excluded.updated_at,
            },
        )
    )
    await session.commit()
