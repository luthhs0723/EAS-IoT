extern crate alloc;

use alloc::{format, string::String, vec::Vec};
use base64::{engine::general_purpose::STANDARD as B64, Engine};
use embassy_executor::Spawner;
use embassy_net::{
    dns::DnsQueryType,
    tcp::TcpSocket,
    udp::{PacketMetadata, UdpSocket},
    DhcpConfig, IpAddress, Runner, Stack, StackResources,
};
use embassy_time::{Duration, Timer};
use embedded_io_async::{Read, Write};
use embedded_tls::{Aes128GcmSha256, TlsConfig, TlsConnection, TlsContext, UnsecureProvider};
use esp_hal::{peripherals::WIFI, rng::Rng};
use esp_println::println;
use esp_radio::wifi::{
    sta::StationConfig, AuthenticationMethodConfig, Config, ControllerConfig, Interface,
    WifiController,
};
use hmac::{Hmac, Mac};
use sha2::Sha256;
use static_cell::StaticCell;

use crate::ota::EspRng06;

type HmacSha256 = Hmac<Sha256>;

const WIFI_SSID: &str = env!("WIFI_SSID");
const WIFI_PASSWORD: &str = env!("WIFI_PASSWORD");

static STACK_RES: StaticCell<StackResources<4>> = StaticCell::new();

#[embassy_executor::task]
async fn wifi_connection_task(mut controller: WifiController<'static>) {
    loop {
        println!("[WIFI] Menyambung ke {}...", WIFI_SSID);
        match controller.connect_async().await {
            Ok(_) => {
                println!("[WIFI] Terhubung!");
                let _ = controller.wait_for_disconnect_async().await;
                println!("[WIFI] Terputus, mencoba sambung ulang...");
            }
            Err(e) => {
                println!("[WIFI] Gagal konek: {:?}", e);
            }
        }
        Timer::after(Duration::from_millis(3000)).await;
    }
}

#[embassy_executor::task]
async fn net_runner_task(mut runner: Runner<'static, Interface>) {
    runner.run().await
}

pub async fn start_wifi_dan_stack(
    wifi: WIFI<'static>,
    rng: Rng,
    spawner: &Spawner,
) -> Stack<'static> {
    let station_config = Config::Station(
        StationConfig::default()
            .with_ssid(WIFI_SSID.try_into().expect("SSID tidak valid"))
            .with_authentication(AuthenticationMethodConfig::Wpa2Personal(
                WIFI_PASSWORD.try_into().expect("Password Wi-Fi tidak valid"),
            )),
    );

    let wifi_interface = Interface::station();
    let controller = WifiController::new(
        wifi,
        ControllerConfig::default().with_initial_config(station_config),
    )
    .expect("Gagal inisialisasi Wi-Fi");

    let net_seed = (rng.random() as u64) | ((rng.random() as u64) << 32);
    let net_config = embassy_net::Config::dhcpv4(DhcpConfig::default());
    let resources = STACK_RES.init(StackResources::<4>::new());
    let (stack, runner) = embassy_net::new(wifi_interface, net_config, resources, net_seed);

    spawner.spawn(wifi_connection_task(controller).expect("Gagal spawn task Wi-Fi"));
    spawner.spawn(net_runner_task(runner).expect("Gagal spawn task net"));

    println!("[NET] Menunggu link & DHCP IP...");
    while !stack.is_link_up() {
        Timer::after(Duration::from_millis(300)).await;
    }
    loop {
        if let Some(cfg) = stack.config_v4() {
            println!("[NET] IP ESP32-S3: {}", cfg.address);
            break;
        }
        Timer::after(Duration::from_millis(300)).await;
    }
    stack
}

/// Sinkronisasi waktu UTC via SNTP (UDP port 123)
pub async fn sinkron_sntp(stack: Stack<'static>) -> Option<u64> {
    let server_ip = match stack.dns_query("pool.ntp.org", DnsQueryType::A).await {
        Ok(addrs) if !addrs.is_empty() => addrs[0],
        _ => IpAddress::v4(216, 239, 35, 0),
    };

    let mut rx_meta = [PacketMetadata::EMPTY; 2];
    let mut rx_buf = [0u8; 128];
    let mut tx_meta = [PacketMetadata::EMPTY; 2];
    let mut tx_buf = [0u8; 128];
    let mut udp = UdpSocket::new(stack, &mut rx_meta, &mut rx_buf, &mut tx_meta, &mut tx_buf);
    if udp.bind(12345).is_err() {
        println!("[SNTP] Gagal bind UDP port 12345");
        return None;
    }

    let mut pkt = [0u8; 48];
    pkt[0] = 0x1B;

    for percobaan in 1..=3 {
        if udp.send_to(&pkt, (server_ip, 123)).await.is_ok() {
            let mut resp = [0u8; 48];
            let deadline = embassy_time::Instant::now() + Duration::from_secs(3);
            while embassy_time::Instant::now() < deadline {
                if let Ok(Ok((n, _))) =
                    embassy_time::with_timeout(Duration::from_secs(2), udp.recv_from(&mut resp)).await
                {
                    if n >= 48 {
                        let ntp_sec = u32::from_be_bytes([resp[40], resp[41], resp[42], resp[43]]) as u64;
                        if ntp_sec > 2_208_988_800 {
                            let unix_s = ntp_sec - 2_208_988_800;
                            println!("[SNTP] Sinkron UTC berhasil (percobaan {}): epoch={}", percobaan, unix_s);
                            return Some(unix_s);
                        }
                    }
                }
            }
        }
        Timer::after(Duration::from_millis(500)).await;
    }
    println!("[SNTP] Gagal sinkronisasi; ts_sync akan tetap false.");
    None
}

