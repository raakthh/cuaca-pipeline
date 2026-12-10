"""Tampilkan isi warehouse DuckDB untuk pengecekan dan dokumentasi."""
import duckdb

from src.common import config

con = duckdb.connect(str(config.DUCKDB_PATH), read_only=True)


def show(title, sql):
    print(f"\n=== {title} ===")
    print(con.sql(sql))


tables = con.execute("SELECT schema_name, table_name FROM duckdb_tables() ORDER BY 1, 2").fetchall()
show("Daftar tabel dan jumlah baris", " UNION ALL ".join(
    f"SELECT '{s}' AS skema, '{t}' AS tabel, COUNT(*) AS jumlah_baris FROM {s}.{t}" for s, t in tables))
show("Contoh fact_weather_hourly", """
    SELECT location_key, date_key, time_key, weather_code_key, ts,
           precipitation_mm, is_rain, rain_next_hour
    FROM mart.fact_weather_hourly ORDER BY location_key, ts LIMIT 5""")
show("dim_location", "SELECT * FROM mart.dim_location")
show("Contoh dim_date", "SELECT * FROM mart.dim_date LIMIT 5")
show("Contoh dim_time (jam berangkat & pulang)", """
    SELECT * FROM mart.dim_time WHERE is_commute_morning OR is_commute_evening""")
show("Query Star Schema: peluang hujan jam berangkat vs pulang per kota", """
    SELECT l.city,
           ROUND(100 * AVG(CASE WHEN t.is_commute_morning THEN f.is_rain::INT END), 1) AS hujan_berangkat_pct,
           ROUND(100 * AVG(CASE WHEN t.is_commute_evening THEN f.is_rain::INT END), 1) AS hujan_pulang_pct
    FROM mart.fact_weather_hourly f
    JOIN mart.dim_location l USING (location_key)
    JOIN mart.dim_time t USING (time_key)
    GROUP BY l.city ORDER BY l.city""")
show("Riwayat run (audit.pipeline_runs)", """
    SELECT run_id, task, rows_in, rows_out, status, finished_at
    FROM audit.pipeline_runs ORDER BY finished_at DESC LIMIT 5""")
con.close()
