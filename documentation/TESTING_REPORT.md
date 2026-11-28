# Testing Report

Run everything with `scripts/run_tests.sh`. The output of the last run is saved in `reports/test_results.txt`.

## Summary (last run)

| Suite | Location | Tests | Result |
|---|---|---|---|
| Datasets: loading, schema, keys, continuity, ranges, relationships, seasonality, ground truth | `tests/test_datasets.py` | 14 | ✅ all passed |
| Kafka producer: type conversion, topic mapping, malformed samples, **live produce→consume round trip** | `tests/test_producer.py` | 5 | ✅ all passed |
| **End-to-end integration**: CSV → Kafka → Spark → HDFS → Hive → MLlib → FastAPI → React | `tests/test_end_to_end.py` | 13 | ✅ all passed |
| Backend API: endpoints, filters, validation errors, risk weights, ML metrics vs baselines, predictions, alerts round trip, CSV/PDF, assistant intents, Hive write guard, live pipeline status, live Hive query | `backend/tests/test_api.py` | 28 | ✅ all passed |
| Spark transformation logic (spark-submit in the Spark container): parsing, quarantine, range validation, invalid counting, de-duplication, interpolation | `tests/spark_transform_check.py` | 8 checks | ✅ all passed |
| Frontend: TypeScript type-check + production build | `frontend/` | – | ✅ built |
| **Total** | | **60 pytest + 8 Spark checks + build** | ✅ |

## What the end-to-end test proves

| Step | Assertion |
|---|---|
| 1 CSV | each dataset has 43,800 rows |
| 2 Kafka | each topic holds ≥ 43,800 messages (end − begin offsets across partitions) |
| 3 Spark | streaming metrics report ≥ 175,200 processed, ≥ 43,800 per domain |
| 4 HDFS | raw, processed, integrated, analytics and model directories exist and are non-empty (WebHDFS); 12 month partitions |
| 5 Hive | `COUNT(*)` on `smart_city_integrated` = 43,800; a traffic ⋈ pollution join returns 720 rows per area for June |
| 6 MLlib | 4 models trained with chronological splits and saved |
| 7 FastAPI | overview returns 5 areas; pipeline status reports Kafka, HDFS, Spark and Hive UP |
| 8 React | dashboard served, `/api` proxied, client-side routes resolve |

## Defects found by testing

| Defect | Found by | Fix |
|---|---|---|
| Streaming job's invalid-value counter always 0 (values nulled before being counted) | Spark check "invalid value counted" | count first, then null (`stream_ingest.parse_domain`) |
| Assistant answered "traffic congestion" with traffic *volume* | API intent test | metric matching ordered from specific to generic |
| "predicted …" not recognised as a forecast question | API intent test | regex accepts `predict\w*` / `forecast\w*` |
| PM2.5 model worse than persistence | baseline comparison in the training job | differenced target (see ML methodology) |
| Unrealistic congestion (0.1 % congested hours) | visual review of the dashboard | BPR capacity recalibrated; data regenerated |

## Manual / visual verification

- All 12 pages reviewed in the browser in dark and light themes, desktop (1440 px) and mobile (375 px).
- The map renders Lahore streets with the five area markers, the layer switch works, and clicking an area filters the dashboard.
- **Live playback**: 12 simulated hours (240 messages) published from the dashboard → consumed by the running Spark
  streaming service → written to HDFS; the live view showed the replayed timestamps.
- PDF report and CSV export downloaded and opened.

## Pipeline evidence

| Component | Evidence |
|---|---|
| Producer | `serving/producer_last_run.json`: 175,200 sent, 0 failed |
| Streaming | `serving/stream_metrics.json`: batches, offsets, quarantined counts |
| Cleaning | `serving/data_quality.json`: duplicates removed, 197 values repaired, 100 % completeness |
| Hive | `reports/hive_query_results.txt` |
| ML | `serving/ml_metrics.json` |
| Anomalies | `serving/anomaly_evaluation.json` |
