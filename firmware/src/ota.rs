extern crate alloc;

use alloc::{format, string::String, vec, vec::Vec};
use embassy_net::{dns::DnsQueryType, tcp::TcpSocket, Stack};
use embassy_time::{Duration, Timer};
use embedded_io_async::Write;
use embedded_tls::{Aes128GcmSha256, TlsConfig, TlsConnection, TlsContext, UnsecureProvider};
use esp_bootloader_esp_idf::{
    ota::OtaImageState,
    ota_updater::OtaUpdater,
    partitions::{AppPartitionSubType, PARTITION_TABLE_MAX_LEN},
};
use esp_hal::{flash::Flash, rng::Rng, Blocking};
use esp_println::println;
use sha2::{Digest, Sha256};

pub struct EspRng06(pub Rng);

impl rand_core::RngCore for EspRng06 {
    fn next_u32(&mut self) -> u32 {
        self.0.random()
    }
    fn next_u64(&mut self) -> u64 {
        ((self.0.random() as u64) << 32) | (self.0.random() as u64)
    }
    fn fill_bytes(&mut self, dest: &mut [u8]) {
        for chunk in dest.chunks_mut(4) {
            let r = self.0.random().to_le_bytes();
            chunk.copy_from_slice(&r[..chunk.len()]);
        }
    }
    fn try_fill_bytes(&mut self, dest: &mut [u8]) -> Result<(), rand_core::Error> {
        self.fill_bytes(dest);
        Ok(())
    }
}

impl rand_core::CryptoRng for EspRng06 {}

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum OtaState {
    Idle,
    Offered,
    Downloading,
    Verifying,
    ReadyToBoot,
    Rebooting,
    SelfTest,
    Confirmed,
    Failed,
    RolledBack,
}

impl OtaState {
    pub fn as_str(&self) -> &'static str {
        match self {
            OtaState::Idle => "IDLE",
            OtaState::Offered => "OFFERED",
            OtaState::Downloading => "DOWNLOADING",
            OtaState::Verifying => "VERIFYING",
            OtaState::ReadyToBoot => "READY_TO_BOOT",
            OtaState::Rebooting => "REBOOTING",
            OtaState::SelfTest => "SELF_TEST",
            OtaState::Confirmed => "CONFIRMED",
            OtaState::Failed => "FAILED",
            OtaState::RolledBack => "ROLLED_BACK",
        }
    }
}

#[derive(Clone)]
pub struct OtaOffer {
    pub campaign_id: String,
    pub fw_version: String,
    pub fw_version_code: u32,
    pub min_fw_version_code: u32,
    pub fw_sha256: String,
    pub fw_size_byte: usize,
    pub chunk_count: usize,
    pub allow_downgrade: bool,
    pub firmware_url: String,
}

pub fn slot_label(sub: AppPartitionSubType) -> &'static str {
    match sub {
        AppPartitionSubType::Ota1 => "B",
        _ => "A",
    }
}

pub fn info_slot_aktif(flash: &mut Flash<'_, Blocking>) -> (&'static str, &'static str, bool) {
    let mut ota_buf = [0u8; PARTITION_TABLE_MAX_LEN];
    if let Ok(mut ota) = OtaUpdater::new(flash, &mut ota_buf) {
        let aktif = ota.selected_partition().map(slot_label).unwrap_or("A");
        let sasaran = if aktif == "A" { "B" } else { "A" };
        let perlu_uji_mandiri = matches!(
            ota.current_ota_state(),
            Ok(OtaImageState::New) | Ok(OtaImageState::PendingVerify)
        );
        return (aktif, sasaran, perlu_uji_mandiri);
    }
    ("A", "B", false)
}

pub fn konfirmasi_atau_rollback(
    flash: &mut Flash<'_, Blocking>,
    lulus_uji_mandiri: bool,
) -> Result<(), &'static str> {
    let mut ota_buf = [0u8; PARTITION_TABLE_MAX_LEN];
    let mut ota =
        OtaUpdater::new(flash, &mut ota_buf).map_err(|_| "Gagal buka OtaUpdater")?;

    if lulus_uji_mandiri {
        ota.set_current_ota_state(OtaImageState::Valid)
            .map_err(|_| "Gagal menandai slot Valid")?;
    } else {
        let _ = ota.set_current_ota_state(OtaImageState::Invalid);
        ota.activate_next_partition()
            .map_err(|_| "Gagal mengaktifkan kembali slot lama")?;
        let _ = ota.set_current_ota_state(OtaImageState::Valid);
    }
    Ok(())
}

