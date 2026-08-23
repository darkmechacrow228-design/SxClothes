from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class HourlyForecast:
    time: datetime
    temp: float
    feels_like: float
    precip_prob: float  # 0..1
    precip_mm: float
    wind_speed: float
    wind_gust: float
    humidity: float
    weather_code: int  # WMO code

    @property
    def condition_label(self) -> str:
        CODES = {
            0: "clear", 1: "mainly clear", 2: "partly cloudy", 3: "overcast",
            45: "foggy", 48: "foggy",
            51: "light drizzle", 53: "drizzle", 55: "heavy drizzle",
            61: "light rain", 63: "rain", 65: "heavy rain",
            66: "freezing rain", 67: "heavy freezing rain",
            71: "light snow", 73: "snow", 75: "heavy snow",
            77: "snow grains",
            80: "light showers", 81: "showers", 82: "heavy showers",
            85: "light snow showers", 86: "snow showers",
            95: "thunderstorm", 96: "thunderstorm with hail", 99: "thunderstorm with heavy hail",
        }
        return CODES.get(self.weather_code, "unknown")

    @property
    def has_rain(self) -> bool:
        return self.precip_prob > 0.3 or self.weather_code in (51, 53, 55, 61, 63, 65, 66, 67, 80, 81, 82, 95, 96, 99)

    @property
    def has_snow(self) -> bool:
        return self.weather_code in (71, 73, 75, 77, 85, 86)


@dataclass
class WeatherResult:
    latitude: float
    longitude: float
    location_name: str | None
    hourly: list[HourlyForecast] = field(default_factory=list)
    current_temp: float | None = None
    current_feels: float | None = None
    current_code: int | None = None

    @property
    def temp_range(self) -> tuple[float, float]:
        if not self.hourly:
            return (0.0, 0.0)
        temps = [h.temp for h in self.hourly]
        return (min(temps), max(temps))

    def window(self, start_hour: int, duration_hours: int) -> list[HourlyForecast]:
        result = [h for h in self.hourly if start_hour <= h.time.hour < start_hour + duration_hours]
        return result or self.hourly[:duration_hours]

    def snapshot_dict(self) -> dict:
        """Serialize for storage alongside outfit history (spec §38)."""
        return {
            "lat": self.latitude, "lon": self.longitude,
            "location_name": self.location_name,
            "current_temp": self.current_temp,
            "current_feels": self.current_feels,
            "temp_min": self.temp_range[0],
            "temp_max": self.temp_range[1],
            "hourly": [
                {"time": h.time.isoformat(), "temp": h.temp, "feels": h.feels_like,
                 "precip_prob": h.precip_prob, "wind": h.wind_speed, "code": h.weather_code}
                for h in self.hourly[:24]
            ],
        }


@dataclass
class GeoResult:
    name: str
    country: str | None
    latitude: float
    longitude: float
