"""Analisis eksploratif: membaca dari warehouse (mart.*) dan menyimpan grafik ke reports/figures."""
import logging

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from src.common import config  # noqa: E402

log = logging.getLogger(__name__)
FIG_DIR = config.REPORTS_DIR / "figures"

# palet kategorikal (urutan tetap) + warna teks
CITY_COLORS = {"Surabaya": "#257de0", "Sidoarjo": "#f47230", "Gresik": "#00b894",
               "Malang": "#f2a600", "Mojokerto": "#ee7fac"}
INK, INK_2, GRID = "#191919", "#666666", "#e6e6e6"
BULAN = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]

plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": INK_2, "axes.titlecolor": INK,
    "axes.titlesize": 12, "axes.titleweight": "bold", "axes.titlelocation": "left",
    "xtick.color": INK_2, "ytick.color": INK_2, "axes.grid": True, "grid.color": GRID,
    "grid.linewidth": 0.8, "axes.spines.top": False, "axes.spines.right": False,
    "figure.dpi": 120, "savefig.bbox": "tight",
})


def query(sql: str) -> pd.DataFrame:
    con = duckdb.connect(str(config.DUCKDB_PATH), read_only=True)
    try:
        return con.execute(sql).df()
    finally:
        con.close()


def _save(fig, name):
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    path = FIG_DIR / name
    fig.savefig(path)
    plt.close(fig)
    log.info("Grafik disimpan: %s", path)
    return path


def heatmap_jam_bulan(city="Surabaya"):
    df = query(f"""
        SELECT d.month, f.time_key AS hour, AVG(f.is_rain::INT) * 100 AS pct
        FROM mart.fact_weather_hourly f
        JOIN mart.dim_date d USING (date_key) JOIN mart.dim_location l USING (location_key)
        WHERE l.city = '{city}' GROUP BY 1, 2""")
    grid = df.pivot(index="hour", columns="month", values="pct").reindex(index=range(24), columns=range(1, 13))
    fig, ax = plt.subplots(figsize=(8, 6.5))
    im = ax.imshow(grid.values, aspect="auto", cmap="Blues", vmin=0)
    ax.set_xticks(range(12), BULAN)
    ax.set_yticks(range(0, 24, 2), [f"{h:02d}:00" for h in range(0, 24, 2)])
    ax.grid(False)
    ax.set_title(f"Peluang hujan per jam dan bulan — {city}")
    ax.set_xlabel("Bulan")
    ax.set_ylabel("Jam (WIB)")
    cb = fig.colorbar(im, ax=ax, shrink=0.8)
    cb.set_label("% jam hujan (≥0,5 mm)", color=INK_2)
    cb.outline.set_visible(False)
    return _save(fig, "01_heatmap_jam_bulan.png"), grid


def berangkat_vs_pulang():
    df = query("""
        SELECT l.city,
               AVG(CASE WHEN t.is_commute_morning THEN f.is_rain::INT END) * 100 AS berangkat,
               AVG(CASE WHEN t.is_commute_evening THEN f.is_rain::INT END) * 100 AS pulang
        FROM mart.fact_weather_hourly f
        JOIN mart.dim_location l USING (location_key) JOIN mart.dim_time t USING (time_key)
        GROUP BY 1 ORDER BY pulang DESC""")
    fig, ax = plt.subplots(figsize=(8, 4.5))
    x = range(len(df))
    w = 0.38
    b1 = ax.bar([i - w / 2 - 0.01 for i in x], df["berangkat"], w, color="#257de0", label="Berangkat 06–08")
    b2 = ax.bar([i + w / 2 + 0.01 for i in x], df["pulang"], w, color="#f47230", label="Pulang 16–18")
    for bars in (b1, b2):
        ax.bar_label(bars, fmt="%.1f%%", padding=3, color=INK, fontsize=9)
    ax.set_xticks(list(x), df["city"])
    ax.set_ylabel("% jam hujan")
    ax.grid(axis="x", visible=False)
    ax.set_title("Peluang hujan: jam berangkat vs jam pulang", pad=10)
    ax.legend(frameon=False, loc="upper right")
    return _save(fig, "02_berangkat_vs_pulang.png"), df


