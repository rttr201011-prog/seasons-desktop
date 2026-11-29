from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass
class AppConfig:
    city: str = "Moscow"
    latitude: float = 55.7558
    longitude: float = 37.6173
    weather_provider: str = "open-meteo"  # "open-meteo" | "wttr" | "yandex" | "gismeteo" | "openweather"
    weather_api_key: str = ""
    sync_interval_minutes: int = 20
    season_mode: str = "auto"  # "auto" | "winter" | "spring" | "summer" | "autumn"
    intensity_scale: float = 1.0
    show_sun: bool = True
    show_snowplow: bool = True
    enable_icon_snow: bool = True
    sun_behind_icons: bool = True
    autostart: bool = False
    configured: bool = False


def get_config_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
        return base / "SeasonsDesktop"
    base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "seasons-desktop"


def get_config_path() -> Path:
    return get_config_dir() / "config.json"


def load_config() -> AppConfig:
    path = get_config_path()
    if not path.exists():
        cfg = AppConfig()
        save_config(cfg)
        return cfg
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        valid = {k: v for k, v in data.items() if k in AppConfig.__dataclass_fields__}
        return AppConfig(**valid)
    except Exception:
        return AppConfig()


def save_config(cfg: AppConfig) -> None:
    path = get_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(asdict(cfg), indent=2, ensure_ascii=False), encoding="utf-8")
