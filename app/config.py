"""Application configuration (spec §106).

All settings come from environment variables / .env file. No secrets are
hard-coded; defaults are safe for offline development with mock providers.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # --- application ---
    app_env: str = "development"  # development | production | test
    app_debug: bool = False
    log_level: str = "INFO"

    # --- database ---
    # Production: postgresql+asyncpg://sxclothes:***@db:5432/sxclothes
    # Local dev without Docker falls back to SQLite (see docs/architecture-decisions.md ADR-002).
    database_url: str = "sqlite+aiosqlite:///./data/sxclothes.db"

    # --- telegram ---
    telegram_bot_token: str | None = None
    telegram_webhook_secret: str | None = None
    webhook_url: str | None = None
    bot_mode: str = "polling"  # polling | webhook | disabled
    admin_telegram_ids: str = ""  # comma-separated Telegram user ids (spec §136)

    # --- weather (spec §83) ---
    weather_provider: str = "openmeteo"  # openmetreo | mock  (typo-guarded below)
    weather_cache_ttl_seconds: int = 3600
    geocode_cache_ttl_seconds: int = 30 * 24 * 3600
    weather_request_timeout: float = 10.0

    # --- AI (spec §52–§58) ---
    ai_provider: str = "mock"  # mock | openai_compatible
    ai_api_key: str | None = None
    ai_base_url: str = "https://api.openai.com/v1"
    ai_chat_model: str = "gpt-4o-mini"
    ai_vision_model: str = "gpt-4o-mini"
    ai_request_timeout: float = 30.0
    ai_fallback_to_mock: bool = True
    ai_daily_budget_usd: float = 10.0

    # --- visualization (spec §48–§51) ---
    image_provider: str = "mock"  # mock | openai_compatible
    image_api_key: str | None = None
    image_model: str = "gpt-image-1"

    # --- storage (spec §104) ---
    storage_backend: str = "local"  # local | s3 (s3 documented in ADR-007)
    storage_root: str = str(PROJECT_ROOT / "data" / "media")
    max_upload_bytes: int = 10 * 1024 * 1024
    max_image_dimension: int = 6000
    thumbnail_size: int = 320

    # --- monetization (spec §67–§76) ---
    free_items_limit: int = 7
    free_recommendations_per_month: int = 3
    pro_price_rub: int = 99
    pro_price_stars: int = 100  # XTR amount for Telegram Stars invoice
    trial_days: int = 7
    referral_reward_days: int = 7

    # --- rate limits (spec §87) ---
    rate_limit_messages_per_minute: int = 20
    rate_limit_uploads_per_hour: int = 20
    rate_limit_recommendations_per_minute: int = 6

    # --- recommendation engine weights (spec §32, configurable) ---
    weight_weather_fit: float = 0.25
    weight_occasion_fit: float = 0.20
    weight_style_coherence: float = 0.20
    weight_user_preference: float = 0.15
    weight_comfort: float = 0.10
    weight_color_harmony: float = 0.05
    weight_novelty: float = 0.05

    @property
    def engine_weights(self) -> dict[str, float]:
        return {
            "weather_fit": self.weight_weather_fit,
            "occasion_fit": self.weight_occasion_fit,
            "style_coherence": self.weight_style_coherence,
            "user_preference": self.weight_user_preference,
            "comfort": self.weight_comfort,
            "color_harmony": self.weight_color_harmony,
            "novelty": self.weight_novelty,
        }

    @property
    def admin_ids(self) -> set[int]:
        raw = (self.admin_telegram_ids or "").replace(" ", "")
        return {int(x) for x in raw.split(",") if x.strip().isdigit()}

    @property
    def weather_provider_name(self) -> str:
        name = self.weather_provider.lower().strip()
        return "mock" if name in {"mock", "test"} else "openmeteo"

    def resolved_weather_provider(self) -> str:
        # When offline/CI without network, openmeteo calls gracefully degrade
        # via WeatherService cache/fallback; mock is explicit opt-in.
        return self.weather_provider_name


@lru_cache
def get_settings() -> Settings:
    return Settings()
