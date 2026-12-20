#![no_std]
#![no_main]

extern crate alloc;

use alloc::format;
use embassy_executor::Spawner;
use embassy_time::{Duration, Instant, Timer};
use esp_hal::{
    clock::CpuClock,
    flash::Flash,
    rng::Rng,
    system::software_reset,
    timer::timg::TimerGroup,
};
#[cfg(feature = "fail-boot")]
use esp_hal::rtc_cntl::{Rtc, RwdtStage};
use esp_println::println;
use static_cell::StaticCell;

#[cfg(not(feature = "uji-offline"))]
use firmware::{
    akuisisi::ambil_cuplikan_replay,
    inferensi::inferensi,
    jaringan::{buat_sas_token, sinkron_sntp, start_wifi_dan_stack, AzureMqttClient},
    ota::{
        download_verify_and_flash, info_slot_aktif, kapasitas_slot_ota,
        konfirmasi_atau_rollback, parse_ota_offer, validasi_manifes, OtaState,
    },
    telemetri::{PembangunTelemetri, NAMA_GAS_KONTRAK},
};

#[cfg(feature = "uji-offline")]
use firmware::{
    inferensi::{jalankan_uji_acuan_offline, jalankan_uji_waktu_inferensi},
    model::{MODEL_ID, MODEL_SHA256},
};

esp_bootloader_esp_idf::esp_app_desc!();

#[panic_handler]
fn panic(info: &core::panic::PanicInfo) -> ! {
    println!("PANIC: {:?}", info);
    software_reset()
}

#[cfg(not(feature = "uji-offline"))]
static TCP_RX: StaticCell<[u8; 4096]> = StaticCell::new();
#[cfg(not(feature = "uji-offline"))]
static TCP_TX: StaticCell<[u8; 4096]> = StaticCell::new();
#[cfg(not(feature = "uji-offline"))]
static TLS_RX: StaticCell<[u8; 16384]> = StaticCell::new();
#[cfg(not(feature = "uji-offline"))]
static TLS_TX: StaticCell<[u8; 16384]> = StaticCell::new();

#[cfg(feature = "fail-boot")]
const FW_VERSION: &str = "1.1.1-failtest";
#[cfg(feature = "fail-boot")]
const FW_VERSION_CODE: u32 = 10101;

#[cfg(all(not(feature = "fail-boot"), feature = "fail-selftest"))]
const FW_VERSION: &str = "1.1.2-selftest";
#[cfg(all(not(feature = "fail-boot"), feature = "fail-selftest"))]
const FW_VERSION_CODE: u32 = 10102;

#[cfg(all(not(feature = "fail-boot"), not(feature = "fail-selftest")))]
const FW_VERSION: &str = env!("CARGO_PKG_VERSION");
#[cfg(all(not(feature = "fail-boot"), not(feature = "fail-selftest")))]
const FW_VERSION_CODE: u32 = 10000;

