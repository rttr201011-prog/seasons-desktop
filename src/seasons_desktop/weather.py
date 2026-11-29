from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

import requests

from .config import AppConfig


@dataclass
class WeatherSnapshot:
    season: str  # "winter" | "spring" | "summer" | "autumn"
    temperature_c: float
    snowfall_cm: float
    rain_mm: float
    cloud_cover: float  # 0..100
    wind_speed_kmh: float
    wind_direction_deg: float
    weather_code: int
    is_day: bool
    sunrise: datetime
    sunset: datetime
    sun_progress: float  # 0.0 at sunrise .. 1.0 at sunset, <0 or >1 at night
    sun_elevation: float  # 0.0..1.0 during day
    intensity: float  # 0.15..1.0 normalized particle density
    wind_x: float  # horizontal drift in px/s
    source: str
    fetched_at: datetime


def _determine_season(now: datetime, latitude: float, temp_c: float, snowfall: float) -> str:
    month = now.month
    southern = latitude < 0
    if southern:
        month = ((month + 5) % 12) + 1

    # Weather-aware transitions: if it's actively snowing or freezing in late autumn/early spring
    if snowfall > 0.05:
        return "winter"
    if month in (12, 1, 2):
        return "winter"
    if month in (3, 4, 5):
        if month == 3 and temp_c <= -2.0:
            return "winter"
        return "spring"
    if month in (6, 7, 8):
        return "summer"
    # 9, 10, 11
    if month == 11 and temp_c <= -1.0:
        return "winter"
    return "autumn"


def compute_sun_position(now: datetime, sunrise: datetime, sunset: datetime) -> tuple[float, float, bool]:
    total = (sunset - sunrise).total_seconds()
    if total <= 0:
        return 0.5, 0.5, True

    elapsed = (now - sunrise).total_seconds()
    progress = elapsed / total
    if 0.0 <= progress <= 1.0:
        elevation = math.sin(math.pi * progress)
        return progress, max(0.0, elevation), True

    return progress, 0.0, False


def search_cities(query: str, language: str = "ru") -> list[dict]:
    url = "https://geocoding-api.open-meteo.com/v1/search"
    resp = requests.get(
        url,
        params={"name": query, "count": 6, "language": language, "format": "json"},
        timeout=8,
    )
    resp.raise_for_status()
    return resp.json().get("results", [])


def detect_location_by_ip() -> Optional[dict]:
    try:
        resp = requests.get("https://ipapi.co/json/", timeout=6)
        resp.raise_for_status()
        data = resp.json()
        if "latitude" in data and "longitude" in data:
            return {
                "city": data.get("city") or "Unknown",
                "latitude": float(data["latitude"]),
                "longitude": float(data["longitude"]),
            }
    except Exception:
        pass
    return None


