"""
Spark transformation logic tests - run INSIDE the Spark container (needs a JVM):

    docker exec -w /opt/smartcity smartcity-spark-master /opt/spark/bin/spark-submit \
        --master local[2] tests/spark_transform_check.py

Verifies on small hand-made DataFrames that the streaming parser quarantines malformed JSON,
range validation nulls impossible values, de-duplication keeps the latest Kafka offset, and
interpolation repairs a missing hour.
"""
import sys

sys.path.insert(0, "/opt/smartcity/spark_processing")

from pyspark.sql import SparkSession, Window  # noqa: E402
from pyspark.sql import functions as F  # noqa: E402

from stream_ingest import parse_domain  # noqa: E402

spark = SparkSession.builder.master("local[2]").appName("SmartCityIQ-SparkTests").getOrCreate()
spark.sparkContext.setLogLevel("ERROR")
failures = []


def check(name, cond):
    print(f"[{'PASS' if cond else 'FAIL'}] {name}")
    if not cond:
        failures.append(name)


# 1. Parsing + quarantine + range validation (the same function the streaming job uses)
rows = [
    ("traffic_topic", 0, 1, '{"area_id":"A01","area_name":"Gulberg","timestamp":"2025-01-01 08:00:00","vehicle_count":900,"average_speed":30.5,"congestion_level":"Moderate"}'),
    ("traffic_topic", 0, 2, '{"area_id":"A01","area_name":"Gulberg","timestamp":"2025-01-01 09:00:00","vehicle_count":99999,"average_speed":31.0,"congestion_level":"Moderate"}'),
    ("traffic_topic", 0, 3, '{not json'),
    ("traffic_topic", 0, 4, '{"area_id":"A01","timestamp":"yesterday"}'),
]
batch = spark.createDataFrame(rows, "topic string, partition int, offset long, json string") \
    .withColumn("kafka_ts", F.current_timestamp())
good, bad = parse_domain(batch, "traffic")
check("valid messages parsed", good.count() == 2)
check("malformed messages quarantined", bad.count() == 2)
check("out-of-range vehicle_count set to null", good.filter("offset = 2").first()["vehicle_count"] is None)
check("invalid value counted", good.agg(F.sum("invalid_values")).first()[0] == 1)
check("event_time typed as timestamp", dict(good.dtypes)["event_time"] == "timestamp")

# 2. De-duplication keeps the latest offset (same logic as batch_process.clean_domain)
dup = spark.createDataFrame([("A01", "2025-01-01 08:00:00", 10, 100), ("A01", "2025-01-01 08:00:00", 20, 120)],
                            "area_id string, ts string, offset long, vehicle_count int")
w = Window.partitionBy("area_id", "ts").orderBy(F.col("offset").desc())
d = dup.withColumn("rn", F.row_number().over(w)).filter("rn = 1")
check("de-duplication keeps one row", d.count() == 1)
check("de-duplication keeps latest offset", d.first()["vehicle_count"] == 120)

# 3. Interpolation of a missing hour
s = spark.createDataFrame([("A01", 1, 10.0), ("A01", 2, None), ("A01", 3, 30.0)], "area_id string, h int, pm25 double")
wp = Window.partitionBy("area_id").orderBy("h").rowsBetween(Window.unboundedPreceding, -1)
wn = Window.partitionBy("area_id").orderBy("h").rowsBetween(1, Window.unboundedFollowing)
prev, nxt = F.last("pm25", True).over(wp), F.first("pm25", True).over(wn)
fixed = s.withColumn("pm25", F.coalesce("pm25", (prev + nxt) / 2)).filter("h = 2").first()["pm25"]
check("missing hour interpolated to 20.0", fixed == 20.0)

spark.stop()
print(f"\n{len(failures)} failure(s)")
sys.exit(1 if failures else 0)
