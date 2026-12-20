# Sistem IoT Terintegrasi untuk Inferensi Sensor Gas — Kelas 5A (Kelompok 14)

## 1. Identitas dan Pembagian Kerja Sebenarnya
- **Kelas / Kelompok:** 5A / Kelompok 14 (Dataset D2 / Tugas P2)
- **Pasangan Kelas 5C:** Kelompok 13 (Platform Azure / Azure IoT Hub)
- **Anggota & Pembagian Kerja Sebenarnya:**
  - Muhammad Evan Airel Budiasono 2042241039: menangani audit dataset D2, pipeline ML Python (Nested CV dan uji beku), kuantisasi int8 dan ekspor ke Rust, uji papan offline, pengolahan log replay, grafik gnuplot, serta penyusunan laporan
LATEX
  - Luthfi Abdul Malik 2042241039): menangani pengembangan integrasi firmware Rust no_std ke Azure IoT Hub melalui Wi-Fi/SNTP/MQTT-TLS (jaringan.rs, telemetri.rs, main.rs), penyelarasan kontrak 5A–5C, serta implementasi mekanisme OTA 10 keadaan dual-slot beserta varian uji rollback (ota.rs, partisi.csv).

## 2. Perintah Tunggal Kompilasi Laporan & Menjalankan Pipeline Python
- **Kompilasi laporan PDF dari direktori bersih (PowerShell dari root proyek):**
  ```powershell
  cd dok; pdflatex -interaction=nonstopmode -no-shell-escape laporan.tex; bibtex laporan; pdflatex -interaction=nonstopmode -no-shell-escape laporan.tex; pdflatex -interaction=nonstopmode -no-shell-escape laporan.tex; cd ..
