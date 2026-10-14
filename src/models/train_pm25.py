from pathlib import Path
import json
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import TimeSeriesSplit
from ..settings import ROOT, thresholds
from ..storage import connect

def main():
    con=connect(); df=con.execute("SELECT * FROM daily_location_summary WHERE pm25_mean IS NOT NULL ORDER BY day").df(); con.close()
    out=ROOT/"reports/models"; out.mkdir(parents=True, exist_ok=True)
    if len(df)<30 or df["pm25_mean"].nunique()<2:
        report={"model_status":"insufficient_history","rows":len(df)}; (out/"pm25_evaluation.json").write_text(json.dumps(report,indent=2)); print(json.dumps(report,indent=2)); return
    df["target"]=(df["pm25_mean"]>=thresholds()["pollutants"]["pm25"]["unhealthy"]).astype(int)
    features=[c for c in ["pm25_mean","pm25_max","pm10_mean","precipitation_mm","coverage_pct"] if c in df]
    X=df[features].fillna(0); y=df["target"]
    split=max(1,int(len(df)*.8)); model=HistGradientBoostingClassifier(random_state=42); model.fit(X.iloc[:split], y.iloc[:split]); pred=model.predict(X.iloc[split:]); report={"model_status":"evaluated","rows":len(df),"features":features,"accuracy":float(accuracy_score(y.iloc[split:],pred)),"f1":float(f1_score(y.iloc[split:],pred,zero_division=0)),"evaluation":"time-ordered holdout"}; (out/"pm25_evaluation.json").write_text(json.dumps(report,indent=2)); print(json.dumps(report,indent=2))
if __name__ == "__main__": main()
