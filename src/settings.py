from dataclasses import dataclass
from pathlib import Path
import os
import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

@dataclass(frozen=True)
class Location:
    id: str
    name: str
    latitude: float
    longitude: float

def locations():
    raw = yaml.safe_load((ROOT / "config/locations.yml").read_text())
    return [Location(**x) for x in raw["locations"]]

def thresholds():
    return yaml.safe_load((ROOT / "config/thresholds.yml").read_text())

def database_path():
    return ROOT / os.getenv("DATABASE_PATH", "data/warehouse/my_airwatch.duckdb")
