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
| `results/` | Hasil lokal (`*_local*`, `exp2_*`) dan hasil Amoy (`*_amoy*`) |
| `deployment.json` | Alamat kontrak dan tx hash deploy di Amoy |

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

## Hasil di Polygon Amoy (28 Desember 2026)

- Kontrak: [`0x1b7708FBc492483D43391289C5D249Db37641303`](https://amoy.polygonscan.com/address/0x1b7708FBc492483D43391289C5D249Db37641303) (chain ID 80002)
- Tx deploy: [`0xfe6422833ac4917dd1bd4e9cbe522f1faf5f2124595f102456e318664105462f`](https://amoy.polygonscan.com/tx/0xfe6422833ac4917dd1bd4e9cbe522f1faf5f2124595f102456e318664105462f)
- Laporan lengkap: [`Laporan_HerBlocX_v2_Amoy.pdf`](Laporan_HerBlocX_v2_Amoy.pdf)

**Eksperimen 3** (rata-rata 3 ulangan, data: `results/exp3_amoy.csv`):

| Skenario | Gas | Gas/record | Latensi (s) | SD (s) | Fee (POL) |
|---|---|---|---|---|---|
| Batch 1 | 136.036 | 136.036 | 1,83 | 0,36 | 0,00808 |
| Batch 5 | 463.839 | 92.768 | 2,08 | 0,38 | 0,02754 |
| Batch 10 | 881.036 | 88.104 | 2,09 | 0,38 | 0,05231 |
| Batch 25 | 2.132.664 | 85.307 | 1,95 | 0,30 | 0,12663 |
| Batch 50 | 4.218.749 | 84.375 | 2,97 | 0,04 | 0,25049 |
| `anchor()` baru | 128.176 | 128.176 | 1,86 | 0,34 | 0,00761 |
| `anchor()` update | 135.980 | 135.980 | 2,06 | 0,35 | 0,00807 |

Regresi: gas = 48.984 + 83.378 x n (R^2 = 0,99999). Fee dihitung pada harga gas sekitar 59 gwei.

Gas Amoy 11-21% lebih tinggi daripada hasil lokal karena tarif akses storage dingin di Amoy lebih mahal
(SLOAD 5.460, bukan 2.100; SSTORE 2.940, bukan 2.100). Nilai ini terukur langsung di Amoy dan sama dengan
[PIP-88](https://forum.polygon.technology/t/pip-88-cold-storage-and-precompile-gas-repricing/21897).

**Eksperimen 1** (`--sample 5`, 70 record, 510 varian): TP 370, FN 0, FP 0, TN 140; precision = recall = F1 = 1,000.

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

## Lisensi

MIT, lihat [LICENSE](LICENSE).
