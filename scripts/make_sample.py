from pathlib import Path

import pandas as pd

files = list(Path("data/raw").rglob("*.parquet"))
df = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)
print("Jumlah file :", len(files))
print("Jumlah baris:", len(df))
print("Rentang     :", df["time"].min(), "s.d.", df["time"].max())
print("Baris per kota:\n", df["location_id"].value_counts().sort_index())
print("Missing per kolom:\n", df.isna().sum())
print(df.head())

Path("data/sample").mkdir(parents=True, exist_ok=True)
df.sample(1000, random_state=42).to_csv("data/sample/sample.csv", index=False)
print("Sampel 1000 baris disimpan ke data/sample/sample.csv")