def profil_jam_per_kota():
    df = query("""
        SELECT l.city, f.time_key AS hour, AVG(f.is_rain::INT) * 100 AS pct
        FROM mart.fact_weather_hourly f JOIN mart.dim_location l USING (location_key)
        JOIN mart.dim_date d USING (date_key)
        WHERE d.season = 'hujan' GROUP BY 1, 2 ORDER BY 1, 2""")
    fig, ax = plt.subplots(figsize=(9, 4.5))
    for city, color in CITY_COLORS.items():
        s = df[df.city == city]
        ax.plot(s["hour"], s["pct"], color=color, linewidth=2, label=city)
    ax.axvspan(6, 8, color="#257de0", alpha=0.08, linewidth=0)
    ax.axvspan(16, 18, color="#f47230", alpha=0.08, linewidth=0)
    ax.set_xticks(range(0, 24, 2), [f"{h:02d}" for h in range(0, 24, 2)])
    ax.set_xlim(0, 23)
    ax.set_xlabel("Jam (WIB) — area berwarna: jam berangkat & pulang")
    ax.set_ylabel("% jam hujan")
    ax.set_title("Pola harian hujan saat musim hujan (Nov–Apr)", pad=28)
    ax.legend(frameon=False, ncol=5, loc="lower left", bbox_to_anchor=(0, 1.0), fontsize=9)
    return _save(fig, "03_profil_jam_musim_hujan.png"), df


def tren_bulanan():
    df = query("""
        SELECT l.city, date_trunc('month', d.date) AS bulan, SUM(a.precip_total) AS total_mm,
               COUNT(*) AS hari
        FROM mart.agg_weather_daily a
        JOIN mart.dim_date d USING (date_key) JOIN mart.dim_location l USING (location_key)
        GROUP BY 1, 2 ORDER BY 2""")
    df = df[df["hari"] >= 28]  # bulan yang datanya belum lengkap tidak ditampilkan
    fig, ax = plt.subplots(figsize=(10, 4.5))
    for city, color in CITY_COLORS.items():
        s = df[df.city == city]
        ax.plot(s["bulan"], s["total_mm"], color=color, linewidth=2, label=city)
    ax.set_ylabel("Total curah hujan per bulan (mm)")
    ax.set_title("Siklus musim hujan dan kemarau, 2024–2026", pad=28)
    ax.legend(frameon=False, ncol=5, loc="lower left", bbox_to_anchor=(0, 1.0), fontsize=9)
    return _save(fig, "04_tren_curah_hujan_bulanan.png"), df


def hujan_ekstrem(top=10):
    df = query(f"""
        SELECT l.city, f.ts AS waktu, f.precipitation_mm, d.season
        FROM mart.fact_weather_hourly f
        JOIN mart.dim_location l USING (location_key) JOIN mart.dim_date d USING (date_key)
        WHERE f.is_extreme_rain ORDER BY f.precipitation_mm DESC LIMIT {top}""")
    per_musim = query("""
        SELECT d.season, COUNT(*) AS jam_ekstrem FROM mart.fact_weather_hourly f
        JOIN mart.dim_date d USING (date_key) WHERE f.is_extreme_rain GROUP BY 1""")
    config.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(config.REPORTS_DIR / "hujan_ekstrem_top10.csv", index=False, encoding="utf-8")
    return df, per_musim


def run_eda():
    _, grid = heatmap_jam_bulan()
    _, komuter = berangkat_vs_pulang()
    profil_jam_per_kota()
    tren_bulanan()
    ekstrem, per_musim = hujan_ekstrem()
    print("\n=== Peluang hujan jam berangkat vs pulang (%) ===")
    print(komuter.round(1).to_string(index=False))
    jam = grid.mean(axis=1)
    print(f"\nJam paling rawan hujan di Surabaya: {jam.idxmax():02d}:00 ({jam.max():.1f}%)")
    print(f"Jam paling aman di Surabaya     : {jam.idxmin():02d}:00 ({jam.min():.1f}%)")
    print("\n=== 10 jam hujan paling ekstrem ===")
    print(ekstrem.to_string(index=False))
    print("\n=== Jumlah jam hujan ekstrem per musim ===")
    print(per_musim.to_string(index=False))
    print(f"\nGrafik tersimpan di: {FIG_DIR}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
    run_eda()
