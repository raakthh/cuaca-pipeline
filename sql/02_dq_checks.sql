-- Setiap query menghasilkan jumlah baris yang MELANGGAR aturan. Semua harus 0.
-- name: pk_duplikat
SELECT COUNT(*) FROM (SELECT location_key, ts FROM mart.fact_weather_hourly GROUP BY 1, 2 HAVING COUNT(*) > 1);
-- name: fk_location_tanpa_dimensi
SELECT COUNT(*) FROM mart.fact_weather_hourly f LEFT JOIN mart.dim_location d USING (location_key) WHERE d.location_key IS NULL;
-- name: fk_date_tanpa_dimensi
SELECT COUNT(*) FROM mart.fact_weather_hourly f LEFT JOIN mart.dim_date d USING (date_key) WHERE d.date_key IS NULL;
-- name: fk_weather_code_tanpa_dimensi
SELECT COUNT(*) FROM mart.fact_weather_hourly f LEFT JOIN mart.dim_weather_code w USING (weather_code_key) WHERE f.weather_code_key IS NOT NULL AND w.weather_code_key IS NULL;
-- name: curah_hujan_negatif
SELECT COUNT(*) FROM mart.fact_weather_hourly WHERE precipitation_mm < 0;
-- name: is_rain_tidak_konsisten
SELECT COUNT(*) FROM mart.fact_weather_hourly WHERE is_rain <> (precipitation_mm >= 0.5);
-- name: kelembapan_di_luar_rentang
SELECT COUNT(*) FROM mart.fact_weather_hourly WHERE humidity_pct NOT BETWEEN 0 AND 100;
-- name: agregat_tidak_cocok_fakta
SELECT COUNT(*) FROM mart.agg_weather_daily a JOIN (SELECT location_key, date_key, SUM(precipitation_mm) AS p FROM mart.fact_weather_hourly GROUP BY 1, 2) f USING (location_key, date_key) WHERE ABS(a.precip_total - f.p) > 1e-6;
