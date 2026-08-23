"""Weather service: caching, TTL, geo-rounding (spec §84–§85).

Weather is fetched from the configured provider and cached in the DB so that
identical forecasts within the TTL window are not re-queried (cost control,
spec §168). Geocoding results are cached long-term.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.logging_setup import get_logger
from app.models.models import LocationCache, WeatherSnapshot
from app.weather.providers import MockWeatherProvider, OpenMeteoProvider
from app.weather.schemas import GeoResult, WeatherResult

logger = get_logger(__name__)


def _geo_key(lat: float, lon: float) -> str:
    return f"{round(lat,1)}:{round(lon,1)}"


def _normalize_query(query: str) -> str:
    return " ".join(query.strip().lower().split())


class WeatherService:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings
        if settings.weather_provider_name == "openmeteo":
            self.provider = OpenMeteoProvider()
        else:
            self.provider = MockWeatherProvider()

    # --- geocoding ---

    async def geocode(self, query: str) -> GeoResult | None:
        norm = _normalize_query(query)
        cached = await self._get_geo(norm)
        if cached:
            return cached
        result = await self.provider.geocode(query)
        if result:
            await self._save_geo(norm, result)
        return result

    async def _get_geo(self, norm: str) -> GeoResult | None:
        result = await self.session.execute(
            select(LocationCache).where(
                LocationCache.query_normalized == norm,
                LocationCache.expires_at > datetime.now(timezone.utc),
            )
        )
        row = result.scalar_one_or_none()
        if row is None:
            return None
        return GeoResult(name=row.name, country=row.country, latitude=row.latitude, longitude=row.longitude)

    async def _save_geo(self, norm: str, geo: GeoResult) -> None:
        expires = datetime.now(timezone.utc) + timedelta(days=30)
        await self.session.execute(
            delete(LocationCache).where(LocationCache.query_normalized == norm)
        )
        self.session.add(LocationCache(
            query_normalized=norm, name=geo.name, country=geo.country,
            latitude=geo.latitude, longitude=geo.longitude, expires_at=expires,
        ))
        await self.session.flush()

    # --- weather ---

    async def get_weather(self, lat: float, lon: float) -> WeatherResult:
        key = _geo_key(lat, lon)
        cached = await self._get_weather(key)
        if cached:
            return cached
        try:
            result = await self.provider.get_weather(lat, lon)
        except RuntimeError:
            logger.warning("weather_provider_error_falling_back_to_stale")
            cached = await self._get_weather(key, allow_expired=True)
            if cached:
                return cached
            raise
        await self._save_weather(key, result)
        return result

    async def _get_weather(self, key: str, allow_expired: bool = False) -> WeatherResult | None:
        query = select(WeatherSnapshot).where(WeatherSnapshot.geo_key == key)
        if not allow_expired:
            query = query.where(WeatherSnapshot.expires_at > datetime.now(timezone.utc))
        query = query.order_by(WeatherSnapshot.fetched_at.desc()).limit(1)
        row = (await self.session.execute(query)).scalar_one_or_none()
        if row is None:
            return None
        return self._snapshot_to_result(row)

    async def _save_weather(self, key: str, result: WeatherResult) -> None:
        from app.models.models import utcnow

        now = utcnow()
        expires = now + timedelta(seconds=self.settings.weather_cache_ttl_seconds)
        # Clean stale cache to avoid unbounded growth
        await self.session.execute(
            delete(WeatherSnapshot).where(WeatherSnapshot.geo_key == key, WeatherSnapshot.expires_at < now)
        )
        self.session.add(WeatherSnapshot(
            geo_key=key, provider=self.provider.name,
            payload=result.snapshot_dict(), fetched_at=now, expires_at=expires,
        ))
        await self.session.flush()

    @staticmethod
    def _snapshot_to_result(row: WeatherSnapshot) -> WeatherResult:
        p = row.payload
        hourly = []
        for h in p.get("hourly", []):
            hourly.append(HourlyForecast(
                time=datetime.fromisoformat(h["time"]),
                temp=h["temp"], feels_like=h["feels"],
                precip_prob=h.get("precip_prob", 0), precip_mm=h.get("precip", 0),
                wind_speed=h.get("wind", 0), wind_gust=h.get("gust", 0),
                humidity=h.get("humidity", 50), weather_code=h.get("code", 0),
            ))
        return WeatherResult(
            latitude=p["lat"], longitude=p["lon"],
            location_name=p.get("location_name"), hourly=hourly,
            current_temp=p.get("current_temp"), current_feels=p.get("current_feels"),
        )
