from datetime import date, datetime

from pydantic import BaseModel, EmailStr, Field

from cs_bot_api.models import Sens, SerieAlerte
from cs_bot_api.valuation import Basis


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class Me(BaseModel):
    id: int
    email: str
    steam_id: str | None
    inventory_synced_at: datetime | None
    discord_configured: bool


class SteamIdIn(BaseModel):
    steam: str = Field(max_length=200)


class DiscordIn(BaseModel):
    url: str = Field(max_length=300)


class SyncOut(BaseModel):
    added: int
    removed: int
    total: int


class ValueOut(BaseModel):
    unit_value_cents: int | None
    basis: Basis | None
    as_of: datetime | None
    stale: bool


class ExemplaireOut(BaseModel):
    id: int
    purchase_price_cents: int | None
    purchase_date: date | None
    net_gain_cents: int | None


class ExemplairePatch(BaseModel):
    purchase_price_cents: int | None = Field(default=None, ge=0, le=100_000_000)
    purchase_date: date | None = None


class HoldingOut(ValueOut):
    skin_id: int
    name: str
    icon_url: str | None
    count: int
    total_value_cents: int
    net_gain_cents: int | None
    variation_7d: float | None
    exemplaires: list[ExemplaireOut]


class InventoryOut(BaseModel):
    synced_at: datetime | None
    total_value_cents: int
    net_gain_cents: int | None
    excluded_count: int
    skins: list[HoldingOut]


class CurvePoint(BaseModel):
    t: datetime
    v: int | None


class Curves(BaseModel):
    cours: list[CurvePoint]
    annonces_skinport: list[CurvePoint]
    annonces_market_csgo: list[CurvePoint]


class Estimate(BaseModel):
    exemplaire_id: int
    points: list[CurvePoint]


class SkinStats(BaseModel):
    variation_7d: float | None
    variation_30d: float | None
    peak_cents: int | None
    peak_at: datetime | None
    drawdown_pct: float | None
    sales_volume_7d: int | None
    tracked_since: datetime | None


class SkinDetail(ValueOut):
    skin_id: int
    name: str
    icon_url: str | None
    suivi: bool
    stats: SkinStats
    curves: Curves
    exemplaires: list[ExemplaireOut]
    estimates: list[Estimate]


class SnapshotOut(BaseModel):
    day: date
    value_cents: int
    net_gain_cents: int | None


class Mover(BaseModel):
    skin_id: int
    name: str
    icon_url: str | None
    unit_value_cents: int
    variation_7d: float


class CatalogueItem(BaseModel):
    skin_id: int
    name: str
    icon_url: str | None


class SuiviOut(ValueOut):
    skin_id: int
    name: str
    icon_url: str | None
    variation_7d: float | None
    owned: bool


class AlerteIn(BaseModel):
    skin_id: int
    sens: Sens
    serie: SerieAlerte = SerieAlerte.COURS
    seuil_cents: int = Field(ge=1, le=100_000_000)


class AlerteOut(BaseModel):
    id: int
    skin_id: int
    name: str
    icon_url: str | None
    sens: Sens
    serie: SerieAlerte
    seuil_cents: int
    created_at: datetime
    declenchee_at: datetime | None
    prix_declenchement_cents: int | None
    notifiee: bool
    prix_actuel_cents: int | None
    prix_actuel_at: datetime | None


class Dashboard(BaseModel):
    total_value_cents: int
    net_gain_cents: int | None
    history: list[SnapshotOut]
    gainers: list[Mover]
    losers: list[Mover]
    alertes_declenchees: list[AlerteOut]


class SourceStatus(BaseModel):
    source: str
    last_run_at: datetime | None
    last_run_ok: bool | None
    last_error: str | None
    last_success_at: datetime | None
    points_24h: int
    errors_24h: int
    total_points: int


class Status(BaseModel):
    tracked_skins: int
    sources: list[SourceStatus]
