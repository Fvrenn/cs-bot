from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Une erreur de configuration ne doit jamais afficher la valeur fautive (un secret, souvent).
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    database_url: str = "postgresql+asyncpg://postgres@localhost:5432/cs_bot"
    # Refuse un secret court ou laissé à une valeur d'exemple : les sessions seraient falsifiables.
    jwt_secret: str = Field(min_length=32)
    jwt_ttl_hours: int = 24 * 7
    cookie_secure: bool = False

    # Objets exclus de la liste et de la valeur totale sous ce prix unitaire.
    exclusion_threshold_cents: int = 50
    # Frais de vente CSFloat en points de base (200 = 2 %). [à vérifier]
    csfloat_sell_fee_bps: int = 200

    # Adresse publique du site, pour les liens des messages Discord. Facultative.
    app_url: str | None = None

    login_max_failures: int = 5
    login_lockout_minutes: int = 15


@lru_cache
def get_settings() -> Settings:
    return Settings()
