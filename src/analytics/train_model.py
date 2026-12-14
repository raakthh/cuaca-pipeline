"""Model prediksi hujan 1 jam ke depan + skor risiko kehujanan per jam.

Data dibaca dari warehouse (mart.fact_weather_hourly). Hasil prediksi ditulis kembali ke
mart.rain_prediction beserta pipeline_run_id & model_version agar bisa ditelusuri.
"""
import json
import logging
from datetime import datetime, timezone

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.ensemble import RandomForestClassifier  # noqa: E402
from sklearn.metrics import (  # noqa: E402
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)

from src.common import config  # noqa: E402

log = logging.getLogger(__name__)
MODEL_VERSION = "rf_v1"
FEATURES = ["temperature_c", "humidity_pct", "precipitation_mm", "cloud_cover_pct", "wind_speed_kmh",
            "pressure_hpa", "precip_lag1", "humidity_change_3h", "pressure_change_3h",
            "is_rain", "time_key", "month", "location_key"]
LABELS = {"temperature_c": "suhu", "humidity_pct": "kelembapan", "precipitation_mm": "curah hujan saat ini",
          "cloud_cover_pct": "tutupan awan", "wind_speed_kmh": "kecepatan angin", "pressure_hpa": "tekanan udara",
          "precip_lag1": "curah hujan 1 jam lalu", "humidity_change_3h": "perubahan kelembapan 3 jam",
          "pressure_change_3h": "perubahan tekanan 3 jam", "is_rain": "sedang hujan",
          "time_key": "jam", "month": "bulan", "location_key": "kota"}
INK, INK_2, GRID = "#191919", "#666666", "#e6e6e6"


def load_dataset() -> pd.DataFrame:
    con = duckdb.connect(str(config.DUCKDB_PATH), read_only=True)
    try:
        df = con.execute("""
            SELECT f.*, d.month, d.season, l.city
            FROM mart.fact_weather_hourly f
            JOIN mart.dim_date d USING (date_key)
            JOIN mart.dim_location l USING (location_key)
            WHERE f.rain_next_hour IS NOT NULL
            ORDER BY f.ts""").df()
    finally:
        con.close()
    df["is_rain"] = df["is_rain"].astype(int)
    return df.dropna(subset=FEATURES)


def time_split(df: pd.DataFrame):
    """Split berdasarkan waktu (bukan acak): 60% awal train, 20% validasi, 20% terakhir test."""
    t1, t2 = df["ts"].quantile([0.6, 0.8])
    return df[df.ts < t1], df[(df.ts >= t1) & (df.ts < t2)], df[df.ts >= t2]


def metrics(y_true, y_pred, y_prob=None) -> dict:
    m = {"precision": precision_score(y_true, y_pred, zero_division=0),
         "recall": recall_score(y_true, y_pred, zero_division=0),
         "f1": f1_score(y_true, y_pred, zero_division=0)}
    if y_prob is not None:
        m["roc_auc"] = roc_auc_score(y_true, y_prob)
    return {k: round(float(v), 4) for k, v in m.items()}


def best_threshold(y_true, y_prob) -> float:
    grid = np.arange(0.1, 0.91, 0.05)
    scores = [f1_score(y_true, (y_prob >= t).astype(int), zero_division=0) for t in grid]
    return float(round(grid[int(np.argmax(scores))], 2))


def plot_importance(model, path):
    imp = pd.Series(model.feature_importances_, index=[LABELS[f] for f in FEATURES]).sort_values()
    fig, ax = plt.subplots(figsize=(7, 5))
    ax.barh(imp.index, imp.values, color="#257de0", height=0.6)
    ax.set_title("Faktor paling berpengaruh pada prediksi hujan", loc="left", fontweight="bold", color=INK)
    ax.set_xlabel("Feature importance", color=INK_2)
    ax.tick_params(colors=INK_2)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.grid(axis="x", color=GRID)
    ax.set_axisbelow(True)
    fig.savefig(path, bbox_inches="tight", dpi=120)
    plt.close(fig)


def plot_confusion(cm, path):
    fig, ax = plt.subplots(figsize=(4.8, 4))
    ax.imshow(cm, cmap="Blues")
    labels = ["Tidak hujan", "Hujan"]
    ax.set_xticks([0, 1], labels)
    ax.set_yticks([0, 1], labels)
    ax.set_xlabel("Prediksi", color=INK_2)
    ax.set_ylabel("Aktual", color=INK_2)
    for i in range(2):
        for j in range(2):
            ax.text(j, i, f"{cm[i, j]:,}".replace(",", "."), ha="center", va="center",
                    color="white" if cm[i, j] > cm.max() / 2 else INK, fontsize=11)
    ax.set_title("Confusion matrix (data test)", loc="left", fontweight="bold", color=INK)
    fig.savefig(path, bbox_inches="tight", dpi=120)
    plt.close(fig)


