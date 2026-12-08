# Sumber Data

| Item           | Isi                                                                                                                                      |
| -------------- | ---------------------------------------------------------------------------------------------------------------------------------------- |
| Nama           | Open-Meteo Historical Weather API                                                                                                        |
| URL            | https://open-meteo.com/en/docs/historical-weather-api                                                                                    |
| Penerbit       | Open-Meteo; data berasal dari reanalisis ERA5 (Copernicus / ECMWF)                                                                       |
| Lisensi        | CC BY 4.0 — atribusi "Weather data by Open-Meteo.com"                                                                                    |
| Tanggal akses  | 9 Desember 2026                                                                                                                          |
| Periode data   | 2024-01-01 s.d. 2026-12-03                                                                                                               |
| Lokasi         | Surabaya, Sidoarjo, Gresik, Malang, Mojokerto (Jawa Timur)                                                                               |
| Unit observasi | 1 lokasi × 1 jam                                                                                                                         |
| Jumlah baris   | 128.160 (25.632 per kota)                                                                                                                |
| Format mentah  | Parquet, dipartisi per kota dan per bulan (180 file)                                                                                     |
| Variabel       | suhu (°C), kelembapan relatif (%), curah hujan (mm), tutupan awan (%), kecepatan angin (km/jam), tekanan permukaan (hPa), kode cuaca WMO |
| Cara akses     | REST API tanpa API key, diambil per kota per bulan                                                                                       |

## Keterbatasan

- Data hasil model reanalisis, bukan pengukuran stasiun cuaca langsung.
- Resolusi spasial kasar (puluhan km), sehingga hujan lokal yang sangat sempit bisa tidak tertangkap.
- Data terbaru tertunda sekitar 5–6 hari dari tanggal pengambilan.
- Hanya mencakup 5 kota di Jawa Timur.

## Sampel

`data/sample/sample.csv` berisi 1.000 baris acak (random_state=42) dari data mentah.
