"""
SmartCity IQ - Synthetic dataset generator
==========================================

Generates four hourly datasets (traffic, pollution, weather, energy) for five
Lahore areas for the full year 2025:

    8,760 hours x 5 areas = 43,800 records per dataset
    4 datasets            = 175,200 records in total

IMPORTANT: All values are SIMULATED. They are modelled on publicly known
patterns of Lahore (hot summers, July-August monsoon, November-January smog
season, morning/evening rush hours, Friday prayer dip, Sunday weekend) but
they are NOT real measurements.

The datasets are deliberately cross-correlated so that the analytics layer can
discover genuine relationships:

    weather  -> traffic   (rain lowers speed and raises congestion)
    traffic  -> pollution (vehicles add NO2 and PM2.5)
    weather  -> pollution (wind disperses, rain washes out, winter inversions trap)
    weather  -> energy    (heat drives air-conditioning load)

A small number of anomalies are injected and written to a separate
ground-truth file so the anomaly detector can be evaluated honestly. A tiny
fraction of missing values is also injected so the Spark cleaning stage has
real work to do and the data quality report is meaningful.

Usage:
    python data_generation/generate_datasets.py [--seed 42]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "datasets"

# ---------------------------------------------------------------------------
# Area definitions. Coordinates are approximate neighbourhood centroids
# (not sensor locations). Multipliers describe each area's character.
# ---------------------------------------------------------------------------
AREAS = [
    # id,   name,         lat,     lon,     traffic, energy, pollution
    ("A01", "Gulberg",    31.5120, 74.3440, 1.30,    1.35,   1.10),  # commercial hub
    ("A02", "Johar Town", 31.4697, 74.2728, 1.10,    1.05,   1.05),  # dense residential + commercial
    ("A03", "DHA",        31.4730, 74.4060, 0.95,    1.25,   0.90),  # affluent, high AC usage, greener
    ("A04", "Model Town", 31.4838, 74.3260, 0.85,    0.90,   0.95),  # older residential, leafy
    ("A05", "Wapda Town", 31.4337, 74.2654, 0.75,    0.80,   1.00),  # suburban residential
]

# Lahore-like monthly climate normals (index 0 = January)
MONTH_TEMP_MEAN = np.array([13.0, 16.5, 21.5, 27.5, 32.0, 34.0, 31.5, 30.5, 29.5, 25.5, 19.5, 14.5])
MONTH_TEMP_SWING = np.array([5.5, 6.0, 6.5, 7.0, 7.0, 6.0, 4.5, 4.0, 5.0, 6.5, 7.0, 6.0])  # diurnal half-range
MONTH_HUMIDITY = np.array([72, 65, 55, 40, 35, 45, 75, 80, 70, 60, 65, 72], dtype=float)
MONTH_RAIN_PROB = np.array([0.015, 0.025, 0.025, 0.015, 0.015, 0.04, 0.14, 0.13, 0.05, 0.008, 0.004, 0.008])
MONTH_RAIN_MEAN = np.array([2.0, 2.5, 2.5, 2.0, 2.5, 4.0, 7.0, 6.5, 4.5, 2.0, 1.5, 1.5])  # mm/h when raining
# Winter inversion / crop-burning smog season baseline PM2.5 (ug/m3)
MONTH_PM25_BASE = np.array([150, 105, 70, 55, 55, 45, 30, 28, 40, 85, 190, 175], dtype=float)
MONTH_WIND = np.array([2.2, 2.8, 3.2, 3.6, 3.8, 4.0, 3.6, 3.0, 2.6, 2.0, 1.6, 1.8])

# Hourly traffic profile (0-23): morning peak ~8-9, evening peak ~17-19
TRAFFIC_HOURLY = np.array([
    0.18, 0.12, 0.09, 0.08, 0.10, 0.20, 0.42, 0.72, 0.95, 0.92, 0.78, 0.72,
    0.75, 0.74, 0.72, 0.78, 0.88, 0.98, 1.00, 0.90, 0.75, 0.60, 0.45, 0.30,
])
# Hourly residential/commercial energy profile
ENERGY_HOURLY = np.array([
    0.62, 0.58, 0.55, 0.54, 0.55, 0.60, 0.68, 0.76, 0.84, 0.90, 0.94, 0.97,
    0.99, 1.00, 0.99, 0.97, 0.95, 0.96, 0.99, 1.00, 0.96, 0.88, 0.78, 0.68,
])

BASE_VEHICLES = 900      # vehicles/hour at peak for multiplier 1.0
FREE_FLOW_SPEED = 62.0   # km/h
BASE_ENERGY = 42.0       # MWh/hour at peak for multiplier 1.0


def aqi_from_pm25(pm25: np.ndarray) -> np.ndarray:
    """US EPA AQI from PM2.5 using the 2024 breakpoints (linear interpolation).

    Note: the official EPA method uses 24-hour averages; here it is applied to
    hourly concentrations as a documented simplification ("NowCast-like").
    """
    bp = [
        (0.0, 9.0, 0, 50), (9.1, 35.4, 51, 100), (35.5, 55.4, 101, 150),
        (55.5, 125.4, 151, 200), (125.5, 225.4, 201, 300), (225.5, 325.4, 301, 500),
    ]
    c = np.clip(np.floor(pm25 * 10) / 10, 0, 325.4)
    out = np.zeros_like(c)
    for lo, hi, ilo, ihi in bp:
        m = (c >= lo) & (c <= hi + 0.0999)
        out[m] = (ihi - ilo) / (hi - lo) * (c[m] - lo) + ilo
    return np.round(np.clip(out, 0, 500)).astype(int)


def aqi_category(aqi: np.ndarray) -> np.ndarray:
    return np.select(
        [aqi <= 50, aqi <= 100, aqi <= 150, aqi <= 200, aqi <= 300],
        ["Good", "Moderate", "Unhealthy for Sensitive Groups", "Unhealthy", "Very Unhealthy"],
        default="Hazardous",
    )


def smooth_noise(rng: np.random.Generator, n: int, sigma: float, rho: float) -> np.ndarray:
    """AR(1) noise so that consecutive hours are correlated (realistic persistence)."""
    e = rng.normal(0, sigma * np.sqrt(1 - rho**2), n)
    x = np.empty(n)
    x[0] = rng.normal(0, sigma)
    for i in range(1, n):
        x[i] = rho * x[i - 1] + e[i]
    return x


def generate(seed: int) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    ts = pd.date_range("2025-01-01 00:00:00", "2025-12-31 23:00:00", freq="h")
    n = len(ts)
    month = ts.month.values - 1
    hour = ts.hour.values
    dow = ts.day_of_week.values  # Monday=0 ... Sunday=6
    doy = ts.day_of_year.values

    # City-wide weather drivers shared by all areas (weather is regional)
    city_temp_noise = smooth_noise(rng, n, 1.8, 0.97)
    city_wind_noise = smooth_noise(rng, n, 0.9, 0.90)
    # Rain events: start probabilistically, persist a few hours
    rain = np.zeros(n)
    i = 0
    while i < n:
        if rng.random() < MONTH_RAIN_PROB[month[i]] / 3.0:
            dur = int(rng.integers(1, 7))
            intensity = rng.gamma(2.0, MONTH_RAIN_MEAN[month[i]] / 2.0)
            for j in range(i, min(n, i + dur)):
                rain[j] = max(0.0, intensity * rng.uniform(0.5, 1.3))
            i += dur
        else:
            i += 1
    city_rain = np.round(rain, 1)

    # Public holiday-ish low traffic days (Eid ul Fitr ~Mar 31-Apr 2, Eid ul Adha ~Jun 7-9 2025)
    holiday = np.isin(ts.strftime("%m-%d"), ["03-31", "04-01", "04-02", "06-07", "06-08", "06-09", "08-14", "12-25"])

    frames = {"traffic": [], "pollution": [], "weather": [], "energy": []}
    anomalies = []

    for area_id, name, lat, lon, t_mult, e_mult, p_mult in AREAS:
        # ---------------- WEATHER ----------------
        diurnal = -np.cos((hour - 3) / 24 * 2 * np.pi)  # min ~3am... peak ~3pm
        temperature = MONTH_TEMP_MEAN[month] + MONTH_TEMP_SWING[month] * diurnal + city_temp_noise
        temperature += rng.normal(0, 0.4, n) + (0.6 if name == "Gulberg" else 0.0)  # urban heat island
        temperature -= np.minimum(city_rain, 10) * 0.35  # rain cools
        humidity = MONTH_HUMIDITY[month] - 12 * diurnal + city_rain * 2.5 + rng.normal(0, 4, n)
        humidity = np.clip(humidity, 12, 100)
        wind = np.clip(MONTH_WIND[month] + 0.8 * diurnal + city_wind_noise + rng.normal(0, 0.3, n), 0.2, 14)
        rainfall = np.clip(city_rain + np.where(city_rain > 0, rng.normal(0, 0.4, n), 0), 0, None)

        # ---------------- TRAFFIC ----------------
        day_factor = np.where(dow == 6, 0.62, np.where(dow == 5, 0.93, 1.0))  # Sunday off, Saturday lighter
        friday_prayer = (dow == 4) & np.isin(hour, [13, 14])
        day_factor = np.where(friday_prayer, day_factor * 0.70, day_factor)
        day_factor = np.where(holiday, day_factor * 0.55, day_factor)
        rain_effect = 1.0 - np.minimum(rainfall, 15) * 0.012  # fewer trips in heavy rain
        traffic_noise = 1 + smooth_noise(rng, n, 0.06, 0.8)
        vehicles = BASE_VEHICLES * t_mult * TRAFFIC_HOURLY[hour] * day_factor * rain_effect * traffic_noise
        vehicles = np.clip(np.round(vehicles + rng.normal(0, 12, n)), 5, None)

        # Road capacity sits below rush-hour demand, so peaks congest (as on Lahore's main corridors)
        capacity = BASE_VEHICLES * 0.88 * t_mult ** 0.7  # busier areas have proportionally less spare capacity
        vc = vehicles / capacity
        speed = FREE_FLOW_SPEED / (1 + 1.2 * vc**4)            # BPR volume-delay curve (alpha=1.2, beta=4)
        speed *= 1 - np.minimum(rainfall, 15) * 0.022            # rain slows traffic
        speed = np.clip(speed + rng.normal(0, 1.8, n), 6, 75)
        congestion = np.select([speed >= 45, speed >= 30, speed >= 18], ["Low", "Moderate", "High"], default="Severe")

        # ---------------- POLLUTION ----------------
        inversion = 1 + 0.35 * np.cos((hour - 5) / 24 * 2 * np.pi)  # night/early morning trapping
        dispersion = 1 / (1 + 0.18 * wind)
        washout = np.exp(-0.09 * np.minimum(rainfall, 20))
        pm_noise = 1 + smooth_noise(rng, n, 0.10, 0.93)
        traffic_pm = 0.045 * vehicles  # vehicles contribute ~0-50 ug/m3
        pm25 = (MONTH_PM25_BASE[month] * p_mult * inversion * 0.8 + traffic_pm) * dispersion * 1.45 * washout * pm_noise
        pm25 = np.clip(pm25 + rng.normal(0, 3, n), 4, 600)
        pm10 = np.clip(pm25 * rng.uniform(1.6, 2.1, n) + 0.02 * vehicles + rng.normal(0, 6, n), 8, 900)
        no2 = np.clip(8 + 0.055 * vehicles * dispersion * 1.6 * (1.15 if month[0] in (0, 11) else 1.0)
                      + rng.normal(0, 3, n), 2, 250)

        # ---------------- ENERGY ----------------
        cooling = np.maximum(temperature - 24, 0) ** 1.35 * 0.95   # AC load
        heating = np.maximum(12 - temperature, 0) * 0.6            # geysers/heaters
        e_day = np.where(dow == 6, 0.94, 1.0)
        energy = BASE_ENERGY * e_mult * ENERGY_HOURLY[hour] * e_day * (0.55 + 0.045 * cooling + 0.03 * heating)
        energy *= 1 + smooth_noise(rng, n, 0.035, 0.85)
        energy = np.clip(energy + rng.normal(0, 0.6, n), 3, None)

        # ---------------- ANOMALY INJECTION (ground truth) ----------------
        n_anom = 9
        idx = rng.choice(np.arange(48, n - 48), size=n_anom, replace=False)
        for k, ix in enumerate(sorted(idx)):
            kind = ["traffic", "pollution", "energy"][k % 3]
            if kind == "traffic":
                old = vehicles[ix]; vehicles[ix] = round(vehicles[ix] * rng.uniform(1.9, 2.6) + 250)
                speed[ix] = max(6, speed[ix] * 0.35); metric, new = "vehicle_count", vehicles[ix]
            elif kind == "pollution":
                old = pm25[ix]; pm25[ix] = pm25[ix] * rng.uniform(2.2, 3.0) + 60
                pm10[ix] = pm25[ix] * 1.9; metric, new = "pm25", pm25[ix]
            else:
                old = energy[ix]; energy[ix] = energy[ix] * rng.uniform(1.8, 2.4); metric, new = "energy_consumption", energy[ix]
            anomalies.append({"area_id": area_id, "area_name": name, "timestamp": str(ts[ix]),
                              "metric": metric, "original_value": round(float(old), 2),
                              "injected_value": round(float(new), 2)})

        aqi = aqi_from_pm25(pm25)
        congestion = np.select([speed >= 45, speed >= 30, speed >= 18], ["Low", "Moderate", "High"], default="Severe")

        base = pd.DataFrame({"area_id": area_id, "area_name": name, "timestamp": ts.strftime("%Y-%m-%d %H:%M:%S")})
        frames["weather"].append(base.assign(
            temperature=np.round(temperature, 1), humidity=np.round(humidity, 1),
            wind_speed=np.round(wind, 1), rainfall=np.round(rainfall, 1)))
        frames["traffic"].append(base.assign(
            vehicle_count=vehicles.astype(int), average_speed=np.round(speed, 1), congestion_level=congestion))
        frames["pollution"].append(base.assign(
            pm25=np.round(pm25, 1), pm10=np.round(pm10, 1), no2=np.round(no2, 1),
            aqi=aqi, air_quality=aqi_category(aqi)))
        frames["energy"].append(base.assign(energy_consumption=np.round(energy, 2)))

    out = {k: pd.concat(v, ignore_index=True) for k, v in frames.items()}

    # Demand level from city-wide percentiles of energy consumption
    e = out["energy"]["energy_consumption"]
    q50, q80, q95 = e.quantile([0.5, 0.8, 0.95])
    out["energy"]["demand_level"] = np.select([e <= q50, e <= q80, e <= q95], ["Low", "Medium", "High"], default="Peak")

    # Inject ~0.05% missing numeric values (the Spark cleaning stage repairs these)
    numeric_cols = {"traffic": ["vehicle_count", "average_speed"], "pollution": ["pm25", "pm10", "no2"],
                    "weather": ["temperature", "humidity", "wind_speed"], "energy": ["energy_consumption"]}
    missing_report = {}
    for name, cols in numeric_cols.items():
        df = out[name]
        df[cols] = df[cols].astype("float64")
        cnt = 0
        for c in cols:
            m = rng.random(len(df)) < 0.0005
            df.loc[m, c] = np.nan
            cnt += int(m.sum())
        missing_report[name] = cnt
    out["traffic"]["vehicle_count"] = out["traffic"]["vehicle_count"].astype("Int64")

    out["_anomalies"] = pd.DataFrame(anomalies)
    out["_missing"] = missing_report
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    data = generate(args.seed)
    for name in ["traffic", "pollution", "weather", "energy"]:
        path = OUT_DIR / f"{name}.csv"
        data[name].to_csv(path, index=False)
        print(f"  {name:<10} {len(data[name]):>7,} rows -> {path.relative_to(ROOT)}")
    data["_anomalies"].to_csv(OUT_DIR / "injected_anomalies_ground_truth.csv", index=False)

    areas = [{"area_id": a, "area_name": n, "latitude": la, "longitude": lo,
              "coordinate_note": "approximate neighbourhood centroid, not a sensor location"}
             for a, n, la, lo, *_ in AREAS]
    (OUT_DIR / "areas.json").write_text(json.dumps(areas, indent=2))
    meta = {"seed": args.seed, "start": "2025-01-01 00:00:00", "end": "2025-12-31 23:00:00",
            "frequency": "hourly", "areas": len(AREAS), "records_per_dataset": len(data["traffic"]),
            "total_records": 4 * len(data["traffic"]), "injected_missing_values": data["_missing"],
            "injected_anomalies": len(data["_anomalies"]), "synthetic": True}
    (OUT_DIR / "metadata.json").write_text(json.dumps(meta, indent=2))
    print(f"  total      {meta['total_records']:>7,} records | anomalies injected: {meta['injected_anomalies']}"
          f" | missing values injected: {sum(data['_missing'].values())}")


if __name__ == "__main__":
    main()
