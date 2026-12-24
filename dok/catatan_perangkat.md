# Catatan Perangkat

## 1. Mikrokontroler ESP32-S3

Berdasarkan foto perangkat, tulisan pada pelindung modul terbaca
**ESP32-S3 N16R8**. Konfigurasi ini sesuai dengan varian
**ESP32-S3-WROOM-1-N16R8** pada katalog dan datasheet resmi Espressif.
Identifikasi nama lengkap WROOM-1 masih perlu dikonfirmasi dari label
modul atau dokumentasi pembelian, karena foto hanya memperlihatkan
tulisan ESP32-S3 N16R8.

  -----------------------------------------------------------------------
  Parameter                           Spesifikasi
  ----------------------------------- -----------------------------------
  Chip                                ESP32-S3

  Varian modul yang paling sesuai     ESP32-S3-WROOM-1-N16R8 (perlu
                                      konfirmasi fisik)

  Flash                               16 MB, Quad SPI

  PSRAM                               8 MB, Octal SPI

  SRAM internal                       512 KB

  ROM internal                        384 KB

  ADC                                 Dua unit SAR ADC, resolusi 12-bit
  -----------------------------------------------------------------------

**Keterangan ADC:** ESP32-S3 memiliki dua SAR ADC 12-bit. Resolusi
12-bit berarti keluaran digital nominal memiliki 2\^12 = 4096 level
(kode 0--4095).

## 2. Datasheet resmi

-   Dokumen: ESP32-S3-WROOM-1 & ESP32-S3-WROOM-1U Datasheet
-   Nomor revisi: **Version 1.8**
-   Tanggal rilis revisi 1.8: **2 Maret 2026**
-   Tanggal unduh: **19 Desember 2026**
-   Penerbit: Espressif Systems
-   PDF resmi:
    https://documentation.espressif.com/esp32-s3-wroom-1_wroom-1u_datasheet_en.pdf

Spesifikasi varian N16R8 tercantum pada tabel Series Comparison. SRAM
dan ROM internal tercantum pada bagian Features. Resolusi ADC 12-bit
mengacu pada dokumen ESP32-S3 Series Datasheet:
https://documentation.espressif.com/esp32_s3_datasheet_en.pdf

## 3. Sensor gas dan ADC eksternal

Sensor gas serta modul ADC eksternal **belum dapat diidentifikasi dari
foto ini**, karena yang terlihat hanya papan ESP32-S3. Nama/tipe sensor
gas dan ADC eksternal harus diperiksa dari foto perangkat tersebut atau
label komponennya. Jangan mengisi tipe sensor atau ADC berdasarkan
asumsi.

## 4. Catatan verifikasi

1.  Pastikan tulisan pada modul terbaca `ESP32-S3 N16R8`.
2.  Konfirmasi nama modul lengkap `ESP32-S3-WROOM-1-N16R8` melalui
    label, kemasan, atau informasi pembelian.
3.  Foto bagian atas sensor gas dan modul ADC eksternal untuk
    identifikasi model secara tepat.
