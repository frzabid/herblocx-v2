"""Synthetic HerBlocX supply-chain dataset v2 (14 entities, seed fixed for reproducibility).

Records mimic what a relational database would export: decimal columns become floats
(some with integral values such as 500.0), dates are ISO strings, names may contain
non-ASCII characters. These are realistic sources of canonicalization differences.
"""
import json
import os
import random
from datetime import date, timedelta

SEED = 42
N = 30
OUT = "data"
rng = random.Random(SEED)

HERBS = ["Jahe merah", "Temulawak", "Kunyit", "Kencur", "Lengkuas", "Serai wangi",
         "Kayu manis", "Pala", "Cengkeh", "Sambiloto"]
REGIONS = ["Karanganyar, Jawa Tengah", "Wonogiri, Jawa Tengah", "Pacitan, Jawa Timur",
           "Malang, Jawa Timur", "Sumedang, Jawa Barat", "Bantul, DI Yogyakarta"]
COUNTRIES = ["Jepang", "Belanda", "Jerman", "Amerika Serikat", "Malaysia", "Korea Selatan"]
NAMES = ["Budi Santoso", "Siti Aminah", "Agus Pranoto", "Dewi Lestari", "Hasan Basri",
         "Rina Wulandari", "Joko Susilo", "Nur Hidayah", "Bambang Irawan", "Sri Wahyuni"]
CERTS = ["Organik SNI 6729", "GACP", "Halal", "ISO 22000", "Fair Trade"]


def d(start, span_days):
    return (start + timedelta(days=rng.randint(0, span_days))).isoformat()


def money(lo, hi):
    return float(rng.randrange(lo, hi, 500))       # integral-valued float, e.g. 42500.0


def kg(lo, hi, step=0.5):
    return round(rng.randrange(int(lo / step), int(hi / step)) * step, 1)


base = date(2024, 1, 1)
T = {}
T["petani"] = [{"petani_id": f"FRM-2024-{i:03d}", "nama": rng.choice(NAMES), "wilayah": rng.choice(REGIONS),
                "luas_lahan_ha": round(rng.uniform(0.3, 3.0), 2), "terdaftar": d(base, 60)} for i in range(1, N + 1)]
T["kebun"] = [{"kebun_id": f"KBN-{i:03d}", "petani_id": f"FRM-2024-{i:03d}", "komoditas": rng.choice(HERBS),
               "koordinat": [round(rng.uniform(-8.2, -6.8), 5), round(rng.uniform(107.5, 112.5), 5)],
               "metode": rng.choice(["Organik", "Konvensional"])} for i in range(1, N + 1)]
T["panen"] = [{"panen_id": f"HRV-2024-{i:03d}", "kebun_id": f"KBN-{i:03d}", "tanggal": d(base + timedelta(90), 90),
               "berat_basah_kg": kg(100, 900), "kondisi_cuaca": rng.choice(["Cerah", "Berawan", "Hujan ringan"])}
              for i in range(1, N + 1)]
T["pasca_panen"] = [{"pasca_panen_id": f"PHV-2024-{i:03d}", "panen_id": f"HRV-2024-{i:03d}",
                     "metode_pengeringan": rng.choice(["Oven", "Matahari", "Solar dryer"]),
                     "suhu_c": float(rng.choice([40, 45, 50, 55])), "durasi_jam": rng.randint(12, 72),
                     "berat_kering_kg": kg(20, 200)} for i in range(1, N + 1)]
T["pengolahan"] = [{"pengolahan_id": f"PRC-2024-{i:03d}", "pasca_panen_id": f"PHV-2024-{i:03d}",
                    "bentuk": rng.choice(["Simplisia rajangan", "Serbuk", "Ekstrak kering"]),
                    "rendemen_pct": round(rng.uniform(8, 25), 2), "tanggal": d(base + timedelta(200), 30)}
                   for i in range(1, N + 1)]
T["pengujian"] = [{"pengujian_id": f"TST-2024-{i:03d}", "pengolahan_id": f"PRC-2024-{i:03d}",
                   "laboratorium": rng.choice(["Lab Uji Mutu Surabaya", "Lab Terakreditasi KAN Bogor"]),
                   "kadar_air_pct": round(rng.uniform(6, 12), 2), "kadar_abu_pct": round(rng.uniform(2, 8), 2),
                   "angka_lempeng_total": float(rng.choice([1e3, 5e3, 1e4, 5e4, 1e5])),
                   "lulus": rng.random() > 0.1} for i in range(1, N + 1)]
