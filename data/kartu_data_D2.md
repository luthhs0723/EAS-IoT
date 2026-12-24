# Kartu Data — D2

## K1. Identitas Himpunan Data
- **Nama resmi:** Gas Sensor Array Drift Dataset at Different Concentrations
- **Tautan resmi:** https://archive.ics.uci.edu/dataset/270/gas+sensor+array+drift+dataset
- **DOI:** 10.24432/C5MK6M
- **Donatur:** Alexander Vergara (2013)
- **Lisensi:** CC BY 4.0
- **Tanggal unduh:** 2026-12-16

## K2. Daftar Berkas dan Hash SHA-256
- **Berkas yang diunduh:** 1 arsip `.zip` dan 10 berkas data (`batch1.dat` sampai `batch10.dat`).
- **Ukuran berkas & hash SHA-256:** Tercatat lengkap pada `data/checksums.sha256` (dibangkitkan dan diverifikasi dua kali menggunakan `src/cek_hash.py`; seluruh berkas cocok pada dua kali pemeriksaan — bukti `T-DAT-01`).

## K3. Jumlah Baris Terbaca (Hitungan Sendiri)
Sumber angka: keluaran `src/muat.py` (`hasil/ringkasan_muat_D2.json`).
- **Total baris dibaca:** 13.910
- **Total baris valid:** 13.910
- **Jumlah atribut fitur:** 128 fitur per instans (16 sensor logam oksida × 8 fitur per sensor).

## K4. Daftar Kolom, Satuan, dan Peran
- **Masukan (`X`):** 128 fitur numerik (`indeks 1` s.d. `128` dalam format `libsvm`, gabungan fitur keadaan tunak dan fitur transien dari 16 sensor gas).
- **Target (`y`):** Label kelas gas (`1` = Etanol, `2` = Etilena, `3` = Amonia, `4` = Asetaldehida, `5` = Aseton, `6` = Toluena). Kolom nilai konsentrasi (`ppmv`) tersimpan sebagai metadata target, tidak dipakai sebagai fitur masukan klasifikasi.
- **Pengenal kelompok:** Nomor `batch` (`B1` sampai `B10`) sesuai bulan pengambilan data (bulan ke-1 sampai ke-36).

## K5. Distribusi Kelas dan Sebaran Target
Sumber angka: `hasil/ringkasan_muat_D2.json`.

**Total per kelas dan rentang konsentrasi terhitung:**
- **Aseton:** 3.009 sampel | 10,0–1000,0 ppmv
- **Etilena:** 2.926 sampel | 2,5–300,0 ppmv
- **Etanol:** 2.565 sampel | 2,5–600,0 ppmv
- **Asetaldehida:** 1.936 sampel | 2,5–300,0 ppmv
- **Toluena:** 1.833 sampel | 1,0–230,0 ppmv *(kelas yang absen di beberapa batch: 0 sampel pada B3, B4, B5; hanya 5 sampel pada B2)*
- **Amonia:** 1.641 sampel | 2,5–1000,0 ppmv *(kelas paling jarang secara total)*

**Distribusi per *batch* (`B1`–`B10`):**

| Batch | Total | Etanol | Etilena | Amonia | Asetaldehida | Aseton | Toluena |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| B1 | 445 | 90 | 98 | 83 | 30 | 70 | 74 |
| B2 | 1.244 | 164 | 334 | 100 | 109 | 532 | 5 |
| B3 | 1.586 | 365 | 490 | 216 | 240 | 275 | 0 |
| B4 | 161 | 64 | 43 | 12 | 30 | 12 | 0 |
| B5 | 197 | 28 | 40 | 20 | 46 | 63 | 0 |
| B6 | 2.300 | 514 | 574 | 110 | 29 | 606 | 467 |
| B7 | 3.613 | 649 | 662 | 360 | 744 | 630 | 568 |
| B8 | 294 | 30 | 30 | 40 | 33 | 143 | 18 |
| B9 | 470 | 61 | 55 | 100 | 75 | 78 | 101 |
| B10 | 3.600 | 600 | 600 | 600 | 600 | 600 | 600 |
| **Total** | **13.910** | **2.565** | **2.926** | **1.641** | **1.936** | **3.009** | **1.833** |

