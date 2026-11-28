-- =====================================================================
-- SmartCity IQ - Apache Hive data warehouse
-- External tables over the Parquet data that Spark wrote to HDFS.
-- EXTERNAL = Hive owns only the metadata; dropping a table never deletes the HDFS data.
-- Run: beeline -u "jdbc:hive2://localhost:10000/;auth=noSasl" -f /opt/smartcity/hive/create_tables.sql
-- =====================================================================

CREATE DATABASE IF NOT EXISTS smartcity
  COMMENT 'SmartCity IQ - Lahore urban analytics (synthetic data)'
  LOCATION 'hdfs://namenode:8020/user/hive/warehouse/smartcity.db';
USE smartcity;

-- ---------------- Processed (cleaned) domain tables, partitioned by month ----------------
DROP TABLE IF EXISTS traffic;
CREATE EXTERNAL TABLE traffic (
  area_id STRING, area_name STRING, event_time TIMESTAMP,
  vehicle_count INT, average_speed DOUBLE, congestion_level STRING)
PARTITIONED BY (month STRING)
STORED AS PARQUET
LOCATION 'hdfs://namenode:8020/smartcity/processed/traffic';

DROP TABLE IF EXISTS pollution;
CREATE EXTERNAL TABLE pollution (
  area_id STRING, area_name STRING, event_time TIMESTAMP,
  pm25 DOUBLE, pm10 DOUBLE, no2 DOUBLE, aqi INT, air_quality STRING)
PARTITIONED BY (month STRING)
STORED AS PARQUET
LOCATION 'hdfs://namenode:8020/smartcity/processed/pollution';

DROP TABLE IF EXISTS weather;
CREATE EXTERNAL TABLE weather (
  area_id STRING, area_name STRING, event_time TIMESTAMP,
  temperature DOUBLE, humidity DOUBLE, wind_speed DOUBLE, rainfall DOUBLE)
PARTITIONED BY (month STRING)
STORED AS PARQUET
LOCATION 'hdfs://namenode:8020/smartcity/processed/weather';

DROP TABLE IF EXISTS energy;
CREATE EXTERNAL TABLE energy (
  area_id STRING, area_name STRING, event_time TIMESTAMP,
  energy_consumption DOUBLE, demand_level STRING)
PARTITIONED BY (month STRING)
STORED AS PARQUET
LOCATION 'hdfs://namenode:8020/smartcity/processed/energy';

-- ---------------- Integrated analytical dataset (Spark join of all four) ----------------
DROP TABLE IF EXISTS smart_city_integrated;
CREATE EXTERNAL TABLE smart_city_integrated (
  area_id STRING, event_time TIMESTAMP, area_name STRING,
  vehicle_count INT, average_speed DOUBLE, congestion_level STRING,
  pm25 DOUBLE, pm10 DOUBLE, no2 DOUBLE, aqi INT, air_quality STRING,
  temperature DOUBLE, humidity DOUBLE, wind_speed DOUBLE, rainfall DOUBLE,
  energy_consumption DOUBLE, demand_level STRING,
  `date` DATE, hour INT, day_of_week INT, day_name STRING, is_weekend INT, month_num INT, season STRING,
  traffic_score DOUBLE, pollution_score DOUBLE, energy_score DOUBLE, risk_score DOUBLE, risk_level STRING)
PARTITIONED BY (month STRING)
STORED AS PARQUET
LOCATION 'hdfs://namenode:8020/smartcity/integrated/smart_city';

-- ---------------- Spark-computed analytics tables ----------------
DROP TABLE IF EXISTS daily_summary;
CREATE EXTERNAL TABLE daily_summary (
  area_id STRING, area_name STRING, `date` STRING, total_vehicles BIGINT, avg_speed DOUBLE,
  avg_pm25 DOUBLE, max_pm25 DOUBLE, avg_pm10 DOUBLE, avg_no2 DOUBLE, avg_aqi DOUBLE, max_aqi INT,
  avg_temperature DOUBLE, max_temperature DOUBLE, min_temperature DOUBLE, avg_humidity DOUBLE,
  avg_wind DOUBLE, total_rainfall DOUBLE, total_energy DOUBLE, peak_energy DOUBLE, avg_risk DOUBLE,
  congested_hours BIGINT)
STORED AS PARQUET
LOCATION 'hdfs://namenode:8020/smartcity/analytics/daily';

DROP TABLE IF EXISTS area_comparison;
CREATE EXTERNAL TABLE area_comparison (
  area_id STRING, area_name STRING, avg_vehicles DOUBLE, max_vehicles INT, avg_speed DOUBLE,
  pct_congested_hours DOUBLE, avg_pm25 DOUBLE, max_pm25 DOUBLE, avg_no2 DOUBLE, avg_aqi DOUBLE,
  pct_unhealthy_hours DOUBLE, avg_temperature DOUBLE, max_temperature DOUBLE, total_rainfall DOUBLE,
  total_energy DOUBLE, peak_energy DOUBLE, avg_risk DOUBLE, peak_traffic_hour INT)
STORED AS PARQUET
LOCATION 'hdfs://namenode:8020/smartcity/analytics/area_comparison';

-- Discover the month=YYYY-MM partitions Spark created
MSCK REPAIR TABLE traffic;
MSCK REPAIR TABLE pollution;
MSCK REPAIR TABLE weather;
MSCK REPAIR TABLE energy;
MSCK REPAIR TABLE smart_city_integrated;

SHOW TABLES;
