# Spark 3.5.3 (Scala 2.12, Java 17, Python 3) with the Kafka connector baked in,
# so jobs never need to download packages at runtime.
FROM apache/spark:3.5.3-python3

USER root
RUN pip install --no-cache-dir numpy==1.24.4 pandas==2.0.3 pyarrow==14.0.2
COPY jars/*.jar /opt/spark/jars/
ENV PYTHONPATH=/opt/smartcity
WORKDIR /opt/smartcity