Catatan: Ketidakseimbangan antar-*batch* sangat tajam (B4 hanya 161 sampel, sedangkan B7 3.613 sampel dan B10 tepat 3.600 sampel seimbang 600 per kelas). Pada B3, B4, dan B5 kelas Toluena tidak muncul sama sekali, sehingga pada lipatan uji yang mengandung batch tersebut Macro-F1 dihitung hanya atas kelas yang hadir (sesuai Bagian 6.2 panduan) tanpa memaksakan stratifikasi lintas *batch*.

## K6. Nilai Hilang, Nilai di Luar Rentang, dan Baris Dibuang
Sumber angka: `hasil/ringkasan_muat_D2.json`.
- **Total baris dibuang:** 0
- **Alasan:** Seluruh 13.910 baris terbaca valid, masing-masing tepat memuat 128 pasangan `indeks:nilai` tanpa nilai `NaN` atau `Inf`, serta label kelas (`1..6`) dan nilai konsentrasi valid (`>= 0`).

## K7. Variabel Pengelompokan dan Alasan Pemilihannya
- **Variabel pengelompokan:** `batch` (`B1` sampai `B10`).
- **Alasan:** Himpunan data dikumpulkan selama 36 bulan untuk menguji ketahanan model terhadap pergeseran karakteristik sensor (*sensor drift*) seiring waktu. Pembagian acak per baris akan menempatkan cuplikan dari bulan yang sama di sisi latih dan uji sekaligus (kebocoran waktu/kelompok). Karena itu dipakai protokol **Leave-One-Batch-Out arah maju** (melatih pada *batch* lebih awal dan menguji pada *batch* lebih baru), dengan melaporkan jarak *batch* sekaligus jarak bulannya (misalnya jarak 1 *batch* dari B4 ke B5 setara 1 bulan, sedangkan dari B9 ke B10 setara 6 bulan).

## K8. Selisih terhadap Metadata Laman UCI
Sumber pembanding: Tabel 4.2 & Tabel 4.3 panduan (hasil pemeriksaan laman UCI pada 4 Desember 2026) vs hasil hitungan `src/muat.py` (`hasil/ringkasan_muat_D2.json`).
1. **Jumlah instans dan fitur:** Tidak ada selisih; hasil hitungan sendiri tepat **13.910** baris dan **128** fitur, sama dengan metadata laman UCI.
2. **Rentang konsentrasi per gas (ppmv):** Ditemukan selisih nyata antara rentang yang tercantum pada Tabel 4.3 / deskripsi laman dengan nilai `konsentrasi` yang tertulis di dalam berkas `batch1.dat`–`batch10.dat`:
   - Etanol: metadata `10–600` ppmv vs hitungan sendiri `2,5–600,0` ppmv.
   - Etilena: metadata `10–300` ppmv vs hitungan sendiri `2,5–300,0` ppmv.
   - Amonia: metadata `50–1000` ppmv vs hitungan sendiri `2,5–1000,0` ppmv.
   - Asetaldehida: metadata `5–500` ppmv vs hitungan sendiri `2,5–300,0` ppmv.
   - Aseton: metadata `12–1000` ppmv vs hitungan sendiri `10,0–1000,0` ppmv.
   - Toluena: metadata `10–100` ppmv vs hitungan sendiri `1,0–230,0` ppmv.
   - **Penjelasan selisih:** Deskripsi ringkas pada laman UCI mencantumkan rentang konsentrasi nominal rancangan eksperimen pada sebagian besar batch, sedangkan berkas mentah `libsvm` memuat titik konsentrasi uji tambahan (termasuk pengenceran hingga 1,0–2,5 ppmv dan Toluena hingga 230 ppmv pada sebagian batch). Tidak ada baris yang dibuang karena seluruh nilai konsentrasi valid (`> 0`), dan seluruh angka yang dipakai selanjutnya merujuk pada isi berkas aktual hasil hitungan sendiri.