pub fn validasi_manifes(
    offer: &OtaOffer,
    fw_code_berjalan: u32,
    kapasitas_slot: usize,
) -> Result<(), &'static str> {
    if offer.fw_sha256.len() != 64 || !offer.firmware_url.starts_with("https://") {
        return Err("manifes_tidak_sah");
    }
    if fw_code_berjalan < offer.min_fw_version_code {
        return Err("manifes_tidak_sah");
    }
    if offer.fw_version_code <= fw_code_berjalan && !offer.allow_downgrade {
        return Err("versi_turun");
    }
    if offer.fw_size_byte == 0 || offer.fw_size_byte > kapasitas_slot {
        return Err("ukuran_melebihi_slot");
    }
    Ok(())
}

pub fn kapasitas_slot_ota(flash: &mut Flash<'_, Blocking>) -> Result<usize, &'static str> {
    let mut ota_buf = [0u8; PARTITION_TABLE_MAX_LEN];
    let mut ota =
        OtaUpdater::new(flash, &mut ota_buf).map_err(|_| "manifes_tidak_sah")?;
    let (part, _) = ota.next_partition().map_err(|_| "manifes_tidak_sah")?;
    Ok(part.partition_size())
}

fn find_key_value_start<'a>(json: &'a str, key: &str) -> Option<&'a str> {
    let pat = format!("\"{}\"", key);
    let pos = json.find(&pat)?;
    let rest = &json[pos + pat.len()..];
    let colon = rest.find(':')?;
    Some(rest[colon + 1..].trim_start())
}

fn extract_json_str(json: &str, key: &str) -> Option<String> {
    let val = find_key_value_start(json, key)?;
    if !val.starts_with('"') {
        return None;
    }
    let mut out = String::new();
    let bytes = val.as_bytes();
    let mut i = 1;
    while i < bytes.len() {
        if bytes[i] == b'\\' && i + 1 < bytes.len() {
            match bytes[i + 1] {
                b'"' => {
                    out.push('"');
                    i += 2;
                    continue;
                }
                b'/' => {
                    out.push('/');
                    i += 2;
                    continue;
                }
                b'\\' => {
                    out.push('\\');
                    i += 2;
                    continue;
                }
                b'u' if i + 5 < bytes.len() => {
                    if let Ok(code) = u16::from_str_radix(&val[i + 2..i + 6], 16) {
                        if let Some(ch) = char::from_u32(code as u32) {
                            out.push(ch);
                            i += 6;
                            continue;
                        }
                    }
                }
                _ => {}
            }
        }
        if bytes[i] == b'"' {
            return Some(out);
        }
        let ch_str = &val[i..];
        let ch = ch_str.chars().next()?;
        out.push(ch);
        i += ch.len_utf8();
    }
    None
}

fn extract_json_u64(json: &str, key: &str) -> Option<u64> {
    let val = find_key_value_start(json, key)?;
    let end = val
        .find(|c: char| !c.is_ascii_digit())
        .unwrap_or(val.len());
    if end == 0 {
        return None;
    }
    val[..end].parse::<u64>().ok()
}

fn extract_json_bool(json: &str, key: &str) -> Option<bool> {
    let val = find_key_value_start(json, key)?;
    if val.starts_with("true") {
        Some(true)
    } else if val.starts_with("false") {
        Some(false)
    } else {
        None
    }
}

fn extract_json_object<'a>(json: &'a str, key: &str) -> Option<&'a str> {
    let val = find_key_value_start(json, key)?;
    if !val.starts_with('{') {
        return None;
    }
    let mut depth = 0i32;
    let mut in_str = false;
    let mut esc = false;
    for (idx, ch) in val.char_indices() {
        if in_str {
            if esc {
                esc = false;
            } else if ch == '\\' {
                esc = true;
            } else if ch == '"' {
                in_str = false;
            }
            continue;
        }
        match ch {
            '"' => in_str = true,
            '{' => depth += 1,
            '}' => {
                depth -= 1;
                if depth == 0 {
                    return Some(&val[..=idx]);
                }
            }
            _ => {}
        }
    }
    None
}

