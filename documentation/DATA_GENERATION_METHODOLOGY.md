# Data Generation Methodology

Script: `data_generation/generate_datasets.py` (deterministic, `--seed 42`). Validation: `data_generation/validate_datasets.py`.

The goal is synthetic data that **behaves like a real city**, so that the analytics and models have real
structure to find, while being honest that it is simulated.

## Areas

| Id | Area | Character | Traffic × | Energy × | Pollution × |
|---|---|---|---|---|---|
| A01 | Gulberg | Commercial hub | 1.30 | 1.35 | 1.10 |
| A02 | Johar Town | Dense residential/commercial | 1.10 | 1.05 | 1.05 |
| A03 | DHA | Planned, affluent, high AC use | 0.95 | 1.25 | 0.90 |
| A04 | Model Town | Older, leafy residential | 0.85 | 0.90 | 0.95 |
| A05 | Wapda Town | Suburban residential | 0.75 | 0.80 | 1.00 |

Coordinates are approximate neighbourhood centroids, not sensor sites.

## Weather (regional, shared by all areas plus small local noise)

- Monthly temperature normals in the style of Lahore (January ≈ 13 °C … June ≈ 34 °C), with a daily cycle (minimum about 03:00, peak about 15:00).
- **AR(1) noise** (persistent from hour to hour) so consecutive hours are realistic.
- Rain events start at random with month-specific probability (high in **July–August monsoon**), last 1–6 hours and
  follow a gamma-distributed intensity. Rain cools the air and raises humidity.
- Gulberg gets +0.6 °C (urban heat island).

## Traffic

- Hourly profile with **morning (08–09) and evening (17–19) peaks**.
- Sunday ×0.62, Saturday ×0.93, **Friday prayer (13–14 h) ×0.70**, public holidays (Eid, 14 Aug) ×0.55.
- Heavy rain reduces trips.
- Speed from a **BPR volume–delay function**: `speed = 62 / (1 + 1.2·(V/C)^4)`. Capacity grows more slowly than demand
  across areas (`C ∝ multiplier^0.7`), so busy Gulberg congests more than Wapda Town. Rain lowers speed further.
- Result: 55.7 % Low, 27.2 % Moderate, 15.1 % High, 2.0 % Severe hours. Congested hours range from 25.7 % (Gulberg) to 10.0 % (Wapda Town).

## Pollution

`PM2.5 = (seasonal baseline × area factor × night inversion + 0.045 × vehicles) × dispersion(wind) × washout(rain) × noise`

- Seasonal baseline captures the **November–January smog** (crop burning plus temperature inversions) and the clean monsoon.
- **Night-time inversion** traps particles (PM2.5 peaks overnight).
- Wind disperses pollution and rain washes it out.
- PM10 ≈ 1.6–2.1 × PM2.5 plus road dust; NO2 is mainly driven by traffic.
- AQI from PM2.5 using US EPA 2024 breakpoints.

## Energy

`energy = base × area factor × hourly profile × weekday factor × (0.55 + 0.045·cooling + 0.03·heating) × noise`

- Cooling load = (temperature − 24)^1.35 above 24 °C (air conditioning); a small heating load below 12 °C.
- Demand levels are city-wide percentile bands.

## Injected imperfections (for honest evaluation)

| What | How many | Purpose |
|---|---|---|
| Missing numeric values | 197 (0.05 %) | Exercise Spark cleaning; the quality report shows all were repaired |
| Anomalies (traffic spikes, PM2.5 spikes, energy spikes) | 45 (9 per area) | Measure anomaly-detector precision and recall |
| Duplicates / malformed messages | via producer `--limit` re-sends and `--inject-bad` | Exercise de-duplication and quarantine |

## Validation results

`validate_datasets.py` checks schema, row counts, unique keys, ranges and cross-domain relationships:

| Relationship | Pearson r |
|---|---|
| vehicles vs NO2 | +0.95 |
| temperature vs energy | +0.77 |
| wind vs PM2.5 | −0.61 |
| vehicles vs PM2.5 (raw) | ≈ 0.00 (hidden by season and time of day; +0.26 after controlling) |

Monthly PM2.5 average: Jan 156 · Jul 38 · Nov 196 µg/m³.

## Disclaimer

The generator encodes *assumptions* based on public knowledge. Findings reflect those assumptions and are not
evidence about the real city.
