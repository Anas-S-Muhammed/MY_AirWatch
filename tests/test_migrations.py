from __future__ import annotations

import duckdb

from src import storage


def test_schema_migration_preserves_old_records_and_is_idempotent(tmp_path, monkeypatch):
    db_file = tmp_path / "legacy.duckdb"
    monkeypatch.setattr(storage, "database_path", lambda: db_file)

    # Bootstrap legacy version 1 database directly
    con = duckdb.connect(str(db_file))
    con.execute("""
        CREATE TABLE schema_migrations (
            version INTEGER PRIMARY KEY,
            applied_at TIMESTAMPTZ NOT NULL,
            description VARCHAR NOT NULL
        )
    """)
    con.execute("""
        CREATE TABLE pipeline_runs (
            run_id VARCHAR PRIMARY KEY,
            started_at TIMESTAMPTZ,
            finished_at TIMESTAMPTZ,
            status VARCHAR,
            mode VARCHAR,
            records_fetched BIGINT DEFAULT 0,
            records_rejected BIGINT DEFAULT 0,
            warning_count BIGINT DEFAULT 0,
            error_message VARCHAR
        )
    """)
    con.execute("""
        CREATE TABLE pollution_episodes (
            episode_id VARCHAR,
            location_id VARCHAR,
            location_name VARCHAR,
            started_at TIMESTAMPTZ,
            ended_at TIMESTAMPTZ,
            duration_hours BIGINT,
            peak_pm25 DOUBLE,
            severity VARCHAR,
            is_active BOOLEAN,
            run_id VARCHAR
        )
    """)
    con.execute(
        "INSERT INTO schema_migrations VALUES (1, CURRENT_TIMESTAMP, 'Base schema v1')"
    )
    con.execute(
        "INSERT INTO pipeline_runs (run_id, status) VALUES ('legacy-run-1', 'success')"
    )
    con.execute(
        "INSERT INTO pollution_episodes (episode_id, duration_hours, peak_pm25) VALUES ('ep-1', 4, 45.0)"
    )
    con.close()

    # Now connect using storage.connect() which runs migrations
    upgraded_con = storage.connect(read_only=False)
    try:
        # 1. Assert old records remain intact
        runs = upgraded_con.execute("SELECT run_id, status FROM pipeline_runs").fetchall()
        assert len(runs) == 1
        assert runs[0] == ("legacy-run-1", "success")

        episodes = upgraded_con.execute(
            "SELECT episode_id, duration_hours, peak_pm25 FROM pollution_episodes"
        ).fetchall()
        assert len(episodes) == 1
        assert episodes[0] == ("ep-1", 4, 45.0)

        # 2. Assert new columns exist
        run_cols = [r[1] for r in upgraded_con.execute("PRAGMA table_info('pipeline_runs')").fetchall()]
        assert "duration_seconds" in run_cols

        ep_cols = [r[1] for r in upgraded_con.execute("PRAGMA table_info('pollution_episodes')").fetchall()]
        assert "observation_count" in ep_cols
        assert "elapsed_hours" in ep_cols

        # 3. Assert schema_migrations shows version 3
        max_ver = upgraded_con.execute("SELECT MAX(version) FROM schema_migrations").fetchone()[0]
        assert max_ver == 3

        # 4. Assert schema_migrations table is present and re-running is idempotent
        storage.run_migrations(upgraded_con)
        max_ver_again = upgraded_con.execute("SELECT MAX(version) FROM schema_migrations").fetchone()[0]
        assert max_ver_again == 3
    finally:
        upgraded_con.close()
