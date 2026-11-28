#!/bin/bash
# Creates the SmartCity IQ directory layout in HDFS. Safe to run repeatedly.
set -e
echo "Waiting for HDFS to leave safe mode..."
hdfs dfsadmin -safemode wait

for d in \
  /smartcity/raw/traffic /smartcity/raw/pollution /smartcity/raw/weather /smartcity/raw/energy \
  /smartcity/processed/traffic /smartcity/processed/pollution /smartcity/processed/weather /smartcity/processed/energy \
  /smartcity/integrated/smart_city \
  /smartcity/analytics/hourly /smartcity/analytics/daily /smartcity/analytics/area_comparison \
  /smartcity/ml /smartcity/checkpoints /smartcity/quality \
  /user/hive/warehouse /user/hive/external /tmp; do
  hdfs dfs -mkdir -p "$d"
done
hdfs dfs -chmod -R 777 /smartcity /user /tmp
echo "HDFS layout ready:"
hdfs dfs -ls -R /smartcity | grep '^d' | awk '{print $8}'