T["sertifikasi"] = [{"sertifikasi_id": f"CRT-{i:03d}", "petani_id": f"FRM-2024-{i:03d}", "jenis": rng.choice(CERTS),
                     "berlaku_sampai": d(date(2025, 6, 1), 700)} for i in range(1, N + 1)]
T["pengemasan"] = [{"pengemasan_id": f"PKG-2024-{i:03d}", "pengolahan_id": f"PRC-2024-{i:03d}",
                    "jenis_kemasan": rng.choice(["Karung PP", "Kardus + plastik food grade", "Vacuum pack"]),
                    "jumlah_kemasan": rng.randint(10, 200), "berat_per_kemasan_kg": float(rng.choice([1, 5, 10, 25]))}
                   for i in range(1, N + 1)]
T["batch_produk"] = [{"batch_id": f"BTH-2024-{i:03d}", "pengemasan_id": f"PKG-2024-{i:03d}",
                      "komoditas": rng.choice(HERBS), "berat_bersih_kg": kg(50, 1000),
                      "kode_hs": rng.choice(["0910.11", "0910.30", "1211.90"])} for i in range(1, N + 1)]
T["transaksi"] = [{"transaksi_id": f"TRX-2024-{i:03d}", "batch_id": f"BTH-2024-{i:03d}",
                   "buyer_id": f"BYR-{rng.randint(1, N):03d}", "harga_per_kg_idr": money(25000, 150000),
                   "mata_uang_kontrak": rng.choice(["IDR", "USD"]), "tanggal": d(base + timedelta(240), 60)}
                  for i in range(1, N + 1)]
T["pengiriman"] = [{"pengiriman_id": f"SHP-2024-{i:03d}", "transaksi_id": f"TRX-2024-{i:03d}",
                    "pelabuhan_asal": rng.choice(["Tanjung Perak", "Tanjung Priok", "Tanjung Emas"]),
                    "negara_tujuan": rng.choice(COUNTRIES), "nomor_kontainer": f"MSKU{rng.randint(1000000, 9999999)}",
                    "berangkat": d(base + timedelta(300), 40)} for i in range(1, N + 1)]
T["dokumen_ekspor"] = [{"dokumen_id": f"PEB-2024-{i:03d}", "pengiriman_id": f"SHP-2024-{i:03d}",
                        "jenis": "PEB", "nilai_fob_usd": round(rng.uniform(2000, 60000), 2),
                        "status": rng.choice(["Disetujui", "Disetujui", "Pemeriksaan fisik"])}
                       for i in range(1, N + 1)]
T["buyer"] = [{"buyer_id": f"BYR-{i:03d}", "nama_perusahaan": f"{rng.choice(['Nihon', 'Holland', 'Berliner', 'Pacific', 'Seoul', 'Kuala'])} "
               f"{rng.choice(['Herbs', 'Botanicals', 'Naturals'])} {rng.choice(['Co.', 'B.V.', 'GmbH', 'Inc.', 'Sdn. Bhd.'])}",
               "negara": rng.choice(COUNTRIES)} for i in range(1, N + 1)]
T["supplier"] = [{"supplier_id": f"SPL-{i:03d}", "nama": f"UD {rng.choice(NAMES).split()[0]} Rempah",
                  "kota": rng.choice(REGIONS).split(",")[0]} for i in range(1, N + 1)]

ID_FIELDS = {"petani": "petani_id", "kebun": "kebun_id", "panen": "panen_id", "pasca_panen": "pasca_panen_id",
             "pengolahan": "pengolahan_id", "pengujian": "pengujian_id", "sertifikasi": "sertifikasi_id",
             "pengemasan": "pengemasan_id", "batch_produk": "batch_id", "transaksi": "transaksi_id",
             "pengiriman": "pengiriman_id", "dokumen_ekspor": "dokumen_id", "buyer": "buyer_id",
             "supplier": "supplier_id"}

if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    for t, rows in T.items():
        with open(f"{OUT}/{t}.json", "w", encoding="utf-8") as f:
            json.dump(rows, f, ensure_ascii=False, indent=2)
    with open(f"{OUT}/id_fields.json", "w") as f:
        json.dump(ID_FIELDS, f, indent=2)
    print(f"{len(T)} tables x {N} records = {len(T) * N} records -> {OUT}/")
