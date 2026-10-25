from ..storage import connect


def main():
    con=connect()
    for table in ["pipeline_runs","source_health","air_quality_measurements","weather_measurements"]:
        try: print(table, con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
        except Exception as exc:  # noqa: BLE001
            print(table, "unavailable", exc)
    con.close()
if __name__ == "__main__": main()
