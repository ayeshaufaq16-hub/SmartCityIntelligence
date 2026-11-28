# Machine Learning Methodology

Code: `machine_learning/train_models.py`, `machine_learning/anomaly_detection.py`. Library: **Apache Spark MLlib (pyspark.ml)**.
Input: the integrated table in HDFS (43,800 rows). Outputs: `serving/ml_metrics.json`, `serving/ml_predictions_*.parquet`,
models in HDFS `/smartcity/ml/models/*` and `./models/*`.

## Problem framing

All models forecast **one hour ahead** (t+1) for each area, using only information available at time t.

## Features (window functions per area, ordered by time)

| Feature group | Examples |
|---|---|
| Current value | vehicle_count, pm25, energy_consumption at t |
| Lags | t−1, t−2 |
| Seasonal lags | lag 23 (= same hour yesterday for t+1), lag 167 (= same hour last week) |
| Rolling mean | mean of t−2…t |
| Exogenous | average_speed, temperature, humidity, wind_speed, rainfall, pm10, no2, vehicle_count |
| Calendar (of t+1) | target_hour, target_dow, target_weekend, month_num |
| Area | StringIndexer(area_id) inside the pipeline |

Pipeline: `StringIndexer → VectorAssembler → estimator` (saved as a Spark `PipelineModel`).

## Split

**Chronological**: train 2025-01-08 … 2025-10-19 (34,200 rows), test 2025-10-20 … 2025-12-31 (8,755 rows).
The first week is dropped because the 167-hour lag needs history. No shuffling, so no future information leaks into training.

## Models and results (test period)

| Model | Estimator | Hyperparameters | MAE | RMSE | R² | MAPE |
|---|---|---|---|---|---|---|
| traffic_volume | RandomForestRegressor | 60 trees, depth 12 | 23.05 veh/h | 32.03 | **0.988** | 6.9 % |
| air_quality | RandomForestRegressor (differenced target) | 60 trees, depth 12 | 13.83 µg/m³ | 18.59 | **0.908** | 8.0 % |
| energy_demand | GBTRegressor | 80 iterations, depth 6, step 0.1 | 1.29 MWh | 2.02 | **0.966** | 5.5 % |

| Model | Estimator | Accuracy | Weighted F1 | Persistence baseline |
|---|---|---|---|---|
| traffic_congestion | RandomForestClassifier (50 trees, depth 10) | **0.888** | 0.888 | 0.730 |

### Baselines (the honest comparison)

| Model | Persistence MAE | Seasonal-naive (24 h) MAE | Model improvement vs best |
|---|---|---|---|
| traffic_volume | 86.20 | 89.44 | **−73.3 %** |
| air_quality | 15.06 | 30.71 | **−8.1 %** |
| energy_demand | 1.88 | 2.12 | **−31.1 %** |

### Why the PM2.5 model predicts the change

The first version predicted the PM2.5 *level* and reached R² 0.64, **worse than persistence (MAE 24.0 vs 15.1)**.
Tree ensembles predict averages of training leaves, so they **cannot extrapolate** above the largest value seen in training.
The test period (November–December smog, monthly mean up to 196 µg/m³) exceeds the training distribution.
Predicting **Δ = PM2.5(t+1) − PM2.5(t)** and adding it back removes that level shift: R² 0.908 and better than persistence.

### Feature importance (top 3)

- Traffic: same hour last week, current volume, same hour yesterday (a weekly commuting rhythm).
- Air quality: target hour (night inversion), current PM2.5, vehicle count.
- Energy: current consumption, target hour, same hour yesterday.
- Congestion: current speed, target hour, vehicle count.

## Forecasts

Each model also scores the latest observation (31 Dec 2025 23:00) to produce a next-hour forecast per area,
shown on the Predictions page and used by the assistant. For PM2.5 the predicted value is converted to an AQI risk category.

## Anomaly detection

For metric x of an area at time t:
- `z_hist = (x − mean₇) / std₇`, using the same area and same hour of day over the previous 7 days
- `z_local = (x − (x(t−1)+x(t+1))/2) / sd_step`, where sd_step is the std of the area's hour-to-hour changes
- `score = min(z_hist, z_local)`; flag if ≥ 3.5; severity info / warning (≥ 4.5) / critical (≥ 6)
- Weather: |Δtemperature| > 6 °C in an hour, or rainfall > 25 mm/h

Evaluated against the 45 injected anomalies: **precision 0.878, recall 0.800, F1 0.837** (PM2.5 15/15, traffic 13/15, energy 8/15).
Energy spikes are hardest to catch because summer demand already varies a lot.
Note: z_local uses the next hour, so this is retrospective detection (it can only flag an hour once the following hour exists).

## Limitations

- Synthetic data: performance reflects how predictable the generator is, not real Lahore.
- One-hour horizon; longer horizons would need weather forecasts as inputs.
- Models are retrained in batch (no online learning); predictions are scored in batch for the test period and latest hour.
