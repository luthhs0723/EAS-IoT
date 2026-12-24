# Sistem IoT Terintegrasi — Klasifikasi Gas Tahan Pergeseran (Dataset D2)

**Tugas Project Based Learning — Mata Kuliah Teknologi IoT (P2 / D2)**  
Departemen Teknik Instrumentasi, Fakultas Vokasi, Institut Teknologi Sepuluh Nopember (ITS) Surabaya  
Dosen Pengampu: Ahmad Radhy, S.Si., M.Si.

---

## 👥 Anggota Kelompok

### Kelas 5A — Sisi Tepi / *Edge* (Kelompok 14)
| Nama | NRP | Peran Utama |
| :--- | :--- | :--- |
| **Muhammad Evan Airel Budiasono** | `2042241039` | Audit dataset D2, pipeline ML Python (*Nested CV* & uji beku), kuantisasi `int8` & ekspor Rust, uji papan *offline*, pengolahan log *replay*, grafik `gnuplot`, dan laporan LaTeX |
| **Luthfi Abdul Malik** | `2042241055` | Firmware Rust `no_std` ke Azure IoT Hub (Wi-Fi/SNTP/MQTT-TLS), penyelarasan kontrak 5A–5C, dan mekanisme OTA dual-slot 10 keadaan |

### Kelas 5C — Sisi Platform / *Cloud* (Kelompok 13)
| Nama | NRP | Peran Utama |
| :--- | :--- | :--- |
| **Duta Permana Agung** | `2042241041` | Implementasi teknis platform, Azure IoT Hub, Cosmos DB, dan skrip pelaporan otomatis |
| **Jeslyne Olita Alma Desyre** | `2042241018` | Dokumentasi dan penyusunan laporan Kelas 5C |
| **Hanif Raditya Pratama** | `2042241065` | Landasan teori dan analisis metrik |

---

## 📋 Ringkasan Proyek

Proyek ini mengimplementasikan sistem *end-to-end* untuk klasifikasi 6 kelas gas (**Etanol, Etilena, Amonia, Asetaldehida, Aseton, dan Toluena**) yang tahan terhadap pergeseran sensor (*sensor drift*) menggunakan **Dataset D2** (*Gas Sensor Array Drift Dataset at Different Concentrations*, 13.910 baris, 128 fitur, 10 *batch* kronologis):

* **Perangkat Tepi (5A):** ESP32-S3 N16R8 (16 MB Flash, 8 MB PSRAM, 512 KB SRAM, 240 MHz) dengan *firmware* **Embedded Rust `no_std`** (Jalur A).
* **Model ML & Kuantisasi:** Validasi silang bersarang (*Nested CV*) *Leave-One-Batch-Out* arah maju (latih B1–B7, uji beku B8–B10).
  * Garis dasar **Regresi Logistik**: terpilih $C = 10{,}0$ (`max_iter=1000`).
  * Model utama **MLP** ($128 \rightarrow 32 \rightarrow 6$, ReLU): terpilih $\alpha = 0{,}1$ (`max_iter=300`), dikuantisasi simetris ke `int8` (`firmware/src/model.rs`).
* **Komunikasi & Cloud (5C):** Azure IoT Hub (TLS port 8883, `device_id = esp32s3-device-01`), Azure Cosmos DB (`TelemetryData` & `DeadLetterData`), dasbor Azure Static Web Apps, server OTA berbasis Azure Blob Storage + *Device Twin*, serta rantai pelaporan statistik otomatis (`gnuplot` + LaTeX).

---

## 🗂️ Struktur Direktori

```text
EAS-IoT/
├── build_ota/                 # Biner firmware uji OTA (fw_normal.bin, fw_fail_selftest.bin, fw_fail_boot.bin)
├── data/                      # Dataset D2, checksums.sha256, dan kartu_data_D2.md
├── dok/                       # Sumber laporan LaTeX (laporan.tex, nilai*.tex, tabel_data.tex, referensi.bib)
│   ├── dat/                   # File data untuk plot gnuplot
│   ├── gbr/                   # Grafik PDF keluaran gnuplot & lampiran tangkapan layar 5C
│   └── gnuplot/               # Skrip .gp pembangkit grafik
├── firmware/                  # Proyek Embedded Rust no_std (ESP32-S3 N16R8)
│   ├── partisi.csv            # Pemetaan partisi dual-slot 16 MB (ota_0 & ota_1 @ 4 MiB)
│   └── src/                   # akuisisi.rs, inferensi.rs, model.rs, jaringan.rs, telemetri.rs, ota.rs, main.rs
├── hasil/                     # Keluaran pengujian tercatat (metrik_D2.json, manifes_uji.json, CSV, log replay)
├── kontrak/                   # Kontrak beku 5A–5C v1.0 (kontrak_mqtt_v1.0.md, kontrak_ota_v1.0.md)
├── src/                       # Pipeline ML Python (muat.py, bekukan_manifes.py, praproses.py, latih.py, evaluasi.py)
├── tools/                     # Skrip ekspor bobot ke Rust & pembuat vektor acuan
├── konfigurasi.contoh.yaml    # Contoh konfigurasi tanpa kredensial
├── Panduan_Penugasan_IoT_5A_5C.pdf
└── README.md