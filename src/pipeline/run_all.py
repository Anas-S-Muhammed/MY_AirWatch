from datetime import datetime, timezone
from pathlib import Path
import argparse, json, uuid
import pandas as pd
from ..settings import ROOT, database_path
from ..storage import connect, write_df
from ..ingestion.open_meteo_air_quality import fetch as fetch_air
from ..ingestion.open_meteo import fetch as fetch_weather
from ..validation import validate_air, validate_weather
from ..marts import build

def main():
    parser=argparse.ArgumentParser(); parser.add_argument("--days", type=int, default=2); parser.add_argument("--as-of", default=None); args=parser.parse_args()
    run_id=str(uuid.uuid4()); started=pd.Timestamp.now(tz="UTC")
    con=connect(); warnings=[]; records=0
    try:
        air, h1=fetch_air(run_id, args.days); weather, h2=fetch_weather(run_id, args.days)
        bronze_day=started.strftime("%Y-%m-%d")
        for source, frame in [("air_quality", air), ("weather", weather)]:
            if not frame.empty:
                target=ROOT / "data/bronze" / source / f"ingested_date={bronze_day}"
                target.mkdir(parents=True, exist_ok=True)
                frame.to_csv(target / f"run_id={run_id}.csv", index=False)
        air,w=validate_air(air); warnings+=w; weather,w=validate_weather(weather); warnings+=w
        for df, table in [(air,"air_quality_measurements"),(weather,"weather_measurements"),(pd.concat([h1,h2], ignore_index=True),"source_health")]:
            if not df.empty:
                try: write_df(con, table, df)
                except Exception: pass
        records=len(air)+len(weather); gold=build(con, run_id)
        status="success" if records else "warning"
        error=None
    except Exception as exc:
        status="failed"; error=str(exc); gold={}
    finished=pd.Timestamp.now(tz="UTC")
    con.execute("INSERT OR REPLACE INTO pipeline_runs VALUES (?,?,?,?,?,?,?,?,?)", [run_id, started, finished, status, "incremental", records, 0, len(warnings), error])
    con.close()
    report={"run_id":run_id,"started_at":str(started),"finished_at":str(finished),"status":status,"records_fetched":records,"warnings":warnings,"gold":gold,"error":error}
    p=ROOT/"reports/runs"; p.mkdir(parents=True, exist_ok=True); (p/f"{run_id}.json").write_text(json.dumps(report, indent=2, default=str))
    print(json.dumps(report, indent=2, default=str))
    return 0 if status != "failed" else 1

if __name__ == "__main__": raise SystemExit(main())
