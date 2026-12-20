use std::collections::HashMap;
use std::fs;
use std::path::Path;

fn main() {
    println!("cargo:rustc-link-arg=-Tlinkall.x");

    let env_path = Path::new("../.env");
    println!("cargo:rerun-if-changed=../.env");

    let mut vars = HashMap::new();
    if let Ok(isi) = fs::read_to_string(env_path) {
        for baris in isi.lines() {
            let b = baris.trim();
            if b.is_empty() || b.starts_with('#') {
                continue;
            }
            if let Some((k, v)) = b.split_once('=') {
                let val = v.trim().trim_matches('"').trim_matches('\'');
                vars.insert(k.trim().to_string(), val.to_string());
            }
        }
    }

    for key in [
        "WIFI_SSID",
        "WIFI_PASSWORD",
        "AZURE_IOTHUB_HOSTNAME",
        "AZURE_IOTHUB_PORT",
        "AZURE_IOTHUB_DEVICE_ID",
        "AZURE_IOTHUB_SHARED_ACCESS_KEY",
    ] {
        let val = vars.get(key).cloned().unwrap_or_default();
        println!("cargo:rustc-env={}={}", key, val);
    }
}