fn url_encode_komponen(s: &str) -> String {
    let mut out = String::with_capacity(s.len() + 16);
    for b in s.bytes() {
        match b {
            b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'-' | b'_' | b'.' | b'~' => {
                out.push(b as char);
            }
            _ => out.push_str(&format!("%{:02X}", b)),
        }
    }
    out
}

pub fn buat_sas_token(hostname: &str, device_id: &str, key_b64: &str, expiry_s: u64) -> Option<String> {
    let raw_key = B64.decode(key_b64.trim()).ok()?;
    let resource = format!("{}/devices/{}", hostname, device_id);
    let sr = url_encode_komponen(&resource);
    let to_sign = format!("{}\n{}", sr, expiry_s);

    let mut mac = HmacSha256::new_from_slice(&raw_key).ok()?;
    mac.update(to_sign.as_bytes());
    let sig_bytes = mac.finalize().into_bytes();
    let sig_b64 = B64.encode(sig_bytes);
    let sig_enc = url_encode_komponen(&sig_b64);

    Some(format!(
        "SharedAccessSignature sr={}&sig={}&se={}",
        sr, sig_enc, expiry_s
    ))
}

fn push_remaining_len(buf: &mut Vec<u8>, mut len: usize) {
    loop {
        let mut digit = (len % 128) as u8;
        len /= 128;
        if len > 0 {
            digit |= 0x80;
        }
        buf.push(digit);
        if len == 0 {
            break;
        }
    }
}

fn push_mqtt_str(buf: &mut Vec<u8>, s: &str) {
    let b = s.as_bytes();
    buf.push((b.len() >> 8) as u8);
    buf.push((b.len() & 0xFF) as u8);
    buf.extend_from_slice(b);
}

pub struct AzureMqttClient<'a> {
    tls: TlsConnection<'a, TcpSocket<'a>, Aes128GcmSha256>,
    next_pkt_id: u16,
}

impl<'a> AzureMqttClient<'a> {
    pub async fn connect(
        stack: Stack<'static>,
        rng: Rng,
        hostname: &str,
        port: u16,
        device_id: &str,
        sas_token: &str,
        tcp_rx: &'a mut [u8],
        tcp_tx: &'a mut [u8],
        tls_rx: &'a mut [u8],
        tls_tx: &'a mut [u8],
    ) -> Result<Self, &'static str> {
        let ip = stack
            .dns_query(hostname, DnsQueryType::A)
            .await
            .ok()
            .and_then(|a| a.first().copied())
            .ok_or("DNS IoT Hub gagal")?;

        println!("[TCP] Menghubungi {}:{}...", ip, port);
        let mut sock = TcpSocket::new(stack, tcp_rx, tcp_tx);
        sock.set_timeout(Some(Duration::from_secs(20)));
        sock.connect((ip, port)).await.map_err(|_| "TCP connect 8883 gagal")?;

        let tls_cfg = TlsConfig::new()
            .with_server_name(hostname)
            .enable_rsa_signatures();
        let mut tls = TlsConnection::new(sock, tls_rx, tls_tx);
        tls.open(TlsContext::new(
            &tls_cfg,
            UnsecureProvider::new::<Aes128GcmSha256>(EspRng06(rng)),
        ))
        .await
        .map_err(|e| {
            println!("[TLS] Detail error ({}): {:?}", hostname, e);
            "TLS handshake IoT Hub gagal"
        })?;

        let username = format!("{}/{}/?api-version=2021-04-12", hostname, device_id);
        let mut var_payload = Vec::with_capacity(256);
        push_mqtt_str(&mut var_payload, "MQTT");
        var_payload.push(4);
        var_payload.push(0xC2);
        var_payload.push(0);
        var_payload.push(60);
        push_mqtt_str(&mut var_payload, device_id);
        push_mqtt_str(&mut var_payload, &username);
        push_mqtt_str(&mut var_payload, sas_token);

        let mut pkt = Vec::with_capacity(4 + var_payload.len());
        pkt.push(0x10);
        push_remaining_len(&mut pkt, var_payload.len());
        pkt.extend_from_slice(&var_payload);

        tls.write_all(&pkt).await.map_err(|_| "Kirim CONNECT gagal")?;
        tls.flush().await.map_err(|_| "Flush CONNECT gagal")?;

        let mut connack = [0u8; 4];
        tls.read_exact(&mut connack).await.map_err(|_| "Baca CONNACK gagal")?;
        if connack[0] != 0x20 || connack[3] != 0 {
            println!("[MQTT] CONNACK ditolak kode={}", connack[3]);
            return Err("MQTT CONNACK ditolak IoT Hub");
        }

