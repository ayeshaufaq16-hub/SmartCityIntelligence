"""
SmartCity IQ - Spark MLlib model training & evaluation
======================================================

Trains four Spark ML pipelines on the integrated dataset in HDFS:

  1. traffic_volume   RandomForestRegressor     next-hour vehicle_count
  2. traffic_congest  RandomForestClassifier    next-hour congestion_level
  3. air_quality      RandomForestRegressor     next-hour PM2.5  (-> AQI risk category)
  4. energy_demand    GBTRegressor              next-hour energy_consumption (MWh)

Methodology (defensible for time series):
  * Features use ONLY information available at time t (lags, rolling means, current weather);
    the label is the value at t+1. No future information leaks into the features.
  * CHRONOLOGICAL split: train on 2025-01-08 .. 2025-10-19, test on 2025-10-20 .. 2025-12-31.
    (No random split: that would let the model "see the future".)
  * Every model is compared with two naive baselines:
      - persistence:     y(t+1) = y(t)
      - seasonal naive:  y(t+1) = y(t+1-24h)   (same hour yesterday)
  * Metrics: MAE, RMSE, R2, MAPE (regression); accuracy, weighted F1 (classification).
  * Models are saved to HDFS (/smartcity/ml/models) and ./models; metrics, test-set predictions,
    feature importances and next-hour forecasts are exported for the API.

Run:  spark-submit machine_learning/train_models.py
"""
from __future__ import annotations

import sys
import time
from datetime import datetime, timezone

sys.path.insert(0, "/opt/smartcity/spark_processing")

from pyspark.ml import Pipeline
from pyspark.ml.classification import RandomForestClassifier
from pyspark.ml.evaluation import MulticlassClassificationEvaluator, RegressionEvaluator
from pyspark.ml.feature import IndexToString, StringIndexer, VectorAssembler
from pyspark.ml.regression import GBTRegressor, RandomForestRegressor
from pyspark.sql import DataFrame, Window
from pyspark.sql import functions as F

from common import BASE, INTEGRATED, MODELS_DIR, SERVING, spark_session, write_json

MODEL_VERSION = "1.0.0"
TRAIN_START, SPLIT_TS = "2025-01-08 00:00:00", "2025-10-20 00:00:00"
SEED = 42


def build_features(df: DataFrame) -> DataFrame:
    w = Window.partitionBy("area_id").orderBy("event_time")
    out = df
    for col in ["vehicle_count", "pm25", "energy_consumption"]:
        out = (out.withColumn(f"{col}_lag1", F.lag(col, 1).over(w))
                  .withColumn(f"{col}_lag2", F.lag(col, 2).over(w))
                  .withColumn(f"{col}_lag23", F.lag(col, 23).over(w))   # = same hour yesterday for t+1
                  .withColumn(f"{col}_lag167", F.lag(col, 167).over(w))  # = same hour last week for t+1
                  .withColumn(f"{col}_roll3", F.avg(col).over(w.rowsBetween(-2, 0)))
                  .withColumn(f"{col}_next", F.lead(col, 1).over(w)))
    out = out.withColumn("congestion_next", F.lead("congestion_level", 1).over(w))
    nxt = F.col("event_time") + F.expr("INTERVAL 1 HOUR")
    out = (out.withColumn("target_time", nxt)
              .withColumn("target_hour", F.hour(nxt))
              .withColumn("target_dow", ((F.dayofweek(nxt) + 5) % 7) + 1)
              .withColumn("target_weekend", F.dayofweek(nxt).isin(1, 7).cast("int")))
    return out