/// Ekstrak `ota_offer` dari payload Device Twin Azure IoT Hub (`desired` atau `PATCH`)
pub fn parse_ota_offer(payload: &str) -> Option<OtaOffer> {
    let block = extract_json_object(payload, "ota_offer").unwrap_or(payload);
    let firmware_url = extract_json_str(block, "firmware_url")
        .or_else(|| extract_json_str(payload, "firmware_url"))?;
    if !firmware_url.starts_with("https://") {
        return None;
    }
    let fw_sha256 = extract_json_str(block, "fw_sha256")?;
    let fw_size_byte = extract_json_u64(block, "fw_size_byte")? as usize;
    let fw_version = extract_json_str(block, "fw_version")
        .or_else(|| extract_json_str(payload, "target_version"))
        .unwrap_or_else(|| String::from("1.1.0"));
    let fw_version_code = extract_json_u64(block, "fw_version_code").unwrap_or(10100) as u32;
    let min_fw_version_code = extract_json_u64(block, "min_fw_version_code").unwrap_or(0) as u32;
    let chunk_count = extract_json_u64(block, "chunk_count")
        .unwrap_or(((fw_size_byte + 1023) / 1024) as u64) as usize;
    let campaign_id = extract_json_str(block, "campaign_id")
        .or_else(|| extract_json_str(payload, "campaign_id"))
        .unwrap_or_else(|| String::from("ota-campaign"));
    let allow_downgrade = extract_json_bool(block, "allow_downgrade").unwrap_or(false);

    Some(OtaOffer {
        campaign_id,
        fw_version,
        fw_version_code,
        min_fw_version_code,
        fw_sha256: fw_sha256.to_ascii_lowercase(),
        fw_size_byte,
        chunk_count,
        allow_downgrade,
        firmware_url,
    })
}

fn parse_https_url(url: &str) -> Option<(&str, &str)> {
    let rest = url.strip_prefix("https://")?;
    let slash = rest.find('/')?;
    Some((&rest[..slash], &rest[slash..]))
}

fn find_header_end(buf: &[u8]) -> Option<usize> {
    buf.windows(4).position(|w| w == b"\r\n\r\n").map(|p| p + 4)
}

fn parse_content_length(headers: &str) -> Option<usize> {
    for line in headers.lines() {
        let lower = line.to_ascii_lowercase();
        if let Some(rest) = lower.strip_prefix("content-length:") {
            return rest.trim().parse::<usize>().ok();
        }
    }
    None
}

fn to_hex_lower(bytes: &[u8]) -> String {
    const HEX: &[u8; 16] = b"0123456789abcdef";
    let mut s = String::with_capacity(bytes.len() * 2);
    for &b in bytes {
        s.push(HEX[(b >> 4) as usize] as char);
        s.push(HEX[(b & 0x0F) as usize] as char);
    }
    s
}

