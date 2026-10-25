# DEPRECATED: legacy Streamlit prototype. The primary dashboard is frontend/.
import duckdb
import streamlit as st

from src.settings import database_path

st.set_page_config(page_title="MY AirWatch", page_icon="🌏", layout="wide")
st.title("MY AirWatch")
st.caption("Malaysia Air Quality and Weather Intelligence Platform")

def q(sql):
    con=duckdb.connect(str(database_path()), read_only=True)
    try: return con.execute(sql).df()
    finally: con.close()

try:
    latest=q("SELECT * FROM latest_location_status ORDER BY location_name")
    daily=q("SELECT * FROM daily_location_summary ORDER BY day")
    runs=q("SELECT * FROM pipeline_runs ORDER BY started_at DESC LIMIT 10")
except Exception as exc:  # noqa: BLE001
    st.error(f"Run the pipeline first: {exc}"); st.stop()

if latest.empty:
    st.warning("No latest observations are available. Run `python -m src.pipeline.run_all` and refresh."); st.stop()

st.sidebar.header("Filters")
locations=sorted(latest.location_name.dropna().unique())
selected=st.sidebar.multiselect("Locations", locations, default=locations[:4])
view=latest[latest.location_name.isin(selected)] if selected else latest
c1,c2,c3,c4=st.columns(4)
c1.metric("Locations reporting", len(view))
c2.metric("Median PM2.5", f"{view.pm25.median():.1f}" if view.pm25.notna().any() else "n/a")
c3.metric("Highest PM2.5", f"{view.pm25.max():.1f}" if view.pm25.notna().any() else "n/a")
c4.metric("Healthy/known locations", int((view.status.isin(["good","advisory"])).sum()))

st.subheader("Latest location status")
st.dataframe(view[[c for c in ["location_name","pm25","pm10","temperature_c","precipitation_mm","coverage_pct","latest_observed_at","status"] if c in view]], use_container_width=True, hide_index=True)

st.subheader("Daily PM2.5 trend")
d=daily[daily.location_name.isin(selected)] if selected else daily
if not d.empty:
    chart=d.pivot_table(index="day", columns="location_name", values="pm25_mean", aggfunc="mean")
    st.line_chart(chart)

st.subheader("Data health")
if not runs.empty:
    st.dataframe(runs[[c for c in ["run_id","started_at","status","records_fetched","warning_count","error_message"] if c in runs]], use_container_width=True, hide_index=True)
st.caption("Pollutant values are observations from available sources. Weather relationships are descriptive associations, not causal conclusions.")