SPECS = {
    "traffic_volume": {
        "title": "Traffic Volume Prediction", "kind": "regression", "algorithm": "Random Forest Regressor",
        "label": "vehicle_count_next", "current": "vehicle_count", "unit": "vehicles/hour",
        "features": ["vehicle_count", "vehicle_count_lag1", "vehicle_count_lag2", "vehicle_count_lag23",
                     "vehicle_count_lag167", "vehicle_count_roll3", "average_speed", "temperature", "rainfall",
                     "humidity", "target_hour", "target_dow", "target_weekend", "area_idx"],
        "estimator": lambda f, l: RandomForestRegressor(featuresCol=f, labelCol=l, numTrees=60, maxDepth=12,
                                                        minInstancesPerNode=2, seed=SEED),
        "params": {"numTrees": 60, "maxDepth": 12, "minInstancesPerNode": 2},
    },
    "air_quality": {
        "title": "Air Quality (PM2.5) Prediction", "kind": "regression", "algorithm": "Random Forest Regressor",
        "label": "pm25_next", "current": "pm25", "unit": "ug/m3", "delta_target": True,
        "features": ["pm25", "pm25_lag1", "pm25_lag2", "pm25_lag23", "pm25_roll3", "pm10", "no2", "vehicle_count",
                     "temperature", "humidity", "wind_speed", "rainfall", "target_hour", "month_num", "area_idx"],
        "estimator": lambda f, l: RandomForestRegressor(featuresCol=f, labelCol=l, numTrees=60, maxDepth=12,
                                                        minInstancesPerNode=2, seed=SEED),
        "params": {"numTrees": 60, "maxDepth": 12, "minInstancesPerNode": 2},
    },
    "energy_demand": {
        "title": "Energy Demand Forecasting", "kind": "regression", "algorithm": "Gradient-Boosted Tree Regressor",
        "label": "energy_consumption_next", "current": "energy_consumption", "unit": "MWh",
        "features": ["energy_consumption", "energy_consumption_lag1", "energy_consumption_lag23",
                     "energy_consumption_lag167", "energy_consumption_roll3", "temperature", "humidity",
                     "vehicle_count", "target_hour", "target_dow", "month_num", "area_idx"],
        "estimator": lambda f, l: GBTRegressor(featuresCol=f, labelCol=l, maxIter=80, maxDepth=6, stepSize=0.1,
                                               seed=SEED),
        "params": {"maxIter": 80, "maxDepth": 6, "stepSize": 0.1},
    },
    "traffic_congestion": {
        "title": "Congestion Level Classification", "kind": "classification", "algorithm": "Random Forest Classifier",
        "label": "congestion_next", "current": "congestion_level", "unit": "category",
        "features": ["vehicle_count", "vehicle_count_lag1", "vehicle_count_lag23", "average_speed", "rainfall",
                     "target_hour", "target_dow", "target_weekend", "area_idx"],
        "estimator": lambda f, l: RandomForestClassifier(featuresCol=f, labelCol=l, numTrees=50, maxDepth=10,
                                                         seed=SEED),
        "params": {"numTrees": 50, "maxDepth": 10},
    },
}


def reg_metrics(df: DataFrame, label: str, pred: str) -> dict:
    ev = RegressionEvaluator(labelCol=label, predictionCol=pred)
    mape = df.select(F.avg(F.abs((F.col(label) - F.col(pred)) / F.col(label))).alias("m")).first()["m"]
    return {"mae": round(ev.setMetricName("mae").evaluate(df), 3), "rmse": round(ev.setMetricName("rmse").evaluate(df), 3),
            "r2": round(ev.setMetricName("r2").evaluate(df), 4), "mape_pct": round(100 * mape, 2)}