def _fetch_open_meteo(cfg: AppConfig) -> WeatherSnapshot:
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": cfg.latitude,
        "longitude": cfg.longitude,
        "current": (
            "temperature_2m,precipitation,rain,snowfall,"
            "weather_code,cloud_cover,wind_speed_10m,wind_direction_10m,is_day"
        ),
        "daily": "sunrise,sunset",
        "timezone": "auto",
        "forecast_days": 1,
    }
    resp = requests.get(url, params=params, timeout=10)
    resp.raise_for_status()
    data = resp.json()

    cur = data["current"]
    daily = data["daily"]
    now = datetime.now().astimezone()

    sunrise_str = daily["sunrise"][0]
    sunset_str = daily["sunset"][0]
    sunrise = datetime.fromisoformat(sunrise_str).replace(tzinfo=now.tzinfo)
    sunset = datetime.fromisoformat(sunset_str).replace(tzinfo=now.tzinfo)

    temp_c = float(cur.get("temperature_2m", 5.0))
    snowfall = float(cur.get("snowfall", 0.0))
    rain = float(cur.get("rain", 0.0))
    cloud_cover = float(cur.get("cloud_cover", 30.0))
    wind_speed = float(cur.get("wind_speed_10m", 8.0))
    wind_dir = float(cur.get("wind_direction_10m", 270.0))
    weather_code = int(cur.get("weather_code", 0))

    season = (
        cfg.season_mode
        if cfg.season_mode != "auto"
        else _determine_season(now, cfg.latitude, temp_c, snowfall)
    )
    sun_progress, sun_elev, is_day = compute_sun_position(now, sunrise, sunset)

    # Intensity calculation based on weather & season
    if season == "winter":
        base = 0.35 + min(0.65, snowfall * 0.45 + (cloud_cover / 100.0) * 0.25)
    elif season == "autumn":
        base = 0.30 + min(0.70, (wind_speed / 35.0) * 0.55 + (rain * 0.15))
    elif season == "spring":
        base = 0.25 + min(0.55, (wind_speed / 40.0) * 0.35 + (rain * 0.2))
    else:
        base = 0.25 + min(0.45, (1.0 - cloud_cover / 100.0) * 0.45)

    intensity = max(0.15, min(1.0, base * cfg.intensity_scale))
    # Convert wind direction & speed into gentle horizontal screen drift
    wind_rad = math.radians(wind_dir)
    wind_x = math.sin(wind_rad) * (wind_speed * 1.4)

    return WeatherSnapshot(
        season=season,
        temperature_c=temp_c,
        snowfall_cm=snowfall,
        rain_mm=rain,
        cloud_cover=cloud_cover,
        wind_speed_kmh=wind_speed,
        wind_direction_deg=wind_dir,
        weather_code=weather_code,
        is_day=is_day,
        sunrise=sunrise,
        sunset=sunset,
        sun_progress=sun_progress,
        sun_elevation=sun_elev,
        intensity=intensity,
        wind_x=wind_x,
        source="Open-Meteo",
        fetched_at=now,
    )


def _fetch_wttr(cfg: AppConfig) -> WeatherSnapshot:
    city = cfg.city or f"{cfg.latitude},{cfg.longitude}"
    resp = requests.get(f"https://wttr.in/{city}?format=j1", timeout=10)
    resp.raise_for_status()
    data = resp.json()

    cur = data["current_condition"][0]
    astro = data["weather"][0]["astronomy"][0]
    now = datetime.now().astimezone()

    temp_c = float(cur.get("temp_C", 5.0))
    precip_mm = float(cur.get("precipMM", 0.0))
    cloud_cover = float(cur.get("cloudcover", 40.0))
    wind_speed = float(cur.get("windspeedKmph", 10.0))
    wind_dir = float(cur.get("winddirDegree", 270.0))
    desc = cur.get("weatherDesc", [{}])[0].get("value", "").lower()

    snowfall = precip_mm * 0.5 if ("snow" in desc or temp_c <= 0) else 0.0
    rain = precip_mm if snowfall == 0 else 0.0

    def _parse_ampm(t_str: str) -> datetime:
        t = datetime.strptime(t_str.strip(), "%I:%M %p").time()
        return now.replace(hour=t.hour, minute=t.minute, second=0, microsecond=0)

    sunrise = _parse_ampm(astro.get("sunrise", "07:00 AM"))
    sunset = _parse_ampm(astro.get("sunset", "06:00 PM"))

    season = (
        cfg.season_mode
        if cfg.season_mode != "auto"
        else _determine_season(now, cfg.latitude, temp_c, snowfall)
    )
    sun_progress, sun_elev, is_day = compute_sun_position(now, sunrise, sunset)
    intensity = max(0.15, min(1.0, (0.35 + min(0.65, precip_mm * 0.25 + wind_speed / 50.0)) * cfg.intensity_scale))
    wind_x = math.sin(math.radians(wind_dir)) * (wind_speed * 1.4)

    return WeatherSnapshot(
        season=season,
        temperature_c=temp_c,
        snowfall_cm=snowfall,
        rain_mm=rain,
        cloud_cover=cloud_cover,
        wind_speed_kmh=wind_speed,
        wind_direction_deg=wind_dir,
        weather_code=0,
        is_day=is_day,
        sunrise=sunrise,
        sunset=sunset,
        sun_progress=sun_progress,
        sun_elevation=sun_elev,
        intensity=intensity,
        wind_x=wind_x,
        source="wttr.in",
        fetched_at=now,
    )


