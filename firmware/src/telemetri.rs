extern crate alloc;

use alloc::{format, string::String};
use crate::model::{JUMLAH_KELAS, MODEL_ID, MODEL_SHA256};

pub const NAMA_GAS_KONTRAK: [&str; JUMLAH_KELAS] = [
    "etanol",
    "etilena",
    "amonia",
    "asetaldehida",
    "aseton",
    "toluena",
];

/// Konversi Unix epoch (detik) menjadi string UTC ISO-8601 `YYYY-MM-DDTHH:MM:SSZ`
pub fn epoch_ke_iso8601(epoch_s: u64) -> String {
    let sec_of_day = (epoch_s % 86400) as u32;
    let hour = sec_of_day / 3600;
    let minute = (sec_of_day % 3600) / 60;
    let second = sec_of_day % 60;

    // Algoritma Howard Hinnant (civil_from_days) dari epoch 1970-01-01
    let z = (epoch_s / 86400) as i64 + 719_468;
    let era = if z >= 0 { z } else { z - 146_096 } / 146_097;
    let doe = (z - era * 146_097) as u64;
    let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146_096) / 365;
    let y = yoe as i64 + era * 400;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    let year = y + if m <= 2 { 1 } else { 0 };

    format!(
        "{:04}-{:02}-{:02}T{:02}:{:02}:{:02}Z",
        year, m, d, hour, minute, second
    )
}

pub struct PembangunTelemetri {
    pub device_id: &'static str,
    pub fw_version: &'static str,
    pub mode: &'static str,
    pub synthetic: bool,
    pub epoch_dasar_s: u64,
    pub uptime_dasar_ms: u64,
    pub ts_sync: bool,
    seq_counter: u64,
}

impl PembangunTelemetri {
    pub fn new(device_id: &'static str, fw_version: &'static str) -> Self {
        Self {
            device_id,
            fw_version,
            mode: "replay",
            synthetic: false,
            epoch_dasar_s: 0,
            uptime_dasar_ms: 0,
            ts_sync: false,
            seq_counter: 0,
        }
    }

    pub fn set_sinkron_waktu(&mut self, epoch_utc_s: u64, uptime_ms: u64) {
        self.epoch_dasar_s = epoch_utc_s;
        self.uptime_dasar_ms = uptime_ms;
        self.ts_sync = true;
    }

    fn next_msg_id(&mut self, kat: &str) -> String {
        self.seq_counter += 1;
        format!("{}-{}-{:09}", self.device_id, kat, self.seq_counter)
    }

    pub fn timestamp_sekarang(&self, uptime_ms: u64) -> String {
        if self.ts_sync {
            let selisih_s = uptime_ms.saturating_sub(self.uptime_dasar_ms) / 1000;
            epoch_ke_iso8601(self.epoch_dasar_s + selisih_s)
        } else {
            epoch_ke_iso8601(uptime_ms / 1000)
        }
    }

    pub fn format_state_online(
        &mut self,
        uptime_ms: u64,
        status: &str,
        alasan: &str,
        slot_aktif: &str,
    ) -> String {
        let msg_id = self.next_msg_id("sta");
        let ts = self.timestamp_sekarang(uptime_ms);
        format!(
            "{{\"schema_version\":\"1.0\",\"topic_category\":\"state/online\",\
             \"device_id\":\"{}\",\"msg_id\":\"{}\",\"ts\":\"{}\",\"ts_sync\":{},\
             \"uptime_ms\":{},\"fw_version\":\"{}\",\"mode\":\"{}\",\"synthetic\":{},\
             \"status\":\"{}\",\"alasan\":\"{}\",\"slot_aktif\":\"{}\"}}",
            self.device_id,
            msg_id,
            ts,
            self.ts_sync,
            uptime_ms,
            self.fw_version,
            self.mode,
            self.synthetic,
            status,
            alasan,
            slot_aktif
        )
    }

    pub fn format_telemetry_inference(
        &mut self,
        uptime_ms: u64,
        label_idx: usize,
        skor: &[f32; JUMLAH_KELAS],
        latensi_us: u64,
        sumber_cuplikan: &str,
    ) -> String {
        let msg_id = self.next_msg_id("inf");
        let ts = self.timestamp_sekarang(uptime_ms);
        let label = NAMA_GAS_KONTRAK[label_idx];
        format!(
            "{{\"schema_version\":\"1.0\",\"topic_category\":\"telemetry/inference\",\
             \"device_id\":\"{}\",\"msg_id\":\"{}\",\"ts\":\"{}\",\"ts_sync\":{},\
             \"uptime_ms\":{},\"fw_version\":\"{}\",\"mode\":\"{}\",\"synthetic\":{},\
             \"dataset\":\"D2\",\"model_id\":\"{}\",\"model_sha256\":\"{}\",\
             \"tugas\":\"klasifikasi\",\"label\":\"{}\",\"label_idx\":{},\
             \"skor\":[{:.4},{:.4},{:.4},{:.4},{:.4},{:.4}],\
             \"nilai\":null,\"nilai_satuan\":null,\"latensi_inferensi_us\":{},\
             \"sumber_cuplikan\":\"{}\"}}",
            self.device_id,
            msg_id,
            ts,
            self.ts_sync,
            uptime_ms,
            self.fw_version,
            self.mode,
            self.synthetic,
            MODEL_ID,
            MODEL_SHA256,
            label,
            label_idx,
            skor[0],
            skor[1],
            skor[2],
            skor[3],
            skor[4],
            skor[5],
            latensi_us,
            sumber_cuplikan
        )
    }