def write_outputs(scored, prob, pred, threshold, run_id):
    """Simpan prediksi data validasi & test (keduanya tidak dipakai untuk training)."""
    out = pd.DataFrame({
        "location_key": scored["location_key"].values, "ts": scored["ts"].values,
        "split": scored["split"].values,
        "rain_probability": prob.round(4), "predicted_rain": pred.astype(bool),
        "actual_rain_next_hour": scored["rain_next_hour"].astype(bool).values,
        "threshold": threshold, "model_version": MODEL_VERSION, "pipeline_run_id": run_id,
    })
    con = duckdb.connect(str(config.DUCKDB_PATH))
    try:
        con.register("pred", out)
        con.execute("CREATE OR REPLACE TABLE mart.rain_prediction AS SELECT * FROM pred")
        # skor risiko kehujanan: rata-rata probabilitas per kota x jam x musim (0-100)
        con.execute("""
            CREATE OR REPLACE TABLE mart.rain_risk_by_hour AS
            SELECT l.city, d.season, hour(p.ts) AS hour,
                   ROUND(100 * AVG(p.rain_probability), 1) AS risk_score
            FROM mart.rain_prediction p
            JOIN mart.dim_location l USING (location_key)
            JOIN mart.dim_date d ON d.date = CAST(p.ts AS DATE)
            GROUP BY 1, 2, 3""")
        con.unregister("pred")
    finally:
        con.close()


def run_training(run_id: str | None = None) -> dict:
    run_id = run_id or datetime.now(timezone.utc).strftime("manual_%Y%m%dT%H%M%S")
    df = load_dataset()
    train, valid, test = time_split(df)
    y = "rain_next_hour"

    # tanpa class_weight agar probabilitas tetap realistis (dipakai sebagai skor risiko);
    # ketidakseimbangan kelas ditangani dengan memilih threshold terbaik di data validasi
    model = RandomForestClassifier(n_estimators=150, max_depth=12, min_samples_leaf=20,
                                   n_jobs=-1, random_state=42)
    model.fit(train[FEATURES], train[y])

    prob_valid = model.predict_proba(valid[FEATURES])[:, 1]
    threshold = best_threshold(valid[y], prob_valid)
    prob = model.predict_proba(test[FEATURES])[:, 1]
    pred = (prob >= threshold).astype(int)
    baseline = test["is_rain"].values  # persistence: jam depan = kondisi sekarang

    result = {
        "run_id": run_id, "model_version": MODEL_VERSION, "threshold": threshold,
        "rows": {"train": len(train), "valid": len(valid), "test": len(test)},
        "period": {k: f"{v.ts.min():%Y-%m-%d} s.d. {v.ts.max():%Y-%m-%d}"
                   for k, v in {"train": train, "valid": valid, "test": test}.items()},
        "rain_rate_test": round(float(test[y].mean()), 4),
        "model": metrics(test[y], pred, prob),
        "baseline_persistence": metrics(test[y], baseline),
        "top_features": [LABELS[f] for f in pd.Series(model.feature_importances_, index=FEATURES)
                         .sort_values(ascending=False).index[:5]],
    }

    fig_dir = config.REPORTS_DIR / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    plot_importance(model, fig_dir / "05_feature_importance.png")
    plot_confusion(confusion_matrix(test[y], pred), fig_dir / "06_confusion_matrix.png")
    metrics_text = json.dumps(result, indent=2, ensure_ascii=False)
    (config.REPORTS_DIR / "model_metrics.json").write_text(metrics_text, encoding="utf-8")
    scored = pd.concat([valid.assign(split="valid"), test.assign(split="test")])
    scored_prob = np.concatenate([prob_valid, prob])
    write_outputs(scored, scored_prob, (scored_prob >= threshold).astype(int), threshold, run_id)
    log.info("Model %s | threshold %.2f | F1 %.3f vs baseline %.3f", MODEL_VERSION, threshold,
             result["model"]["f1"], result["baseline_persistence"]["f1"])
    return result


def print_risk_table():
    con = duckdb.connect(str(config.DUCKDB_PATH), read_only=True)
    try:
        print(con.sql("""
            SELECT city,
                   MAX(risk_score) FILTER (WHERE hour = 6)  AS "06",
                   MAX(risk_score) FILTER (WHERE hour = 7)  AS "07",
                   MAX(risk_score) FILTER (WHERE hour = 8)  AS "08",
                   MAX(risk_score) FILTER (WHERE hour = 16) AS "16",
                   MAX(risk_score) FILTER (WHERE hour = 17) AS "17",
                   MAX(risk_score) FILTER (WHERE hour = 18) AS "18"
            FROM mart.rain_risk_by_hour WHERE season = 'hujan'
            GROUP BY city ORDER BY city"""))
    finally:
        con.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
    print(json.dumps(run_training(), indent=2, ensure_ascii=False))
    print("\nSkor risiko kehujanan (0-100) saat musim hujan, jam berangkat & pulang:")
    print_risk_table()
