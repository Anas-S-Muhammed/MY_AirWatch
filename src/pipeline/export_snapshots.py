"""Export API-shaped static snapshots for production (Vercel) deployment.

Production serves the frontend as static files with no always-on API, so the
scheduled pipeline publishes the exact JSON payloads the FastAPI derivations
produce. The frontend snapshot mode (frontend/src/lib/api.ts) reads these
files when no live API origin is configured; local development and Docker
continue to use the live FastAPI server. Snapshot generation therefore reuses
the API layer's own functions instead of reimplementing metrics.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app import api as api_module
from src.settings import ROOT


def _write_json(output_dir: Path, name: str, payload: Any) -> None:
    target = output_dir / name
    tmp_target = output_dir / f"{name}.tmp"
    tmp_target.write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":"), default=str),
        encoding="utf-8",
    )
    tmp_target.replace(target)


def export_snapshots(output_dir: Path) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)

    overview = api_module.overview()
    _write_json(output_dir, "overview.json", overview)
    _write_json(output_dir, "data-health.json", api_module.data_health())
    _write_json(output_dir, "episodes.json", api_module.get_episodes(limit=10000))
    _write_json(output_dir, "model-evaluation.json", api_module.model_evaluation())
    _write_json(output_dir, "weather-latest.json", api_module.weather_latest(limit=1000))

    location_ids = [loc["location_id"] for loc in overview["locations"]]
    for location_id in location_ids:
        history = api_module.air_history(
            location_id=location_id, pollutant=None, days=93, limit=20000
        )
        _write_json(output_dir, f"history-{location_id}.json", history)
        weather = api_module.weather_history(location_id=location_id, days=93, limit=20000)
        # Only what the trend chart draws, to keep the committed files small.
        chart_fields = ("observed_at", "location_id", "temperature_c", "humidity_pct",
                        "precipitation_mm")
        _write_json(
            output_dir,
            f"weather-history-{location_id}.json",
            [{key: row.get(key) for key in chart_fields} for row in weather],
        )

    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": "MY AirWatch pipeline snapshot export (src.pipeline.export_snapshots)",
        "locations": location_ids,
        "files": [
            "overview.json",
            "data-health.json",
            "episodes.json",
            "model-evaluation.json",
            "weather-latest.json",
            *[f"history-{loc}.json" for loc in location_ids],
            *[f"weather-history-{loc}.json" for loc in location_ids],
        ],
    }
    _write_json(output_dir, "manifest.json", manifest)
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export static API snapshots.")
    parser.add_argument(
        "--output",
        default=str(ROOT / "frontend" / "public" / "data" / "snapshots"),
        help="snapshot output directory",
    )
    args = parser.parse_args(argv)
    manifest = export_snapshots(Path(args.output))
    print(json.dumps(manifest, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