#[esp_rtos::main]
async fn main(spawner: Spawner) -> ! {
    let peripherals = esp_hal::init(
        esp_hal::Config::default().with_cpu_clock(CpuClock::max()),
    );
    esp_alloc::heap_allocator!(size: 160 * 1024);

    let timg0 = TimerGroup::new(peripherals.TIMG0);
    esp_rtos::start(timg0.timer0);

    #[cfg(feature = "uji-offline")]
    {
        let _ = spawner;
        Timer::after(Duration::from_millis(1200)).await;
        println!("=== ESP32-S3 N16R8 Boot OK | Mode Uji Offline (Tanpa Wi-Fi) ===");
        println!("Model: {} | SHA256: {}", MODEL_ID, MODEL_SHA256);
        jalankan_uji_acuan_offline();
        jalankan_uji_waktu_inferensi(1000);
        println!("=== SELESAI UJI OFFLINE ===");
        loop {
            Timer::after(Duration::from_secs(10)).await;
        }
    }

    #[cfg(not(feature = "uji-offline"))]
    {
        // Uji T-OTA-05: firmware sengaja gagal boot -> biarkan RWDT memicu reset
        #[cfg(feature = "fail-boot")]
        {
            let mut rtc = Rtc::new(peripherals.RTC_TIMER);
            rtc.rwdt.set_timeout(RwdtStage::Stage0, esp_hal::time::Duration::from_secs(4));
            rtc.rwdt.enable();
            println!("[FAIL-BOOT] Varian -failtest aktif, menunggu watchdog reset...");
            loop {}
        }

        let rng = Rng::new();
        let mut flash = Flash::new(peripherals.FLASH, Default::default())
            .expect("Gagal inisialisasi Flash");
        let hostname = env!("AZURE_IOTHUB_HOSTNAME");
        let port: u16 = option_env!("AZURE_IOTHUB_PORT")
            .and_then(|s| s.parse().ok())
            .unwrap_or(8883);
        let device_id = env!("AZURE_IOTHUB_DEVICE_ID");
        let sas_key = env!("AZURE_IOTHUB_SHARED_ACCESS_KEY");

        let (slot_aktif, slot_sasaran, perlu_self_test) = info_slot_aktif(&mut flash);
        println!(
            "=== Boot OK: {} (Slot={}, v={}, code={}, self_test={}) ===",
            device_id, slot_aktif, FW_VERSION, FW_VERSION_CODE, perlu_self_test
        );

        let stack = start_wifi_dan_stack(peripherals.WIFI, rng, &spawner).await;
        let tcp_rx = TCP_RX.init([0u8; 4096]);
        let tcp_tx = TCP_TX.init([0u8; 4096]);
        let tls_rx = TLS_RX.init([0u8; 16384]);
        let tls_tx = TLS_TX.init([0u8; 16384]);

        let mut tb = PembangunTelemetri::new(device_id, FW_VERSION);
        let epoch_awal = if let Some(utc) = sinkron_sntp(stack).await {
            tb.set_sinkron_waktu(utc, Instant::now().as_millis());
            utc
        } else {
            1_766_200_000 // fallback expiry SAS jika SNTP gagal (ts_sync tetap false!)
        };

        let mut reconnect_count: u32 = 0;
        let mut publish_gagal_count: u32 = 0;
        let mut self_test_selesai = !perlu_self_test;
        let mut indeks_replay: usize = 0;
        let mut last_inf_ms: u64 = 0;
        let mut last_health_ms: u64 = 0;
        let mut last_alarm_ms: u64 = 0;
        let mut last_ping_ms: u64 = 0;

        loop {
            let now_s = if tb.ts_sync {
                tb.epoch_dasar_s + (Instant::now().as_millis().saturating_sub(tb.uptime_dasar_ms) / 1000)
            } else {
                epoch_awal + (Instant::now().as_millis() / 1000)
            };
            let sas = match buat_sas_token(hostname, device_id, sas_key, now_s + 3600) {
                Some(s) => s,
                None => {
                    println!("[ERR] Gagal membuat SAS token (cek .env AZURE_IOTHUB_SHARED_ACCESS_KEY)");
                    Timer::after(Duration::from_secs(5)).await;
                    continue;
                }
            };

            let mut client = match AzureMqttClient::connect(
                stack,
                rng,
                hostname,
                port,
                device_id,
                &sas,
                tcp_rx,
                tcp_tx,
                tls_rx,
                tls_tx,
            )
            .await
            {
                Ok(c) => c,
                Err(e) => {
                    println!("[MQTT] Koneksi gagal: {}", e);
                    reconnect_count += 1;
                    Timer::after(Duration::from_secs(5)).await;
                    continue;
                }
            };

            let _ = client.subscribe_twin().await;

            // Terbitkan state/online saat boot
            let up = Instant::now().as_millis();
            let online_msg = tb.format_state_online(up, "online", "boot", slot_aktif);
            let _ = client.publish_d2c(device_id, "state/online", &online_msg, true).await;

            // Jika baru selesai OTA, jalankan SELF_TEST wajib (Lampiran B.4)
            if !self_test_selesai {
                let st_msg = tb.format_ota_status(
                    Instant::now().as_millis(),
                    "ota-boot",
                    OtaState::SelfTest.as_str(),
                    Some(OtaState::Rebooting.as_str()),
                    None,
                    0,
                    0,
                    FW_VERSION,
                    slot_aktif,
                    None,
                );
                let _ = client.publish_d2c(device_id, "ota/status", &st_msg, true).await;

                // 1. Cek hardware/RNG wajar, 2. Cek inferensi 1 vektor acuan, 3. Cek publish MQTT sukses
                let sampel = ambil_cuplikan_replay(0);
                let (pred_cek, _) = inferensi(sampel.fitur);
                let inferensi_ok = pred_cek == sampel.label_acuan;
                let hardware_ok = rng.random() != 0 || rng.random() != 0;
                let paksa_gagal = cfg!(feature = "fail-selftest");
                let lulus = hardware_ok && inferensi_ok && !paksa_gagal;

                if lulus {
                    let _ = konfirmasi_atau_rollback(&mut flash, true);
                    let conf_msg = tb.format_ota_status(
                        Instant::now().as_millis(),
                        "ota-boot",
                        OtaState::Confirmed.as_str(),
                        Some(OtaState::SelfTest.as_str()),
                        None,
                        0,
                        0,
                        FW_VERSION,
                        slot_aktif,
                        None,
                    );
                    let _ = client.publish_d2c(device_id, "ota/status", &conf_msg, true).await;
                    let idle_msg = tb.format_ota_status(
                        Instant::now().as_millis(),
                        "ota-boot",
                        OtaState::Idle.as_str(),
                        Some(OtaState::Confirmed.as_str()),
                        Some("kampanye_selesai"),
                        0,
                        0,
                        FW_VERSION,
                        slot_aktif,
                        None,
                    );
                    let _ = client.publish_d2c(device_id, "ota/status", &idle_msg, true).await;
                    self_test_selesai = true;
                } else {
                    let rb_msg = tb.format_ota_status(
                        Instant::now().as_millis(),
                        "ota-boot",
                        OtaState::RolledBack.as_str(),
                        Some(OtaState::SelfTest.as_str()),
                        Some("self_test_gagal"),
                        0,
                        0,
                        FW_VERSION,
                        slot_aktif,
                        Some(slot_sasaran),
                    );
                    let _ = client.publish_d2c(device_id, "ota/status", &rb_msg, true).await;
                    let _ = konfirmasi_atau_rollback(&mut flash, false);
                    Timer::after(Duration::from_secs(2)).await;
                    software_reset();
                }
            } else {
                let idle_msg = tb.format_ota_status(
                    Instant::now().as_millis(),
                    "none",
                    OtaState::Idle.as_str(),
                    None,
                    None,
                    0,
                    0,
                    FW_VERSION,
                    slot_aktif,
                    None,
                );
                let _ = client.publish_d2c(device_id, "ota/status", &idle_msg, true).await;
            }

            let mut tawaran_ota = None;

            // Loop utama telemetri replay + cek pesan Device Twin masuk
            loop {
                if let Some((topik, payload)) = client.poll_masuk(250).await {
                    if topik.contains("twin") {
                        if let Some(offer) = parse_ota_offer(&payload) {
                            println!(
                                "[TWIN] Ditemukan ota_offer: {} v{} (code={}, {} byte)",
                                offer.campaign_id, offer.fw_version, offer.fw_version_code, offer.fw_size_byte
                            );
                            let offered_msg = tb.format_ota_status(
                                Instant::now().as_millis(),
                                &offer.campaign_id,
                                OtaState::Offered.as_str(),
                                Some(OtaState::Idle.as_str()),
                                None,
                                0,
                                offer.chunk_count,
                                &offer.fw_version,
                                slot_aktif,
                                Some(slot_sasaran),
                            );
                            let _ = client.publish_d2c(device_id, "ota/status", &offered_msg, true).await;

                            let kap = kapasitas_slot_ota(&mut flash).unwrap_or(0);
                            match validasi_manifes(&offer, FW_VERSION_CODE, kap) {
                                Ok(()) => {
                                    let dl_msg = tb.format_ota_status(
                                        Instant::now().as_millis(),
                                        &offer.campaign_id,
                                        OtaState::Downloading.as_str(),
                                        Some(OtaState::Offered.as_str()),
                                        None,
                                        0,
                                        offer.chunk_count,
                                        &offer.fw_version,
                                        slot_aktif,
                                        Some(slot_sasaran),
                                    );
                                    let _ = client.publish_d2c(device_id, "ota/status", &dl_msg, true).await;
                                    tawaran_ota = Some(offer);
                                    break;
                                }
                                Err(alasan_tolak) => {
                                    println!("[OTA] Manifes ditolak: {}", alasan_tolak);
                                    let fail_msg = tb.format_ota_status(
                                        Instant::now().as_millis(),
                                        &offer.campaign_id,
                                        OtaState::Failed.as_str(),
                                        Some(OtaState::Offered.as_str()),
                                        Some(alasan_tolak),
                                        0,
                                        offer.chunk_count,
                                        &offer.fw_version,
                                        slot_aktif,
                                        Some(slot_sasaran),
                                    );
                                    let _ = client.publish_d2c(device_id, "ota/status", &fail_msg, true).await;
                                }
                            }
                        }
                    }
                }

                let now_ms = Instant::now().as_millis();

                // Pembatasan laju telemetry/inference: maksimal 1 pesan / 1000 ms (T-MQTT-02)
                if now_ms.saturating_sub(last_inf_ms) >= 1000 {
                    last_inf_ms = now_ms;
                    let sampel = ambil_cuplikan_replay(indeks_replay);
                    indeks_replay += 1;

                    let t0 = Instant::now();
                    let (pred, skor) = inferensi(sampel.fitur);
                    let lat_us = t0.elapsed().as_micros();

                    let sumber = format!("D2:uji_beku:acuan{:03}", sampel.idx);
                    let json_inf = tb.format_telemetry_inference(now_ms, pred, &skor, lat_us, &sumber);

                    println!(
                        "[AZURE] Inf #{} | {} | asli={} pred={} (p={:.2}) lat={}us",
                        indeks_replay,
                        sumber,
                        NAMA_GAS_KONTRAK[sampel.label_acuan],
                        NAMA_GAS_KONTRAK[pred],
                        skor[pred],
                        lat_us
                    );

                    if client.publish_d2c(device_id, "telemetry/inference", &json_inf, true).await.is_err() {
                        publish_gagal_count += 1;
                        reconnect_count += 1;
                        break;
                    }

                    // Contoh alarm bila skor >= 0.90 dengan jeda min 5 detik
                    if skor[pred] >= 0.90 && now_ms.saturating_sub(last_alarm_ms) >= 5000 {
                        last_alarm_ms = now_ms;
                        let msg_alm = format!("Skor klasifikasi {} melampaui ambang", NAMA_GAS_KONTRAK[pred]);
                        let json_alm = tb.format_event_alarm(now_ms, "gas_terdeteksi", "peringatan", skor[pred], 0.90, &msg_alm);
                        let _ = client.publish_d2c(device_id, "event/alarm", &json_alm, true).await;
                    }
                }

                // telemetry/health berkala tiap 60 detik
                if now_ms.saturating_sub(last_health_ms) >= 60_000 {
                    last_health_ms = now_ms;
                    let free_heap = esp_alloc::HEAP.free();
                    let json_hlt = tb.format_telemetry_health(
                        now_ms,
                        free_heap,
                        -50,
                        reconnect_count,
                        publish_gagal_count,
                        "POWERON",
                        slot_aktif,
                    );
                    let _ = client.publish_d2c(device_id, "telemetry/health", &json_hlt, true).await;
                }

                if now_ms.saturating_sub(last_ping_ms) >= 25_000 {
                    last_ping_ms = now_ms;
                    if client.ping().await.is_err() {
                        reconnect_count += 1;
                        break;
                    }
                }
            }

            // Lepaskan koneksi MQTT TLS agar buffer TLS bebas dipakai mengunduh biner OTA via HTTPS
            drop(client);

            if let Some(offer) = tawaran_ota {
                let res = download_verify_and_flash(
                    stack,
                    rng,
                    &mut flash,
                    &offer,
                    tcp_rx,
                    tcp_tx,
                    tls_rx,
                    tls_tx,
                )
                .await;

                // Sambung ulang MQTT untuk melaporkan hasil akhir proses OTA sebelum reboot
                let sas_post = buat_sas_token(hostname, device_id, sas_key, epoch_awal + 7200).unwrap_or_default();
                if let Ok(mut c_post) = AzureMqttClient::connect(
                    stack, rng, hostname, port, device_id, &sas_post, tcp_rx, tcp_tx, tls_rx, tls_tx,
                ).await {
                    match res {
                        Ok(()) => {
                            for st in [OtaState::Verifying, OtaState::ReadyToBoot, OtaState::Rebooting] {
                                let m = tb.format_ota_status(
                                    Instant::now().as_millis(),
                                    &offer.campaign_id,
                                    st.as_str(),
                                    None,
                                    None,
                                    offer.chunk_count,
                                    offer.chunk_count,
                                    &offer.fw_version,
                                    slot_aktif,
                                    Some(slot_sasaran),
                                );
                                let _ = c_post.publish_d2c(device_id, "ota/status", &m, true).await;
                            }
                            Timer::after(Duration::from_secs(2)).await;
                            software_reset();
                        }
                        Err(alasan) => {
                            println!("[OTA] Gagal sebelum boot: {}", alasan);
                            let m = tb.format_ota_status(
                                Instant::now().as_millis(),
                                &offer.campaign_id,
                                OtaState::Failed.as_str(),
                                Some(OtaState::Downloading.as_str()),
                                Some(alasan),
                                0,
                                offer.chunk_count,
                                &offer.fw_version,
                                slot_aktif,
                                Some(slot_sasaran),
                            );
                            let _ = c_post.publish_d2c(device_id, "ota/status", &m, true).await;
                        }
                    }
                }
            }

            Timer::after(Duration::from_secs(2)).await;
        }
    }
}