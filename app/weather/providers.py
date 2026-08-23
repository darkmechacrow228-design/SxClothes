"""Weather providers: Open-Meteo (free, no API key needed) + deterministic mock.

Open-Meteo returns WMO weather codes used universally; the hourly forecast
endpoint provides 16-day horizons which covers multi-day planning.
Caching is handled at the WeatherService layer, not here (spec §85).
"""

from __future__ import annotations

import math
from datetime import datetime, timezone

import httpx

from app.logging_setup import get_logger
from app.weather.schemas import GeoResult, HourlyForecast, WeatherResult

logger = get_logger(__name__)


class OpenMeteoProvider:
    """https://open-meteo.com — free, no key, global coverage."""

    name = "openmeteo"
    BASE = "https://api.open-meteo.com/v1"
    GEO_BASE = "https://geocoding-api.open-meteo.com/v1"

    async def geocode(self, query: str) -> GeoResult | None:
        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                resp = await client.get(
                    f"{self.GEO_BASE}/search",
                    params={"name": query, "count": 1, "language": "en"},
                )
                data = resp.json()
                if not data.get("results"):
                    return None
                r = data["results"][0]
                return GeoResult(
                    name=r.get("name", query),
                    country=r.get("country"),
                    latitude=r["latitude"],
                    longitude=r["longitude"],
                )
            except Exception as exc:
                logger.warning("geocode_failed", extra={"query": query, "error": str(exc)})
                return None

    async def get_weather(self, lat: float, lon: float) -> WeatherResult:
        async with httpx.AsyncClient(timeout=15.0) as client:
            try:
                resp = await client.get(
                    f"{self.BASE}/forecast",
                    params={
                        "latitude": round(lat, 2), "longitude": round(lon, 2),
                        "hourly": "temperature_2m,relative_humidity_2m,apparent_temperature,precipitation_probability,precipitation,wind_speed_10m,wind_gusts_10m,weather_code",
                        "current": "temperature_2m,apparent_temperature,weather_code",
                        "forecast_days": 3,
                        "timezone": "auto",
                    },
                )
                resp.raise_for_status()
                data = resp.json()
            except Exception as exc:
                logger.error("weather_fetch_failed", extra={"lat": lat, "lon": lon, "error": str(exc)})
                raise RuntimeError(f"weather provider error: {exc}") from exc

        hourly = []
        h = data.get("hourly", {})
        for i, ts in enumerate(h.get("time", [])):
            hourly.append(HourlyForecast(
                time=datetime.fromisoformat(ts),
                temp=float(h["temperature_2m"][i]),
                feels_like=float(h["apparent_temperature"][i]),
                precip_prob=float(h["precipitation_probability"][i]) / 100.0,
                precip_mm=float(h["precipitation"][i]),
                wind_speed=float(h["wind_speed_10m"][i]),
                wind_gust=float(h["wind_gusts_10m"][i]),
                humidity=float(h["relative_humidity_2m"][i]),
                weather_code=int(h["weather_code"][i]),
            ))

        cur = data.get("current", {})
        return WeatherResult(
            latitude=lat, longitude=lon, location_name=None,
            hourly=hourly,
            current_temp=float(cur["temperature_2m"]) if cur else None,
            current_feels=float(cur["apparent_temperature"]) if cur else None,
            current_code=int(cur["weather_code"]) if cur else None,
        )


class MockWeatherProvider:
    name = "mock"

    async def geocode(self, query: str) -> GeoResult | None:
        return GeoResult(name=query, country=None, latitude=55.75, longitude=37.62)

    async def get_weather(self, lat: float, lon: float) -> WeatherResult:
        now = datetime.now(timezone.utc)
        hourly: list[HourlyForecast] = []
        for h in range(24):
            t = now.replace(hour=h, minute=0, second=0, microsecond=0)
            # simple sinusoidal: colder at night, warmer midday
            base = 18.0 + 7.0 * math.sin((h - 6) * math.pi / 12)
            hourly.append(HourlyForecast(
                time=t, temp=base, feels_like=base - 1.0,
                precip_prob=0.05 if 12 <= h <= 18 else 0.0,
                precip_mm=0.0, wind_speed=3.0, wind_gust=5.0,
                humidity=55.0, weather_code=2 if h < 12 else 0,
            ))
        return WeatherResult(
            latitude=lat, longitude=lon, location_name="Mock City",
            hourly=hourly, current_temp=hourly[now.hour].temp if now.hour < 24 else 18.0,
            current_feels=hourly[now.hour].feels_like if now.hour < 24 else 17.0,
            current_code=2,
        )
