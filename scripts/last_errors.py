"""Tampilkan task yang gagal terakhir beserta pesan error-nya."""
import duckdb

from src.common import config

con = duckdb.connect(str(config.DUCKDB_PATH), read_only=True)
print(con.sql("""
    SELECT finished_at, task, status, message
    FROM audit.pipeline_runs
    WHERE status = 'failed'
    ORDER BY finished_at DESC LIMIT 3"""))
con.close()