/// Unduh `.bin` via HTTPS (chunk 4096 byte sesuai sektor flash), tulis ke slot pasif secara idempoten,
/// verifikasi SHA-256, lalu aktifkan slot baru dengan status `New`.
pub async fn download_verify_and_flash(
    stack: Stack<'static>,
    rng: Rng,
    flash: &mut Flash<'_, Blocking>,
    offer: &OtaOffer,
    tcp_rx: &mut [u8],
    tcp_tx: &mut [u8],
    tls_rx: &mut [u8],
    tls_tx: &mut [u8],
) -> Result<(), &'static str> {
    let (host, path_and_query) =
        parse_https_url(&offer.firmware_url).ok_or("manifes_tidak_sah")?;

    let mut ota_buf = [0u8; PARTITION_TABLE_MAX_LEN];
    let mut ota =
        OtaUpdater::new(flash, &mut ota_buf).map_err(|_| "tulis_flash_gagal")?;

    let part_size = {
        let (part, sub) = ota.next_partition().map_err(|_| "tulis_flash_gagal")?;
        println!(
            "[OTA] Target partisi: {:?} (kapasitas {} byte)",
            sub,
            part.partition_size()
        );
        part.partition_size()
    };

    if offer.fw_size_byte == 0 || offer.fw_size_byte > part_size {
        return Err("ukuran_melebihi_slot");
    }

    let remote_ip = stack
        .dns_query(host, DnsQueryType::A)
        .await
        .ok()
        .and_then(|addrs| addrs.first().copied())
        .ok_or("unduh_tidak_lengkap")?;

    let mut hasher = Sha256::new();
    let mut offset: usize = 0;
    const CHUNK: usize = 4096;

    {
        let (mut next_part, _) = ota.next_partition().map_err(|_| "tulis_flash_gagal")?;

        while offset < offer.fw_size_byte {
            let mut sock = TcpSocket::new(stack, tcp_rx, tcp_tx);
            sock.set_timeout(Some(Duration::from_secs(20)));
            sock.connect((remote_ip, 443))
                .await
                .map_err(|_| "unduh_tidak_lengkap")?;

            let tls_cfg = TlsConfig::new()
                .with_server_name(host)
                .enable_rsa_signatures();
            let mut tls = TlsConnection::new(sock, tls_rx, tls_tx);
            tls.open(TlsContext::new(
                &tls_cfg,
                UnsecureProvider::new::<Aes128GcmSha256>(EspRng06(rng)),
            ))
            .await
            .map_err(|_| "unduh_tidak_lengkap")?;

            while offset < offer.fw_size_byte {
                let want = core::cmp::min(CHUNK, offer.fw_size_byte - offset);
                let end_byte = offset + want - 1;

                let req = format!(
                    "GET {} HTTP/1.1\r\nHost: {}\r\nRange: bytes={}-{}\r\nConnection: keep-alive\r\n\r\n",
                    path_and_query, host, offset, end_byte
                );
                if tls.write_all(req.as_bytes()).await.is_err() || tls.flush().await.is_err() {
                    break;
                }

                let mut hdr_buf = Vec::with_capacity(1024);
                let mut tmp = [0u8; 512];
                let mut hdr_end = None;
                while hdr_end.is_none() {
                    let n = match tls.read(&mut tmp).await {
                        Ok(n) if n > 0 => n,
                        _ => break,
                    };
                    hdr_buf.extend_from_slice(&tmp[..n]);
                    hdr_end = find_header_end(&hdr_buf);
                    if hdr_buf.len() > 8192 {
                        return Err("unduh_tidak_lengkap");
                    }
                }
                let hdr_len = match hdr_end {
                    Some(n) => n,
                    None => break,
                };
                let hdr_str = core::str::from_utf8(&hdr_buf[..hdr_len])
                    .map_err(|_| "unduh_tidak_lengkap")?;
                if !hdr_str.contains(" 206 ") && !hdr_str.contains(" 200 ") {
                    println!("[OTA] HTTP status error:\n{}", hdr_str);
                    return Err("unduh_tidak_lengkap");
                }
                let content_len = parse_content_length(hdr_str).unwrap_or(want);

                let mut chunk_data = Vec::with_capacity(content_len);
                chunk_data.extend_from_slice(&hdr_buf[hdr_len..]);
                while chunk_data.len() < content_len {
                    let sisa = content_len - chunk_data.len();
                    let baca = core::cmp::min(sisa, tmp.len());
                    match tls.read(&mut tmp[..baca]).await {
                        Ok(n) if n > 0 => chunk_data.extend_from_slice(&tmp[..n]),
                        _ => break,
                    }
                }
                if chunk_data.len() < want {
                    break;
                }

                hasher.update(&chunk_data[..want]);

                // Penulisan idempoten berbasis offset (erase 4KB sektor lalu tulis)
                next_part
                    .erase(offset as u32, (offset + CHUNK) as u32)
                    .map_err(|_| "tulis_flash_gagal")?;

                let mut aligned = vec![0xFFu8; (want + 3) & !3];
                aligned[..want].copy_from_slice(&chunk_data[..want]);
                next_part
                    .write(offset as u32, &aligned)
                    .map_err(|_| "tulis_flash_gagal")?;

                offset += want;
                if offset % (CHUNK * 16) == 0 || offset == offer.fw_size_byte {
                    let persen = (offset * 100) / offer.fw_size_byte;
                    println!(
                        "[OTA] Unduh & Flash: {}% ({}/{} byte)",
                        persen, offset, offer.fw_size_byte
                    );
                }
            }
            Timer::after(Duration::from_millis(50)).await;
        }
    }

    let digest_hex = to_hex_lower(&hasher.finalize());
    println!("[OTA] SHA-256 hasil  : {}", digest_hex);
    println!("[OTA] SHA-256 manifes: {}", offer.fw_sha256);
    if digest_hex != offer.fw_sha256 {
        return Err("hash_tidak_cocok");
    }

    ota.activate_next_partition()
        .map_err(|_| "tulis_flash_gagal")?;
    let _ = ota.set_current_ota_state(OtaImageState::New);
    Ok(())
}