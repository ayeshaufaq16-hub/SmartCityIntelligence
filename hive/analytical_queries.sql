-- =====================================================================
-- SmartCity IQ - Hive analytical queries (HiveQL)
-- Run: beeline -u "jdbc:hive2://localhost:10000/smartcity;auth=noSasl" -f /opt/smartcity/hive/analytical_queries.sql
-- The same queries are available live from the dashboard's "Hive SQL" console.
-- =====================================================================
USE smartcity;

-- Q1. Average traffic by Lahore area
SELECT area_name, ROUND(AVG(vehicle_count), 1) AS avg_vehicles_per_hour,
       ROUND(AVG(average_speed), 1) AS avg_speed_kmh
FROM traffic GROUP BY area_name ORDER BY avg_vehicles_per_hour DESC;

-- Q2. Highest pollution areas
SELECT area_name, ROUND(AVG(pm25), 1) AS avg_pm25, ROUND(AVG(aqi), 0) AS avg_aqi,
       SUM(CASE WHEN aqi > 200 THEN 1 ELSE 0 END) AS very_unhealthy_hours
FROM pollution GROUP BY area_name ORDER BY avg_pm25 DESC;

-- Q3. Average temperature by area
SELECT area_name, ROUND(AVG(temperature), 1) AS avg_temp_c, ROUND(MAX(temperature), 1) AS max_temp_c,
       ROUND(MIN(temperature), 1) AS min_temp_c
FROM weather GROUP BY area_name ORDER BY avg_temp_c DESC;

-- Q4. Daily energy consumption (city total, last 14 days of the dataset)
SELECT TO_DATE(event_time) AS day, ROUND(SUM(energy_consumption), 1) AS total_mwh
FROM energy WHERE month = '2025-12'
GROUP BY TO_DATE(event_time) ORDER BY day DESC LIMIT 14;

-- Q5. Relationship between traffic and PM2.5 (JOIN of two domain tables)
SELECT t.area_name, ROUND(CORR(t.vehicle_count, p.pm25), 3) AS r_traffic_pm25,
       ROUND(CORR(t.vehicle_count, p.no2), 3) AS r_traffic_no2
FROM traffic t JOIN pollution p ON t.area_id = p.area_id AND t.event_time = p.event_time
GROUP BY t.area_name ORDER BY t.area_name;

-- Q6. Relationship between temperature and energy demand (by temperature band)
SELECT CASE WHEN w.temperature < 15 THEN '1: <15C' WHEN w.temperature < 25 THEN '2: 15-25C'
            WHEN w.temperature < 32 THEN '3: 25-32C' ELSE '4: >=32C' END AS temp_band,
       ROUND(AVG(e.energy_consumption), 2) AS avg_mwh, COUNT(*) AS hours
FROM weather w JOIN energy e ON w.area_id = e.area_id AND w.event_time = e.event_time
GROUP BY CASE WHEN w.temperature < 15 THEN '1: <15C' WHEN w.temperature < 25 THEN '2: 15-25C'
              WHEN w.temperature < 32 THEN '3: 25-32C' ELSE '4: >=32C' END
ORDER BY temp_band;

-- Q7. Congestion trends by hour of day
SELECT HOUR(event_time) AS hour_of_day, ROUND(AVG(vehicle_count), 0) AS avg_vehicles,
       ROUND(AVG(average_speed), 1) AS avg_speed,
       ROUND(100 * AVG(CASE WHEN congestion_level IN ('High', 'Severe') THEN 1 ELSE 0 END), 1) AS pct_congested
FROM traffic GROUP BY HOUR(event_time) ORDER BY hour_of_day;

-- Q8. Monthly pollution comparison (partition pruning on month)
SELECT month, ROUND(AVG(pm25), 1) AS avg_pm25, ROUND(AVG(pm10), 1) AS avg_pm10, ROUND(AVG(no2), 1) AS avg_no2
FROM pollution GROUP BY month ORDER BY month;

-- Q9. Riskiest area-hours from the integrated table (project-defined City Condition score)
SELECT area_name, event_time, risk_score, traffic_score, pollution_score, energy_score
FROM smart_city_integrated ORDER BY risk_score DESC LIMIT 10;

-- Q10. Weekend vs weekday traffic by area
SELECT area_name, is_weekend, ROUND(AVG(vehicle_count), 1) AS avg_vehicles
FROM smart_city_integrated GROUP BY area_name, is_weekend ORDER BY area_name, is_weekend;
