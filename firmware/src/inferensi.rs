use alloc::vec::Vec;
use esp_hal::time::Instant;
use esp_println::println;

use crate::model::{
    B1, B2, FITUR_RERATA, FITUR_SKALA, JUMLAH_FITUR, JUMLAH_HIDDEN, JUMLAH_KELAS, W1_Q,
    W1_SKALA, W2_Q, W2_SKALA,
};
use crate::vektor_acuan::{JUMLAH_ACUAN, KELUARAN_ACUAN, LABEL_ACUAN, VEKTOR_UJI};

#[inline]
fn abs_f32(x: f32) -> f32 {
    if x < 0.0 { -x } else { x }
}

fn exp_neg_f32(x: f32) -> f32 {
    if x < -20.0 {
        return 0.0;
    }
    const LN2: f32 = 0.693_147_2;
    const INV_LN2: f32 = 1.442_695;
    let k = (x * INV_LN2) as i32;
    let r = x - (k as f32) * LN2;
    let p = 1.0
        + r * (1.0
            + r * (0.5
                + r * (1.0 / 6.0
                    + r * (1.0 / 24.0 + r * (1.0 / 120.0 + r * (1.0 / 720.0 + r / 5040.0))))));
    let pow2 = f32::from_bits(((127 + k) as u32) << 23);
    p * pow2
}

fn softmax_6(logits: &[f32; JUMLAH_KELAS]) -> [f32; JUMLAH_KELAS] {
    let mut max_v = logits[0];
    for &v in &logits[1..] {
        if v > max_v {
            max_v = v;
        }
    }
    let mut probs = [0.0f32; JUMLAH_KELAS];
    let mut sum = 0.0f32;
    for i in 0..JUMLAH_KELAS {
        let e = exp_neg_f32(logits[i] - max_v);
        probs[i] = e;
        sum += e;
    }
    if sum > 0.0 {
        for p in &mut probs {
            *p /= sum;
        }
    }
    probs
}

/// Inferensi MLP(128 -> 32 ReLU -> 6 Softmax) sesuai model.rs hasil Fase 3
pub fn inferensi(masukan: &[f32; JUMLAH_FITUR]) -> (usize, [f32; JUMLAH_KELAS]) {
    // 1. Normalisasi masukan memakai parameter StandardScaler (B1-B7)
    let mut x_norm = [0.0f32; JUMLAH_FITUR];
    for i in 0..JUMLAH_FITUR {
        x_norm[i] = (masukan[i] - FITUR_RERATA[i]) / FITUR_SKALA[i];
    }

    // 2. Lapis tersembunyi (32 neuron + ReLU)
    let mut h = [0.0f32; JUMLAH_HIDDEN];
    for j in 0..JUMLAH_HIDDEN {
        let mut acc = 0.0f32;
        for i in 0..JUMLAH_FITUR {
            acc += x_norm[i] * (W1_Q[j][i] as f32);
        }
        let val = B1[j] + acc * W1_SKALA;
        h[j] = if val > 0.0 { val } else { 0.0 };
    }

    // 3. Lapis keluaran (6 kelas + Softmax)
    let mut logits = [0.0f32; JUMLAH_KELAS];
    for c in 0..JUMLAH_KELAS {
        let mut acc = 0.0f32;
        for j in 0..JUMLAH_HIDDEN {
            acc += h[j] * (W2_Q[c][j] as f32);
        }
        logits[c] = B2[c] + acc * W2_SKALA;
    }

    let probs = softmax_6(&logits);
    let mut max_idx = 0usize;
    let mut max_val = probs[0];
    for c in 1..JUMLAH_KELAS {
        if probs[c] > max_val {
            max_val = probs[c];
            max_idx = c;
        }
    }
    (max_idx, probs)
}

/// Uji kesetaraan 100 vektor acuan (T-INF-01, T-INF-02) tanpa jaringan
pub fn jalankan_uji_acuan_offline() {
    println!("[MULAI_UJI_ACUAN]");
    println!("CSV_ACUAN,idx,label_acuan_py,pred_papan,selisih_maks_skor,s0,s1,s2,s3,s4,s5");

    let mut selisih_maks_global: f32 = 0.0;
    let mut jumlah_selisih: f32 = 0.0;
    let mut beda_label: u32 = 0;

    for i in 0..JUMLAH_ACUAN {
        let (pred, skor) = inferensi(&VEKTOR_UJI[i]);
        let acuan = &KELUARAN_ACUAN[i];
        let label_acuan = LABEL_ACUAN[i];

        let mut maks_baris: f32 = 0.0;
        for c in 0..JUMLAH_KELAS {
            let d = abs_f32(skor[c] - acuan[c]);
            if d > maks_baris {
                maks_baris = d;
            }
        }
        if maks_baris > selisih_maks_global {
            selisih_maks_global = maks_baris;
        }
        jumlah_selisih += maks_baris;
        if pred != label_acuan {
            beda_label += 1;
        }

        println!(
            "CSV_ACUAN,{},{},{},{:.6},{:.6},{:.6},{:.6},{:.6},{:.6},{:.6}",
            i, label_acuan, pred, maks_baris, skor[0], skor[1], skor[2], skor[3], skor[4], skor[5]
        );
    }

    let rata_selisih = jumlah_selisih / (JUMLAH_ACUAN as f32);
    println!(
        "[RINGKASAN_ACUAN] total={} | selisih_maks={:.6} | selisih_rata={:.6} | beda_label={}",
        JUMLAH_ACUAN, selisih_maks_global, rata_selisih, beda_label
    );
}

/// Uji waktu inferensi >= 1000 pengulangan (T-INF-03) tanpa jaringan
pub fn jalankan_uji_waktu_inferensi(pengulangan: usize) {
    // Pengukuran 1 kali dalam keadaan cache dingin
    let t_dingin = Instant::now();
    let _ = core::hint::black_box(inferensi(core::hint::black_box(&VEKTOR_UJI[0])));
    let durasi_dingin = t_dingin.elapsed().as_micros();

    // Pemanasan cache 10x
    for k in 0..10 {
        let _ = core::hint::black_box(inferensi(core::hint::black_box(&VEKTOR_UJI[k % JUMLAH_ACUAN])));
    }

    println!("[MULAI_UJI_WAKTU] freq_cpu_mhz=240 | cache_panas=true | dingin_us={}", durasi_dingin);
    println!("CSV_WAKTU,iterasi,durasi_us");

    let mut durasi_list: Vec<u64> = Vec::with_capacity(pengulangan);
    for iter in 0..pengulangan {
        let masukan = core::hint::black_box(&VEKTOR_UJI[iter % JUMLAH_ACUAN]);
        let t0 = Instant::now();
        let _ = core::hint::black_box(inferensi(masukan));
        let us = t0.elapsed().as_micros();
        durasi_list.push(us);
        println!("CSV_WAKTU,{},{}", iter, us);
    }

    durasi_list.sort_unstable();
    let median = durasi_list[pengulangan / 2];
    let p95 = durasi_list[(pengulangan * 95) / 100];
    let maks = durasi_list[pengulangan - 1];
    let min = durasi_list[0];

    println!(
        "[RINGKASAN_WAKTU] n={} | min={}us | median={}us | p95={}us | maks={}us | dingin={}us",
        pengulangan, min, median, p95, maks, durasi_dingin
    );
}