    pub fn format_telemetry_health(
        &mut self,
        uptime_ms: u64,
        heap_bebas_byte: usize,
        rssi_dbm: i32,
        reconnect_count: u32,
        publish_gagal_count: u32,
        reset_reason: &str,
        slot_aktif: &str,
    ) -> String {
        let msg_id = self.next_msg_id("hlt");
        let ts = self.timestamp_sekarang(uptime_ms);
        format!(
            "{{\"schema_version\":\"1.0\",\"topic_category\":\"telemetry/health\",\
             \"device_id\":\"{}\",\"msg_id\":\"{}\",\"ts\":\"{}\",\"ts_sync\":{},\
             \"uptime_ms\":{},\"fw_version\":\"{}\",\"mode\":\"{}\",\"synthetic\":{},\
             \"heap_bebas_byte\":{},\"rssi_dbm\":{},\"reconnect_count\":{},\
             \"publish_gagal_count\":{},\"reset_reason\":\"{}\",\"slot_aktif\":\"{}\"}}",
            self.device_id,
            msg_id,
            ts,
            self.ts_sync,
            uptime_ms,
            self.fw_version,
            self.mode,
            self.synthetic,
            heap_bebas_byte,
            rssi_dbm,
            reconnect_count,
            publish_gagal_count,
            reset_reason,
            slot_aktif
        )
    }

    pub fn format_event_alarm(
        &mut self,
        uptime_ms: u64,
        jenis: &str,
        tingkat: &str,
        nilai_pemicu: f32,
        ambang: f32,
        pesan: &str,
    ) -> String {
        let msg_id = self.next_msg_id("alm");
        let ts = self.timestamp_sekarang(uptime_ms);
        format!(
            "{{\"schema_version\":\"1.0\",\"topic_category\":\"event/alarm\",\
             \"device_id\":\"{}\",\"msg_id\":\"{}\",\"ts\":\"{}\",\"ts_sync\":{},\
             \"uptime_ms\":{},\"fw_version\":\"{}\",\"mode\":\"{}\",\"synthetic\":{},\
             \"jenis\":\"{}\",\"tingkat\":\"{}\",\"nilai_pemicu\":{:.4},\
             \"ambang\":{:.4},\"pesan\":\"{}\"}}",
            self.device_id,
            msg_id,
            ts,
            self.ts_sync,
            uptime_ms,
            self.fw_version,
            self.mode,
            self.synthetic,
            jenis,
            tingkat,
            nilai_pemicu,
            ambang,
            pesan
        )
    }

    pub fn format_ota_status(
        &mut self,
        uptime_ms: u64,
        campaign_id: &str,
        state: &str,
        state_sebelumnya: Option<&str>,
        alasan: Option<&str>,
        chunk_diterima: usize,
        chunk_total: usize,
        fw_sasaran: &str,
        slot_aktif: &str,
        slot_sasaran: Option<&str>,
    ) -> String {
        let msg_id = self.next_msg_id("ota");
        let ts = self.timestamp_sekarang(uptime_ms);
        let prev_json = match state_sebelumnya {
            Some(s) => format!("\"{}\"", s),
            None => String::from("null"),
        };
        let alasan_json = match alasan {
            Some(s) => format!("\"{}\"", s),
            None => String::from("null"),
        };
        let sasaran_json = match slot_sasaran {
            Some(s) => format!("\"{}\"", s),
            None => String::from("null"),
        };

        format!(
            "{{\"schema_version\":\"1.0\",\"topic_category\":\"ota/status\",\
             \"device_id\":\"{}\",\"msg_id\":\"{}\",\"ts\":\"{}\",\"ts_sync\":{},\
             \"uptime_ms\":{},\"fw_version\":\"{}\",\"mode\":\"{}\",\"synthetic\":{},\
             \"campaign_id\":\"{}\",\"state\":\"{}\",\"state_sebelumnya\":{},\
             \"alasan\":{},\"chunk_diterima\":{},\"chunk_total\":{},\
             \"fw_version_berjalan\":\"{}\",\"fw_version_sasaran\":\"{}\",\
             \"slot_aktif\":\"{}\",\"slot_sasaran\":{}}}",
            self.device_id,
            msg_id,
            ts,
            self.ts_sync,
            uptime_ms,
            self.fw_version,
            self.mode,
            self.synthetic,
            campaign_id,
            state,
            prev_json,
            alasan_json,
            chunk_diterima,
            chunk_total,
            self.fw_version,
            fw_sasaran,
            slot_aktif,
            sasaran_json
        )
    }
}