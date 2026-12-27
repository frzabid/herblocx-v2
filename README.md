# HerBlocX v2: smart contract, pipeline, dan eksperimen

## Isi folder

| File | Fungsi |
|---|---|
| `contracts/HerBlocXRegistryV2.sol` | Smart contract v2 (Solidity 0.8.24, OpenZeppelin 5.0.2) |
| `build/HerBlocXRegistryV2.json` | ABI + bytecode hasil kompilasi (tidak perlu kompilasi ulang) |
| `herblocx_lib.py` | Kanonikalisasi RFC 8785, SHA-256, `record_key` |
| `generate_dataset.py` | Dataset sintetis 14 entitas x 30 record (seed 42) |
| `data/` | Dataset hasil generate |
| `common.py` | Koneksi `local` (EVM di memori) atau `amoy` (Polygon Amoy) |
| `deploy.py` | Deploy kontrak ke Amoy, simpan `deployment.json` |
| `test_registry.py` | 16 uji fungsional (lokal) |
| `exp1_tamper.py` | Eksperimen 1: deteksi manipulasi (RQ1) |
| `exp2_canonical.py`, `canon_js.js` | Eksperimen 2: kanonikalisasi Python vs JavaScript (RQ2) |
| `exp3_cost.py` | Eksperimen 3: gas dan latensi per ukuran batch (RQ3) |
| `hdcs.py` | Standar HDCS v1.0: konversi dan validator |
| `convert_to_hdcs.py`, `data_hdcs/` | Dataset dalam format HDCS (dipakai Eksperimen 1) |
| `results/` | Hasil uji coba lokal |

## Persiapan di laptop (Windows)

1. Install Python 3.11+ lalu jalankan:
   ```
   pip install -r requirements.txt
   ```
2. Salin `.env.example` menjadi `.env`, lalu isi:
   - `RPC_URL`: URL Polygon Amoy dari Alchemy (API key BARU)
   - `PRIVATE_KEY`: private key wallet BARU khusus HerBlocX v2
3. Ambil POL testnet gratis dari faucet Polygon Amoy ke alamat wallet baru.
4. Jangan pernah mengunggah `.env` ke Drive, GitHub, atau chat.

## Urutan menjalankan di Amoy

```
python deploy.py                              # deploy + beri 5 peran ke wallet
python exp3_cost.py --network amoy --reps 3 --dry-run   # cek perkiraan biaya dulu
python exp3_cost.py --network amoy --reps 3   # eksperimen biaya & latensi
python exp1_tamper.py --network amoy --sample 5  # opsional: 70 record di testnet
```

Simpan `deployment.json` dan `results/`. Alamat kontrak dan beberapa tx hash dicantumkan di artikel.

Eksperimen 2 tidak memerlukan blockchain. Jalankan ulang hanya jika Node.js terpasang
(`npm i canonicalize@2.0.0`, lalu `python exp2_canonical.py`).

## Hasil uji coba lokal (bukan angka final Amoy)

**Uji fungsional:** 16/16 lulus.

**Eksperimen 1** (420 record HDCS, 3.060 varian): TP 2.220, FN 0, FP 0, TN 840; precision = recall = F1 = 1,000.
Catatan penulisan: SHA-256 bersifat deterministik, jadi deteksi 100% adalah hasil yang diharapkan.
Yang dibuktikan eksperimen ini adalah bahwa seluruh pipeline (kanonikalisasi, hashing, anchoring,
verifikasi on-chain) berjalan benar, termasuk tidak salah menandai data yang hanya beda urutan field atau format JSON.

**Eksperimen 2** (Python sebagai produsen, JavaScript sebagai verifikator; jumlah record asli yang gagal diverifikasi):

| Set data | n | Naif (`json.dumps`) | Tambalan (`132.0` -> `132`) | RFC 8785 |
|---|---|---|---|---|
| Data mentah (ekspor database) | 420 | 154 | 0 | 0 |
| Data HDCS v1.0 | 420 | 0 | 0 | 0 |
| Kasus tepi | 19 | 7 | 4 | 0 (1 ditolak eksplisit) |

- Penyebab utama: Python menulis `132.0`, JavaScript `132`. Ke-154 record gagal = tepat 154 record berisi angka desimal bulat,
  jadi 36,7% BUKAN estimasi umum.
- Tambalan menutup kasus di dataset, tapi masih gagal di 4 kasus tepi (`1e-7`, `2.5e-5`, `1e21`, bilangan bulat > 2^53);
  kasus `1e21` justru baru rusak karena tambalan.
- Semua 7 kasus tepi yang membuat metode naif gagal juga DITOLAK validator HDCS, artinya standar data mencegah masalah sejak input.
- Pipeline HerBlocX memakai keduanya: HDCS (standar penulisan data) + RFC 8785 (kanonikalisasi).

**Eksperimen 3** (EVM lokal, 5 ulangan): gas = 35.356 + 75.006 x n (R^2 = 0,99999).
Gas per record turun dari 112.471 (n = 1) ke 75.724 (n = 50), hemat sekitar 33%.
Latensi lokal tidak bermakna; latensi resmi diambil dari Amoy.
