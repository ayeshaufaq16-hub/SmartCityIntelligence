"""Validate the four generated datasets: schema, counts, keys, ranges, and a quick sanity
check that the intended cross-domain relationships exist."""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "datasets"

SCHEMAS = {
    "traffic": ["area_id", "area_name", "timestamp", "vehicle_count", "average_speed", "congestion_level"],
    "pollution": ["area_id", "area_name", "timestamp", "pm25", "pm10", "no2", "aqi", "air_quality"],
    "weather": ["area_id", "area_name", "timestamp", "temperature", "humidity", "wind_speed", "rainfall"],
    "energy": ["area_id", "area_name", "timestamp", "energy_consumption", "demand_level"],
}
RANGES = {"vehicle_count": (0, 5000), "average_speed": (0, 120), "pm25": (0, 1000), "pm10": (0, 1500),
          "no2": (0, 400), "aqi": (0, 500), "temperature": (-5, 50), "humidity": (0, 100),
          "wind_speed": (0, 40), "rainfall": (0, 200), "energy_consumption": (0, 500)}


def main() -> int:
    ok = True
    dfs = {}
    for name, cols in SCHEMAS.items():
        df = pd.read_csv(D / f"{name}.csv")
        dfs[name] = df
        errs = []
        if list(df.columns) != cols:
            errs.append(f"columns {list(df.columns)}")
        if len(df) != 43_800:
            errs.append(f"rows={len(df)}")
        if df.duplicated(["area_id", "timestamp"]).any():
            errs.append("duplicate keys")
        for c, (lo, hi) in RANGES.items():
            if c in df and ((df[c] < lo) | (df[c] > hi)).any():
                errs.append(f"{c} out of range")
        miss = int(df.isna().sum().sum())
        status = "OK " if not errs else "ERR"
        ok &= not errs
        print(f"[{status}] {name:<10} rows={len(df):,} areas={df.area_id.nunique()} missing={miss} {'; '.join(errs)}")

    k = ["area_id", "timestamp"]
    j = dfs["traffic"]
    for other in ("pollution", "weather", "energy"):
        j = j.merge(dfs[other].drop(columns="area_name"), on=k)
    print(f"\nJoined rows: {len(j):,}")
    print("Cross-domain correlations (Pearson r):")
    for a, b in [("vehicle_count", "no2"), ("vehicle_count", "pm25"), ("temperature", "energy_consumption"),
                 ("rainfall", "average_speed"), ("wind_speed", "pm25")]:
        print(f"  {a:>14} vs {b:<20} r = {j[a].corr(j[b]):+.3f}")
    print("\nMonthly mean PM2.5:", j.groupby(pd.to_datetime(j.timestamp).dt.month).pm25.mean().round(0).tolist())
    print("ALL CHECKS PASSED" if ok else "VALIDATION FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
