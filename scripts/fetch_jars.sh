#!/usr/bin/env bash
# Downloads the Spark-Kafka connector JARs needed to build the Spark image.
set -e; cd "$(dirname "$0")/../spark_processing/jars"
for u in org/apache/spark/spark-sql-kafka-0-10_2.12/3.5.3/spark-sql-kafka-0-10_2.12-3.5.3.jar \
         org/apache/spark/spark-token-provider-kafka-0-10_2.12/3.5.3/spark-token-provider-kafka-0-10_2.12-3.5.3.jar \
         org/apache/kafka/kafka-clients/3.4.1/kafka-clients-3.4.1.jar \
         org/apache/commons/commons-pool2/2.11.1/commons-pool2-2.11.1.jar; do
  [ -f "$(basename $u)" ] || curl -sfLO "https://repo1.maven.org/maven2/$u"
done; ls -1 *.jar
