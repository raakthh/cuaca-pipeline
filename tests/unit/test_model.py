import numpy as np
import pandas as pd

from src.analytics.train_model import best_threshold, metrics, time_split


def test_split_berdasarkan_waktu_tanpa_tumpang_tindih():
    df = pd.DataFrame({"ts": pd.date_range("2024-01-01", periods=1000, freq="h")})
    train, valid, test = time_split(df)
    assert train.ts.max() < valid.ts.min()
    assert valid.ts.max() < test.ts.min()
    assert len(train) + len(valid) + len(test) == len(df)


def test_threshold_dipilih_dari_grid():
    rng = np.random.default_rng(0)
    y = rng.integers(0, 2, 500)
    prob = np.clip(y * 0.6 + rng.random(500) * 0.4, 0, 1)
    t = best_threshold(y, prob)
    assert 0.1 <= t <= 0.9


def test_metrics_prediksi_sempurna():
    y = np.array([0, 1, 1, 0])
    m = metrics(y, y, y.astype(float))
    assert m == {"precision": 1.0, "recall": 1.0, "f1": 1.0, "roc_auc": 1.0}