def train_one(name: str, spec: dict, data: DataFrame, area_indexer, latest: DataFrame) -> dict:
    t0 = time.time()
    label = spec["label"]
    feats = spec["features"]
    delta = spec.get("delta_target", False)
    fit_label = f"{label}_delta" if delta else label
    if delta:
        # Differenced target: learn the hour-to-hour CHANGE, then add it back to the current value.
        # Tree ensembles cannot extrapolate beyond the training range, and Nov-Dec smog levels exceed
        # anything seen in training; predicting the change removes that level shift.
        data = data.withColumn(fit_label, F.col(label) - F.col(spec["current"]))
        latest = latest.withColumn(fit_label, F.lit(None).cast("double"))
    model_feats = [f for f in feats if f != "area_idx"]  # area_idx is produced inside the pipeline
    clean = data.dropna(subset=model_feats + [label])
    train = clean.filter((F.col("event_time") >= TRAIN_START) & (F.col("event_time") < SPLIT_TS))
    test = clean.filter(F.col("event_time") >= SPLIT_TS)

    stages = [area_indexer]
    if spec["kind"] == "classification":
        lab_idx = StringIndexer(inputCol=label, outputCol="label_idx", handleInvalid="keep").fit(train)
        stages += [lab_idx, VectorAssembler(inputCols=feats, outputCol="features"),
                   spec["estimator"]("features", "label_idx"),
                   IndexToString(inputCol="prediction", outputCol="predicted_label", labels=lab_idx.labels)]
    else:
        stages += [VectorAssembler(inputCols=feats, outputCol="features"), spec["estimator"]("features", fit_label)]
    model = Pipeline(stages=stages).fit(train)

    def predict(df: DataFrame) -> DataFrame:
        out = model.transform(df)
        return out.withColumn("prediction", F.col("prediction") + F.col(spec["current"])) if delta else out

    preds = predict(test).cache()
    est = model.stages[-2] if spec["kind"] == "classification" else model.stages[-1]

    result = {"name": name, "title": spec["title"], "kind": spec["kind"], "algorithm": spec["algorithm"],
              "library": "Apache Spark MLlib (pyspark.ml)", "version": MODEL_VERSION, "target": label,
              "horizon": "next hour (t+1)", "unit": spec["unit"],
              "target_transform": "differenced (predicts change from current hour)" if delta else "level", "features": feats, "hyperparameters": spec["params"],
              "train_rows": train.count(), "test_rows": test.count(),
              "train_period": [TRAIN_START, "2025-10-19 23:00:00"], "test_period": [SPLIT_TS, "2025-12-31 22:00:00"],
              "split": "chronological (time-based), no shuffling"}

    imp = est.featureImportances.toArray().tolist()
    result["feature_importance"] = sorted([{"feature": f, "importance": round(v, 4)} for f, v in zip(feats, imp)],
                                          key=lambda x: -x["importance"])

    if spec["kind"] == "regression":
        cur, lag23 = spec["current"], f"{spec['current']}_lag23"
        result["metrics"] = reg_metrics(preds, label, "prediction")
        result["baselines"] = {
            "persistence": reg_metrics(preds.withColumn("b", F.col(cur).cast("double")), label, "b"),
            "seasonal_naive_24h": reg_metrics(preds.withColumn("b", F.col(lag23).cast("double")), label, "b"),
        }
        best_base = min(result["baselines"].values(), key=lambda m: m["mae"])["mae"]
        result["improvement_vs_best_baseline_pct"] = round(100 * (best_base - result["metrics"]["mae"]) / best_base, 1)
        pdf = preds.select("area_id", "area_name", F.date_format("target_time", "yyyy-MM-dd HH:mm").alias("ts"),
                           F.col(label).alias("actual"), F.round("prediction", 2).alias("predicted"),
                           F.col(cur).alias("persistence"), F.col(lag23).alias("seasonal_naive")) \
                   .orderBy("ts", "area_id").toPandas()
    else:
        ev = MulticlassClassificationEvaluator(labelCol="label_idx", predictionCol="prediction")
        result["metrics"] = {"accuracy": round(ev.setMetricName("accuracy").evaluate(preds), 4),
                             "f1_weighted": round(ev.setMetricName("f1").evaluate(preds), 4),
                             "precision_weighted": round(ev.setMetricName("weightedPrecision").evaluate(preds), 4),
                             "recall_weighted": round(ev.setMetricName("weightedRecall").evaluate(preds), 4)}
        base_acc = preds.select(F.avg((F.col("congestion_level") == F.col(label)).cast("int"))).first()[0]
        result["baselines"] = {"persistence": {"accuracy": round(base_acc, 4)}}
        cm = preds.groupBy(F.col(label).alias("actual"), F.col("predicted_label").alias("predicted")).count().collect()
        result["confusion_matrix"] = [r.asDict() for r in cm]
        result["classes"] = list(model.stages[1].labels)
        pdf = preds.select("area_id", "area_name", F.date_format("target_time", "yyyy-MM-dd HH:mm").alias("ts"),
                           F.col(label).alias("actual"), F.col("predicted_label").alias("predicted"),
                           F.col("congestion_level").alias("persistence")).orderBy("ts", "area_id").toPandas()
    pdf.to_parquet(SERVING / f"ml_predictions_{name}.parquet", index=False)

    # Next-hour forecast from the most recent observation of each area
    fc = predict(latest.dropna(subset=model_feats))
    pcol = "predicted_label" if spec["kind"] == "classification" else "prediction"
    result["forecast"] = [{"area_id": r["area_id"], "area_name": r["area_name"],
                           "based_on": str(r["event_time"]), "forecast_for": str(r["target_time"]),
                           "current_value": r[spec["current"]],
                           "predicted": r[pcol] if spec["kind"] == "classification" else round(r[pcol], 2)}
                          for r in fc.select("area_id", "area_name", "event_time", "target_time",
                                             spec["current"], pcol).collect()]

    model.write().overwrite().save(f"{BASE}/ml/models/{name}")
    model.write().overwrite().save(f"file://{MODELS_DIR}/{name}")
    result["model_path_hdfs"] = f"/smartcity/ml/models/{name}"
    result["model_path_local"] = f"models/{name}"
    result["training_seconds"] = round(time.time() - t0, 1)
    result["trained_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    preds.unpersist()
    return result


def main() -> None:
    spark = spark_session("SmartCityIQ-MLlibTraining", cores=4, memory="2g", shuffle_partitions=8)
    df = spark.read.parquet(INTEGRATED).drop("month")
    feat = build_features(df).cache()
    total = feat.count()
    latest_ts = feat.agg(F.max("event_time")).first()[0]
    latest = feat.filter(F.col("event_time") == latest_ts)
    area_indexer = StringIndexer(inputCol="area_id", outputCol="area_idx").fit(feat)

    results = []
    for name, spec in SPECS.items():
        r = train_one(name, spec, feat, area_indexer, latest)
        results.append(r)
        m = r["metrics"]
        if r["kind"] == "regression":
            b = r["baselines"]
            print(f"[{name}] {r['algorithm']}: MAE={m['mae']} RMSE={m['rmse']} R2={m['r2']} MAPE={m['mape_pct']}% | "
                  f"persistence MAE={b['persistence']['mae']} seasonal MAE={b['seasonal_naive_24h']['mae']} | "
                  f"improvement={r['improvement_vs_best_baseline_pct']}% ({r['training_seconds']}s)", flush=True)
        else:
            print(f"[{name}] accuracy={m['accuracy']} F1={m['f1_weighted']} | persistence acc="
                  f"{r['baselines']['persistence']['accuracy']} ({r['training_seconds']}s)", flush=True)

    write_json("ml_metrics.json", {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                   "dataset_rows": total, "models": results})
    feat.unpersist()
    spark.stop()


if __name__ == "__main__":
    main()
