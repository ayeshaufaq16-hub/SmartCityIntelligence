# Data Dictionary

All datasets: hourly, 2025-01-01 00:00 to 2025-12-31 23:00, 5 areas, **43,800 rows each**. Synthetic.

## Common keys

| Field | Type | Description |
|---|---|---|
| area_id | string | A01 Gulberg, A02 Johar Town, A03 DHA, A04 Model Town, A05 Wapda Town |
| area_name | string | Human-readable area name |
| timestamp | string `YYYY-MM-DD HH:MM:SS` | Start of the hour (local time). Spark converts it to `event_time` (timestamp) |

## traffic.csv → `traffic_topic` → `smartcity.traffic`

| Field | Type | Unit / values | Description |
|---|---|---|---|
| vehicle_count | int | vehicles/hour | Vehicles passing the area's main corridor |
| average_speed | double | km/h | Mean speed (BPR volume–delay model, slowed by rain) |
| congestion_level | string | Low ≥45, Moderate 30–45, High 18–30, Severe <18 km/h | Derived from speed |

## pollution.csv → `pollution_topic` → `smartcity.pollution`

| Field | Type | Unit / values | Description |
|---|---|---|---|
| pm25 | double | µg/m³ | Fine particulate matter |
| pm10 | double | µg/m³ | Coarse particulate matter |
| no2 | double | µg/m³ | Nitrogen dioxide (traffic-related) |
| aqi | int | 0–500 | US EPA AQI from PM2.5 (2024 breakpoints, hourly, a simplification) |
| air_quality | string | Good … Hazardous | EPA category of the AQI |

## weather.csv → `weather_topic` → `smartcity.weather`

| Field | Type | Unit | Description |
|---|---|---|---|
| temperature | double | °C | Air temperature |
| humidity | double | % | Relative humidity |
| wind_speed | double | m/s | Wind speed |
| rainfall | double | mm/hour | Precipitation |

## energy.csv → `energy_topic` → `smartcity.energy`

| Field | Type | Unit / values | Description |
|---|---|---|---|
| energy_consumption | double | MWh (per hour) | Electricity consumed in the area |
| demand_level | string | Low ≤ p50, Medium ≤ p80, High ≤ p95, Peak > p95 | City-wide percentile band |

## Kafka message (JSON) extra fields

| Field | Description |
|---|---|
| source | Originating file, e.g. `traffic.csv` |
| ingested_at | UTC time the producer sent the message |

## Spark-added fields (raw layer)

| Field | Description |
|---|---|
| partition, offset, kafka_ts | Kafka lineage (used for de-duplication) |
| event_time | Parsed timestamp |
| invalid_values | Count of out-of-range numeric fields in the message |
| spark_processed_at | Processing time |
| month | Partition column `YYYY-MM` |

## Integrated table `smartcity.smart_city_integrated` (`/smartcity/integrated/smart_city`)

All domain fields above, joined on `(area_id, event_time)`, plus:

| Field | Description |
|---|---|
| date, hour, day_of_week (1 = Mon … 7 = Sun), day_name, month_num | Calendar features |
| is_weekend | 1 for Saturday or Sunday |
| season | Winter (Dec–Feb), Spring (Mar–Apr), Summer (May–Jun), Monsoon (Jul–Sep), Autumn (Oct–Nov) |
| traffic_score | 0–100: (62 − speed) / (62 − 10) × 100, clipped |
| pollution_score | 0–100: AQI / 300 × 100, clipped |
| energy_score | 0–100: consumption / area 95th percentile × 100, clipped |
| risk_score | City Condition score = 0.35·traffic + 0.40·pollution + 0.25·energy (project-defined) |
| risk_level | Low < 30, Moderate < 50, High < 70, Critical ≥ 70 |

## Other files

| File | Content |
|---|---|
| `datasets/areas.json` | Area ids, names, approximate centroid coordinates |
| `datasets/metadata.json` | Seed, period, counts, injected missing values and anomalies |
| `datasets/injected_anomalies_ground_truth.csv` | 45 injected anomalies (area, timestamp, metric, original, injected value) |
| `serving/*.json`, `serving/*.parquet` | Spark outputs used by the API |
