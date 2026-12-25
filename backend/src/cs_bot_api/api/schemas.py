from datetime import date, datetime
from typing import Literal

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
    # Palier des mouvements en pourcentage, nul quand ils sont coupés.
    palier_pct: float | None


class PalierIn(BaseModel):
    palier_pct: float | None = Field(ge=1, le=100)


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


class Historique(BaseModel):
    """Courbes journalières longues, chacune d'une seule source."""

    cours_journalier: list[CurvePoint]
    # Médiane glissante sur 7 jours de la moyenne des ventes CSFloat.
    csfloat: list[CurvePoint]
    csfloat_depuis: date | None
    variation_csfloat_90d: float | None
    variation_csfloat_365d: float | None


class SkinDetail(ValueOut):
    skin_id: int
    name: str
    icon_url: str | None
    suivi: bool
    owned: bool
    stats: SkinStats
    curves: Curves
    historique: Historique
    exemplaires: list[ExemplaireOut]
    estimates: list[Estimate]


class SnapshotOut(BaseModel):
    day: date
    value_cents: int
    net_gain_cents: int | None


Periode = Literal["24h", "7d", "30d"]
PERIODE_DAYS: dict[str, int] = {"24h": 1, "7d": 7, "30d": 30}


class VariationSkin(BaseModel):
    """Ce qu'un skin de l'inventaire a fait sur la période, sur le cours."""

    skin_id: int
    name: str
    icon_url: str | None
    count: int
    prix_cents: int
    prix_reference_cents: int
    variation: float
    # Écart de prix multiplié par le nombre d'exemplaires possédés.
    contribution_cents: int


class VariationsInventaire(BaseModel):
    periode: Periode
    contribution_totale_cents: int
    hausses: list[VariationSkin]
    baisses: list[VariationSkin]
    # Skins de l'inventaire sans cours assez ancien pour la période.
    sans_historique: int


class MouvementOut(BaseModel):
    id: int
    skin_id: int
    name: str
    icon_url: str | None
    prix_avant_cents: int
    prix_apres_cents: int
    variation: float
    created_at: datetime
    notifie: bool


class MarcheSkin(BaseModel):
    skin_id: int
    name: str
    icon_url: str | None
    prix_cents: int
    prix_reference_cents: int
    variation: float
    volume_7d: int | None
    owned: bool
    suivi: bool


class Marche(BaseModel):
    periode: Periode
    jour: date | None
    jour_reference: date | None
    historique_depuis: date | None
    en_hausse: int
    en_baisse: int
    total: int
    variation_mediane: float | None
    hausses: list[MarcheSkin]
    baisses: list[MarcheSkin]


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
    derniers_mouvements: list[MouvementOut]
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