def fallback_snapshot(cfg: AppConfig) -> WeatherSnapshot:
    now = datetime.now().astimezone()
    sunrise = now.replace(hour=7, minute=30, second=0, microsecond=0)
    sunset = now.replace(hour=17, minute=30, second=0, microsecond=0)
    season = (
        cfg.season_mode
        if cfg.season_mode != "auto"
        else _determine_season(now, cfg.latitude, 0.0, 0.0)
    )
    sun_progress, sun_elev, is_day = compute_sun_position(now, sunrise, sunset)
    return WeatherSnapshot(
        season=season,
        temperature_c=0.0 if season == "winter" else 15.0,
        snowfall_cm=0.3 if season == "winter" else 0.0,
        rain_mm=0.0,
        cloud_cover=35.0,
        wind_speed_kmh=10.0,
        wind_direction_deg=250.0,
        weather_code=0,
        is_day=is_day,
        sunrise=sunrise,
        sunset=sunset,
        sun_progress=sun_progress,
        sun_elevation=sun_elev,
        intensity=max(0.2, min(1.0, 0.55 * cfg.intensity_scale)),
        wind_x=12.0,
        source="Offline fallback",
        fetched_at=now,
    )


def _build_snapshot(
    cfg: AppConfig,
    now: datetime,
    temp_c: float,
    snowfall: float,
    rain: float,
    cloud_cover: float,
    wind_speed: float,
    wind_dir: float,
    sunrise: datetime,
    sunset: datetime,
    source: str,
    weather_code: int = 0,
) -> WeatherSnapshot:
    season = (
        cfg.season_mode
        if cfg.season_mode != "auto"
        else _determine_season(now, cfg.latitude, temp_c, snowfall)
    )
    sun_progress, sun_elev, is_day = compute_sun_position(now, sunrise, sunset)
    if season == "winter":
        base = 0.35 + min(0.65, snowfall * 0.45 + (cloud_cover / 100.0) * 0.25)
    elif season == "autumn":
        base = 0.30 + min(0.70, (wind_speed / 35.0) * 0.55 + (rain * 0.15))
    elif season == "spring":
        base = 0.25 + min(0.55, (wind_speed / 40.0) * 0.35 + (rain * 0.2))
    else:
        base = 0.25 + min(0.45, (1.0 - cloud_cover / 100.0) * 0.45)

    intensity = max(0.15, min(1.0, base * cfg.intensity_scale))
    wind_x = math.sin(math.radians(wind_dir)) * (wind_speed * 1.4)

    return WeatherSnapshot(
        season=season,
        temperature_c=temp_c,
        snowfall_cm=snowfall,
        rain_mm=rain,
        cloud_cover=cloud_cover,
        wind_speed_kmh=wind_speed,
        wind_direction_deg=wind_dir,
        weather_code=weather_code,
        is_day=is_day,
        sunrise=sunrise,
        sunset=sunset,
        sun_progress=sun_progress,
        sun_elevation=sun_elev,
        intensity=intensity,
        wind_x=wind_x,
        source=source,
        fetched_at=now,
    )


def _fetch_yandex(cfg: AppConfig) -> WeatherSnapshot:
    if not cfg.weather_api_key.strip():
        raise ValueError("Yandex Weather API key required")
    url = "https://api.weather.yandex.ru/v2/forecast"
    resp = requests.get(
        url,
        params={"lat": cfg.latitude, "lon": cfg.longitude, "lang": "ru_RU", "limit": 1},
        headers={"X-Yandex-Weather-Key": cfg.weather_api_key.strip()},
        timeout=10,
    )
    resp.raise_for_status()
    data = resp.json()
    fact = data["fact"]
    forecast = data.get("forecasts", [{}])[0]
    now = datetime.now().astimezone()

    temp_c = float(fact.get("temp", 0.0))
    cond = str(fact.get("condition", "")).lower()
    prec_mm = float(fact.get("prec_mm", 0.0))
    snowfall = prec_mm * 0.5 if ("snow" in cond or temp_c <= 0) else 0.0
    rain = prec_mm if snowfall == 0 else 0.0
    cloud_cover = float(fact.get("cloudness", 0.5)) * 100.0
    wind_speed = float(fact.get("wind_speed", 2.0)) * 3.6

    sr_str = forecast.get("sunrise", "07:30")
    ss_str = forecast.get("sunset", "17:30")
    sr_t = datetime.strptime(sr_str, "%H:%M").time()
    ss_t = datetime.strptime(ss_str, "%H:%M").time()
    sunrise = now.replace(hour=sr_t.hour, minute=sr_t.minute, second=0, microsecond=0)
    sunset = now.replace(hour=ss_t.hour, minute=ss_t.minute, second=0, microsecond=0)

    return _build_snapshot(
        cfg, now, temp_c, snowfall, rain, cloud_cover, wind_speed, 260.0, sunrise, sunset, "Яндекс Погода"
    )