        println!("[MQTT] Terhubung ke Azure IoT Hub!");
        Ok(Self { tls, next_pkt_id: 1 })
    }

    fn alloc_pkt_id(&mut self) -> u16 {
        let id = self.next_pkt_id;
        self.next_pkt_id = self.next_pkt_id.wrapping_add(1).max(1);
        id
    }

    pub async fn subscribe_twin(&mut self) -> Result<(), &'static str> {
        let topics = [
            "$iothub/twin/res/#",
            "$iothub/twin/PATCH/properties/desired/#",
        ];
        for t in topics {
            let pid = self.alloc_pkt_id();
            let mut body = Vec::with_capacity(8 + t.len());
            body.push((pid >> 8) as u8);
            body.push((pid & 0xFF) as u8);
            push_mqtt_str(&mut body, t);
            body.push(0);

            let mut pkt = Vec::with_capacity(4 + body.len());
            pkt.push(0x82);
            push_remaining_len(&mut pkt, body.len());
            pkt.extend_from_slice(&body);
            self.tls.write_all(&pkt).await.map_err(|_| "Kirim SUBSCRIBE gagal")?;
        }
        self.tls.flush().await.map_err(|_| "Flush SUBSCRIBE gagal")?;

        self.publish_raw("$iothub/twin/GET/?$rid=1", b"", false).await?;
        Ok(())
    }

    pub async fn publish_d2c(
        &mut self,
        device_id: &str,
        topic_category: &str,
        payload_json: &str,
        qos1: bool,
    ) -> Result<(), &'static str> {
        let kat_enc = url_encode_komponen(topic_category);
        let topic = format!(
            "devices/{}/messages/events/$.ct=application%2Fjson&$.ce=utf-8&topic_category={}",
            device_id, kat_enc
        );
        self.publish_raw(&topic, payload_json.as_bytes(), qos1).await
    }

    pub async fn publish_raw(
        &mut self,
        topic: &str,
        payload: &[u8],
        qos1: bool,
    ) -> Result<(), &'static str> {
        let mut body = Vec::with_capacity(4 + topic.len() + payload.len());
        push_mqtt_str(&mut body, topic);
        if qos1 {
            let pid = self.alloc_pkt_id();
            body.push((pid >> 8) as u8);
            body.push((pid & 0xFF) as u8);
        }
        body.extend_from_slice(payload);

        let mut pkt = Vec::with_capacity(4 + body.len());
        pkt.push(if qos1 { 0x32 } else { 0x30 });
        push_remaining_len(&mut pkt, body.len());
        pkt.extend_from_slice(&body);

        self.tls.write_all(&pkt).await.map_err(|_| "MQTT write gagal")?;
        self.tls.flush().await.map_err(|_| "MQTT flush gagal")?;
        Ok(())
    }

    pub async fn ping(&mut self) -> Result<(), &'static str> {
        self.tls.write_all(&[0xC0, 0x00]).await.map_err(|_| "PINGREQ gagal")?;
        self.tls.flush().await.map_err(|_| "PINGREQ flush gagal")?;
        Ok(())
    }

    pub async fn poll_masuk(&mut self, timeout_ms: u64) -> Option<(String, String)> {
        let mut hdr = [0u8; 1];
        let r = embassy_time::with_timeout(
            Duration::from_millis(timeout_ms),
            self.tls.read(&mut hdr),
        )
        .await;

        let n = match r {
            Ok(Ok(n)) if n > 0 => n,
            _ => return None,
        };
        let _ = n;
        let pkt_type = hdr[0] >> 4;
        let flags = hdr[0] & 0x0F;

        let mut rem_len: usize = 0;
        let mut mult: usize = 1;
        loop {
            let mut b = [0u8; 1];
            if self.tls.read_exact(&mut b).await.is_err() {
                return None;
            }
            rem_len += ((b[0] & 0x7F) as usize) * mult;
            if (b[0] & 0x80) == 0 {
                break;
            }
            mult *= 128;
        }

        let mut buf = alloc::vec![0u8; rem_len];
        if rem_len > 0 && self.tls.read_exact(&mut buf).await.is_err() {
            return None;
        }

        if pkt_type == 3 && buf.len() >= 2 {
            let tlen = u16::from_be_bytes([buf[0], buf[1]]) as usize;
            if 2 + tlen > buf.len() {
                return None;
            }
            let topic = String::from_utf8_lossy(&buf[2..2 + tlen]).into_owned();
            let mut pos = 2 + tlen;
            let qos = (flags >> 1) & 0x03;
            if qos > 0 && pos + 2 <= buf.len() {
                let pid = [buf[pos], buf[pos + 1]];
                pos += 2;
                if qos == 1 {
                    let _ = self.tls.write_all(&[0x40, 0x02, pid[0], pid[1]]).await;
                    let _ = self.tls.flush().await;
                }
            }
            let payload = String::from_utf8_lossy(&buf[pos..]).into_owned();
            return Some((topic, payload));
        }
        None
    }
}