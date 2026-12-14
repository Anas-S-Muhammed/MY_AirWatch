from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
# Load .env if present, but do not override existing environment variables
load_dotenv(ROOT / ".env", override=False)


@dataclass(frozen=True)
class Location:
    id: str
    name: str
    latitude: float
    longitude: float


@lru_cache(maxsize=1)
def locations_load() -> tuple[Location, ...]:
    raw = yaml.safe_load((ROOT / "config/locations.yml").read_text(encoding="utf-8"))
    return tuple(Location(**x) for x in raw["locations"])


def locations() -> list[Location]:
    return list(locations_load())


@lru_cache(maxsize=1)
def thresholds_load() -> dict:
    return yaml.safe_load((ROOT / "config/thresholds.yml").read_text(encoding="utf-8"))


def thresholds() -> dict:
    return thresholds_load()


def app_env() -> str:
    env = os.getenv("APP_ENV", "development").strip().lower()
    if env not in ("development", "test", "production", "staging"):
        raise ValueError(
            f"Unknown APP_ENV '{env}'. Expected one of: development, test, production, staging."
        )
    return env


def database_path() -> Path:
    raw = os.getenv("DATABASE_PATH", "data/warehouse/my_airwatch.duckdb").strip()
    p = Path(raw)
    if p.is_absolute():
        return p
    return ROOT / p


def cors_allowed_origins() -> list[str]:
    raw = os.getenv("CORS_ALLOWED_ORIGINS", "")
    if raw.strip():
        origins = [item.strip() for item in raw.split(",") if item.strip()]
    else:
        if app_env() in ("production", "staging"):
            # In production, require explicit configured origins
            origins = []
        else:
            origins = [
                "http://localhost:3000",
                "http://localhost:5173",
                "http://127.0.0.1:3000",
                "http://127.0.0.1:5173",
            ]

    # Validate origins in production
    if app_env() in ("production", "staging"):
        for origin in origins:
            if origin == "*":
                raise ValueError(
                    "Wildcard '*' CORS origin is not permitted in production."
                )
            parsed = urlparse(origin)
            if parsed.scheme not in ("https", "http"):
                raise ValueError(f"Invalid CORS origin scheme: {origin}")
            if not parsed.netloc:
                raise ValueError(f"Invalid CORS origin host: {origin}")
            if parsed.username or parsed.password:
                raise ValueError(f"CORS origin must not contain credentials: {origin}")

    return origins


# Allowlist for Open-Meteo providers
DEFAULT_ALLOWED_PROVIDER_HOSTS = frozenset({
    "api.open-meteo.com",
    "air-quality-api.open-meteo.com",
    "localhost",
    "127.0.0.1",
})


def validate_provider_url(url: str, param_name: str) -> str:
    parsed = urlparse(url)
    if not parsed.scheme or not parsed.netloc:
        raise ValueError(f"{param_name} must be a valid URL with scheme and host: {url}")
    if parsed.username or parsed.password:
        raise ValueError(f"{param_name} must not contain embedded credentials")

    if app_env() in ("production", "staging"):
        if parsed.scheme != "https":
            raise ValueError(f"{param_name} must use HTTPS in production: {url}")
        host = parsed.hostname.lower() if parsed.hostname else ""
        if host not in ("api.open-meteo.com", "air-quality-api.open-meteo.com"):
            raise ValueError(
                f"{param_name} host '{host}' is not in the allowed provider host allowlist."
            )
    else:
        if parsed.scheme not in ("https", "http"):
            raise ValueError(f"{param_name} scheme must be http or https: {url}")
        host = parsed.hostname.lower() if parsed.hostname else ""
        if host not in DEFAULT_ALLOWED_PROVIDER_HOSTS:
            raise ValueError(
                f"{param_name} host '{host}' is not in the allowed provider host allowlist."
            )

    return url


def open_meteo_air_url() -> str:
    raw = os.getenv(
        "OPEN_METEO_AIR_URL",
        "https://air-quality-api.open-meteo.com/v1/air-quality",
    ).strip()
    return validate_provider_url(raw, "OPEN_METEO_AIR_URL")


def open_meteo_base_url() -> str:
    raw = os.getenv(
        "OPEN_METEO_BASE_URL",
        "https://api.open-meteo.com/v1/forecast",
    ).strip()
    return validate_provider_url(raw, "OPEN_METEO_BASE_URL")


def request_timeout_seconds() -> float:
    try:
        val = float(os.getenv("REQUEST_TIMEOUT_SECONDS", "20.0"))
        return max(1.0, min(120.0, val))
    except ValueError:
        return 20.0


def max_retries() -> int:
    try:
        val = int(os.getenv("MAX_RETRIES", "3"))
        return max(0, min(10, val))
    except ValueError:
        return 3


def max_request_wall_clock_seconds() -> float:
    try:
        val = float(os.getenv("MAX_REQUEST_WALL_CLOCK_SECONDS", "60.0"))
        return max(5.0, min(300.0, val))
    except ValueError:
        return 60.0


def request_delay_seconds() -> float:
    try:
        val = float(os.getenv("REQUEST_DELAY_SECONDS", "0.05"))
        return max(0.0, min(5.0, val))
    except ValueError:
        return 0.05


def bronze_retention_days() -> int:
    try:
        return max(1, min(365, int(os.getenv("BRONZE_RETENTION_DAYS", "30"))))
    except ValueError:
        return 30


def run_report_retention_days() -> int:
    try:
        return max(1, min(365, int(os.getenv("RUN_REPORT_RETENTION_DAYS", "30"))))
    except ValueError:
        return 30
