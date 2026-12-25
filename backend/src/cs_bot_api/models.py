from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Source(StrEnum):
    SKINPORT = "skinport"
    MARKET_CSGO = "market_csgo"


class TypePrix(StrEnum):
    ANNONCE = "annonce"
    VENTE = "vente"


class FenetreVentes(StrEnum):
    """Fenêtre glissante sur laquelle une source agrège ses ventes."""

    H24 = "24h"
    J7 = "7d"
    J30 = "30d"


class Sens(StrEnum):
    """Le sens dans lequel le prix doit franchir le seuil d'une alerte."""

    AU_DESSUS = "au_dessus"
    EN_DESSOUS = "en_dessous"


class SerieAlerte(StrEnum):
    """La série de prix qu'une alerte compare à son seuil, toujours la même."""

    COURS = "cours"
    ANNONCE_SKINPORT = "annonce_skinport"


class SerieJour(StrEnum):
    """Une série de prix journaliers : une valeur par skin et par jour UTC."""

    # Dernier cours du jour (ventes Skinport, 7 j), pour tout le catalogue.
    COURS = "cours"
    # Moyenne des ventes CSFloat du jour, convertie en euros (ADR 0004).
    CSFLOAT = "csfloat"


# Palier par défaut des mouvements, en points de base (1000 = 10 %).
PALIER_PAR_DEFAUT_BPS = 1000


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str] = mapped_column(String(100))
    steam_id: Mapped[str | None] = mapped_column(String(20))
    inventory_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Secret : permet d'écrire dans le salon. Jamais renvoyé par l'API ni écrit dans les logs.
    discord_webhook_url: Mapped[str | None] = mapped_column(Text)
    # Écart qui provoque un mouvement, en points de base. Nul : mouvements coupés.
    palier_bps: Mapped[int | None] = mapped_column(
        Integer, default=PALIER_PAR_DEFAUT_BPS, server_default=str(PALIER_PAR_DEFAUT_BPS)
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    exemplaires: Mapped[list["Exemplaire"]] = relationship(back_populates="user")


class Skin(Base):
    __tablename__ = "skins"

    id: Mapped[int] = mapped_column(primary_key=True)
    market_hash_name: Mapped[str] = mapped_column(String(255), unique=True)
    icon_url: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Exemplaire(Base):
    __tablename__ = "exemplaires"
    __table_args__ = (UniqueConstraint("user_id", "steam_asset_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    skin_id: Mapped[int] = mapped_column(ForeignKey("skins.id"), index=True)
    steam_asset_id: Mapped[str] = mapped_column(String(32))
    purchase_price_cents: Mapped[int | None] = mapped_column(Integer)
    purchase_date: Mapped[date | None] = mapped_column(Date)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Renseigné quand l'exemplaire a quitté l'inventaire Steam (vendu, échangé).
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(back_populates="exemplaires")
    skin: Mapped[Skin] = relationship()


class Suivi(Base):
    """Un skin qu'un utilisateur surveille sans forcément le posséder."""

    __tablename__ = "suivis"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    skin_id: Mapped[int] = mapped_column(ForeignKey("skins.id"), primary_key=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    skin: Mapped[Skin] = relationship()


class Alerte(Base):
    __tablename__ = "alertes"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    skin_id: Mapped[int] = mapped_column(ForeignKey("skins.id"), index=True)
    sens: Mapped[str] = mapped_column(String(16))
    serie: Mapped[str] = mapped_column(String(32))
    seuil_cents: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Renseignés au déclenchement, remis à nul au réarmement.
    declenchee_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    prix_declenchement_cents: Mapped[int | None] = mapped_column(Integer)
    # Nul tant que le message Discord du déclenchement n'est pas parti.
    notifiee_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship()
    skin: Mapped[Skin] = relationship()


class Repere(Base):
    """Le cours d'un skin au dernier mouvement d'un utilisateur : le palier suivant part de lui."""

    __tablename__ = "reperes"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    skin_id: Mapped[int] = mapped_column(ForeignKey("skins.id"), primary_key=True)
    prix_cents: Mapped[int] = mapped_column(Integer)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Mouvement(Base):
    """Un palier franchi par le cours d'un skin possédé ou suivi."""

    __tablename__ = "mouvements"
    __table_args__ = (Index("ix_mouvements_user_created", "user_id", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    skin_id: Mapped[int] = mapped_column(ForeignKey("skins.id"), index=True)
    prix_avant_cents: Mapped[int] = mapped_column(Integer)
    prix_apres_cents: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Nul tant que le message Discord n'est pas parti.
    notifie_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship()
    skin: Mapped[Skin] = relationship()


class PrixJour(Base):
    __tablename__ = "prix_jours"
    # Le marché lit tous les skins d'un même jour.
    __table_args__ = (Index("ix_prix_jours_serie_day", "serie", "day"),)

    skin_id: Mapped[int] = mapped_column(ForeignKey("skins.id"), primary_key=True)
    serie: Mapped[str] = mapped_column(String(16), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    price_cents: Mapped[int] = mapped_column(Integer)
    # Ventes sur 7 j pour le cours, ventes du jour pour CSFloat.
    volume: Mapped[int | None] = mapped_column(Integer)


class HistoriqueImport(Base):
    """Dernier import de l'historique CSFloat d'un skin, réussi ou non."""

    __tablename__ = "historique_imports"

    skin_id: Mapped[int] = mapped_column(ForeignKey("skins.id"), primary_key=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ok: Mapped[bool] = mapped_column(default=False)


class Releve(Base):
    __tablename__ = "releves"
    __table_args__ = (
        Index("ix_releves_serie", "skin_id", "source", "type_prix", "fenetre", "observed_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    skin_id: Mapped[int] = mapped_column(ForeignKey("skins.id"))
    source: Mapped[str] = mapped_column(String(32))
    type_prix: Mapped[str] = mapped_column(String(16))
    # Nul pour une annonce.
    fenetre: Mapped[str | None] = mapped_column(String(8))
    price_cents: Mapped[int] = mapped_column(Integer)
    volume: Mapped[int | None] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3), default="EUR")
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CollectionRun(Base):
    __tablename__ = "collection_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(32), index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ok: Mapped[bool] = mapped_column(default=False)
    points: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text)


class PortfolioSnapshot(Base):
    """Valeur totale de l'inventaire d'un utilisateur, une ligne par jour (UTC)."""

    __tablename__ = "portfolio_snapshots"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    value_cents: Mapped[int] = mapped_column(Integer)
    net_gain_cents: Mapped[int | None] = mapped_column(Integer)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