def _fetch_gismeteo(cfg: AppConfig) -> WeatherSnapshot:
    if not cfg.weather_api_key.strip():
        raise ValueError("Gismeteo API token required")
    url = "https://api.gismeteo.net/v2/weather/current/"
    resp = requests.get(
        url,
        params={"latitude": cfg.latitude, "longitude": cfg.longitude},
        headers={"X-Gismeteo-Token": cfg.weather_api_key.strip()},
        timeout=10,
    )
    resp.raise_for_status()
    item = resp.json()["response"]
    now = datetime.now().astimezone()

    temp_c = float(item["temperature"]["air"]["C"])
    prec_type = item.get("precipitation", {}).get("type", 0)
    prec_amount = float(item.get("precipitation", {}).get("amount", 0.0) or 0.0)
    snowfall = prec_amount * 0.5 if prec_type == 2 or temp_c <= 0 else 0.0
    rain = prec_amount if snowfall == 0 else 0.0
    cloud_cover = float(item.get("cloudiness", {}).get("percent", 40.0))
    wind_speed = float(item.get("wind", {}).get("speed", {}).get("m_s", 3.0)) * 3.6
    wind_dir = float(item.get("wind", {}).get("direction", {}).get("degree", 260.0) or 260.0)

    sunrise = now.replace(hour=7, minute=30, second=0, microsecond=0)
    sunset = now.replace(hour=17, minute=30, second=0, microsecond=0)
    return _build_snapshot(
        cfg, now, temp_c, snowfall, rain, cloud_cover, wind_speed, wind_dir, sunrise, sunset, "Gismeteo"
    )


def _fetch_openweather(cfg: AppConfig) -> WeatherSnapshot:
    if not cfg.weather_api_key.strip():
        raise ValueError("OpenWeatherMap API key required")
    url = "https://api.openweathermap.org/data/2.5/weather"
    resp = requests.get(
        url,
        params={
            "lat": cfg.latitude,
            "lon": cfg.longitude,
            "appid": cfg.weather_api_key.strip(),
            "units": "metric",
            "lang": "ru",
        },
        timeout=10,
    )
    resp.raise_for_status()
    data = resp.json()
    now = datetime.now().astimezone()

    temp_c = float(data["main"]["temp"])
    snowfall = float(data.get("snow", {}).get("1h", 0.0)) * 0.5
    rain = float(data.get("rain", {}).get("1h", 0.0))
    cloud_cover = float(data.get("clouds", {}).get("all", 30.0))
    wind_speed = float(data.get("wind", {}).get("speed", 3.0)) * 3.6
    wind_dir = float(data.get("wind", {}).get("deg", 260.0))
    sunrise = datetime.fromtimestamp(data["sys"]["sunrise"], tz=now.tzinfo)
    sunset = datetime.fromtimestamp(data["sys"]["sunset"], tz=now.tzinfo)

    return _build_snapshot(
        cfg, now, temp_c, snowfall, rain, cloud_cover, wind_speed, wind_dir, sunrise, sunset, "OpenWeatherMap"
    )


def fetch_weather(cfg: AppConfig) -> WeatherSnapshot:
    providers = {
        "open-meteo": _fetch_open_meteo,
        "wttr": _fetch_wttr,
        "yandex": _fetch_yandex,
        "gismeteo": _fetch_gismeteo,
        "openweather": _fetch_openweather,
    }
    primary = providers.get(cfg.weather_provider, _fetch_open_meteo)
    try:
        return primary(cfg)
    except Exception:
        for fallback_fn in (_fetch_open_meteo, _fetch_wttr):
            if fallback_fn is primary:
                continue
            try:
                return fallback_fn(cfg)
            except Exception:
                continue
        return fallback_snapshot(cfg)
