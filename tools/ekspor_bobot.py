import hashlib
import json
import sys
from pathlib import Path

import joblib
import numpy as np
import yaml

# Agar bisa mengimpor modul dari folder src/
sys.path.insert(0, str(Path("src").resolve()))
from latih import hitung_metrik
from muat import muat_d2


def kuantisasi_simetris_int8(arr: np.ndarray) -> tuple[np.ndarray, float]:
    maks = float(np.max(np.abs(arr)))
    skala = maks / 127.0 if maks > 0.0 else 1.0
    q = np.clip(np.round(arr / skala), -127, 127).astype(np.int8)
    return q, skala


def softmax(logits: np.ndarray) -> np.ndarray:
    geser = logits - np.max(logits, axis=1, keepdims=True)
    eks = np.exp(geser)
    return eks / np.sum(eks, axis=1, keepdims=True)


def inferensi_simulasi_int8(
    X_mentah: np.ndarray,
    mean: np.ndarray,
    scale: np.ndarray,
    w1_q: np.ndarray,
    w1_skala: float,
    b1: np.ndarray,
    w2_q: np.ndarray,
    w2_skala: float,
    b2: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Meniru persis perhitungan yang akan dijalankan oleh Rust di ESP32-S3."""
    x_norm = ((X_mentah - mean) / scale).astype(np.float32)
    # Lapis 1: (N, 128) @ (128, H) -> ReLU
    z1 = (x_norm @ w1_q.astype(np.float32).T) * np.float32(w1_skala) + b1.astype(np.float32)
    h1 = np.maximum(0.0, z1).astype(np.float32)
    # Lapis 2: (N, H) @ (H, 6)
    logits = (h1 @ w2_q.astype(np.float32).T) * np.float32(w2_skala) + b2.astype(np.float32)
    prob = softmax(logits).astype(np.float32)
    return prob, np.argmax(prob, axis=1)


def format_array_f32(arr: np.ndarray, per_baris: int = 8) -> str:
    rata = arr.reshape(-1)
    potongan = [f"{float(v):.8e}" for v in rata]
    baris = [", ".join(potongan[i : i + per_baris]) for i in range(0, len(potongan), per_baris)]
    return "[\n    " + ",\n    ".join(baris) + "\n]"


def format_matrix_i8(mat: np.ndarray) -> str:
    baris_luar = []
    for row in mat:
        isi = ", ".join(str(int(v)) for v in row)
        baris_luar.append(f"    [{isi}]")
    return "[\n" + ",\n".join(baris_luar) + "\n]"


def main():
    cfg = yaml.safe_load(Path("src/konfigurasi.yaml").read_text(encoding="utf-8"))
    manifes = json.loads(Path(cfg["data"]["manifes_uji"]).read_text(encoding="utf-8"))
    metrik_latih = json.loads(Path("hasil/metrik_D2.json").read_text(encoding="utf-8"))

    path_model = Path("hasil/model_utama.pkl")
    sha_model = hashlib.sha256(path_model.read_bytes()).hexdigest()
    bundel = joblib.load(path_model)
    scaler = bundel["scaler"]
    model = bundel["model"]

    # Ekstrak bobot MLP (1 hidden layer -> 6 output)
    # sklearn menyimpan coefs_[0] sebagai (128, H), kita transpose menjadi (H, 128) agar rapi di Rust
    w1_t = model.coefs_[0].T.astype(np.float32)
    b1 = model.intercepts_[0].astype(np.float32)
    w2_t = model.coefs_[1].T.astype(np.float32)
    b2 = model.intercepts_[1].astype(np.float32)

    w1_q, w1_skala = kuantisasi_simetris_int8(w1_t)
    w2_q, w2_skala = kuantisasi_simetris_int8(w2_t)

    jumlah_fitur = int(w1_t.shape[1])
    jumlah_hidden = int(w1_t.shape[0])
    jumlah_kelas = int(w2_t.shape[0])

    # Hitung ukuran memori (Gerbang G3)
    ukuran_bobot_i8 = int(w1_q.size + w2_q.size)
    ukuran_bias_f32 = int((b1.size + b2.size) * 4)
    ukuran_scaler_f32 = int((scaler.mean_.size + scaler.scale_.size) * 4)
    total_flash_konstanta = ukuran_bobot_i8 + ukuran_bias_f32 + ukuran_scaler_f32 + 8
    # Penyangga kerja di RAM: x_norm (128*f32) + hidden (H*f32) + logits/prob (6*f32)
    penyangga_kerja_byte = int((jumlah_fitur + jumlah_hidden + jumlah_kelas) * 4)

    maks_bobot = int(cfg["anggaran_memori"]["maks_bobot_int8_byte"])
    maks_buffer = int(cfg["anggaran_memori"]["maks_penyangga_kerja_byte"])
    if total_flash_konstanta > maks_bobot or penyangga_kerja_byte > maks_buffer:
        raise MemoryError(
            f"GAGAL GERBANG G3! Konstanta={total_flash_konstanta}B (maks {maks_bobot}B), "
            f"Buffer={penyangga_kerja_byte}B (maks {maks_buffer}B)."
        )

    # Uji dampak kuantisasi pada himpunan uji beku (B8-B10)
    data_list, _ = muat_d2(Path(cfg["data"]["direktori_raw"]))
    X = np.array([d["fitur"] for d in data_list], dtype=np.float32)
    y = np.array([d["kelas"] - 1 for d in data_list], dtype=np.int64)
    batches = np.array([d["batch"] for d in data_list], dtype=np.int64)

    mask_uji = np.isin(batches, manifes["batch_uji"])
    X_uji, y_uji = X[mask_uji], y[mask_uji]

    prob_f32 = model.predict_proba(scaler.transform(X_uji)).astype(np.float32)
    pred_f32 = np.argmax(prob_f32, axis=1)

    prob_q, pred_q = inferensi_simulasi_int8(
        X_uji, scaler.mean_, scaler.scale_, w1_q, w1_skala, b1, w2_q, w2_skala, b2
    )

    met_f32 = hitung_metrik(y_uji, pred_f32)
    met_q = hitung_metrik(y_uji, pred_q)
    selisih_skor_maks = float(np.max(np.abs(prob_f32 - prob_q)))
    selisih_skor_rata = float(np.mean(np.abs(prob_f32 - prob_q)))
    beda_label = int(np.sum(pred_f32 != pred_q))

    # Bangkitkan firmware/src/model.rs secara otomatis
    rust_code = f"""// DIBANGKITKAN OLEH tools/ekspor_bobot.py -- JANGAN DIEDIT MANUAL.
// sumber_model : {path_model.as_posix()}
// sha256_model : {sha_model}
// seed         : {cfg['seed']}
// skema        : MLP({jumlah_fitur}->{jumlah_hidden}->{jumlah_kelas}) bobot int8 simetris + parameter f32

pub const MODEL_ID: &str = "P2-v1";
pub const MODEL_SHA256: &str = "{sha_model}";

pub const JUMLAH_FITUR: usize = {jumlah_fitur};
pub const JUMLAH_HIDDEN: usize = {jumlah_hidden};
pub const JUMLAH_KELAS: usize = {jumlah_kelas};

pub const NAMA_KELAS: [&str; JUMLAH_KELAS] = [
    "etanol", "etilena", "amonia", "asetaldehida", "aseton", "toluena"
];

// Parameter penskalaan dihitung HANYA dari lipatan latih (B1-B7).
pub const FITUR_RERATA: [f32; JUMLAH_FITUR] = {format_array_f32(scaler.mean_)};

pub const FITUR_SKALA: [f32; JUMLAH_FITUR] = {format_array_f32(scaler.scale_)};

// Lapis 1 (Tersembunyi + ReLU)
pub const W1_Q: [[i8; JUMLAH_FITUR]; JUMLAH_HIDDEN] = {format_matrix_i8(w1_q)};
pub const W1_SKALA: f32 = {w1_skala:.8e};
pub const B1: [f32; JUMLAH_HIDDEN] = {format_array_f32(b1)};

// Lapis 2 (Keluaran)
pub const W2_Q: [[i8; JUMLAH_HIDDEN]; JUMLAH_KELAS] = {format_matrix_i8(w2_q)};
pub const W2_SKALA: f32 = {w2_skala:.8e};
pub const B2: [f32; JUMLAH_KELAS] = {format_array_f32(b2)};
"""

    out_rs = Path("firmware/src/model.rs")
    out_rs.parent.mkdir(parents=True, exist_ok=True)
    out_rs.write_text(rust_code, encoding="utf-8")
    sha_rs = hashlib.sha256(out_rs.read_bytes()).hexdigest()

    ringkasan = {
        "sumber_model": path_model.as_posix(),
        "sha256_model": sha_model,
        "berkas_rust": out_rs.as_posix(),
        "sha256_model_rs": sha_rs,
        "arsitektur": [jumlah_fitur, jumlah_hidden, jumlah_kelas],
        "memori": {
            "bobot_int8_byte": ukuran_bobot_i8,
            "bias_f32_byte": ukuran_bias_f32,
            "scaler_f32_byte": ukuran_scaler_f32,
            "total_konstanta_byte": total_flash_konstanta,
            "penyangga_kerja_ram_byte": penyangga_kerja_byte,
            "lulus_anggaran_g3": True,
        },
        "dampak_kuantisasi_uji_beku": {
            "python_f32": {
                "macro_f1": met_f32["macro_f1"],
                "balanced_accuracy": met_f32["balanced_accuracy"],
                "accuracy": met_f32["accuracy"],
            },
            "simulasi_int8": {
                "macro_f1": met_q["macro_f1"],
                "balanced_accuracy": met_q["balanced_accuracy"],
                "accuracy": met_q["accuracy"],
            },
            "selisih_skor_maks": selisih_skor_maks,
            "selisih_skor_rata": selisih_skor_rata,
            "jumlah_beda_label": beda_label,
            "total_sampel_uji": int(len(y_uji)),
        },
    }
    Path("hasil/ringkasan_kuantisasi.json").write_text(json.dumps(ringkasan, indent=2), encoding="utf-8")

    print("=== EKSPOR BOBOT & GERBANG G3 ===")
    print(f"Total konstanta (bobot+scaler+bias): {total_flash_konstanta} byte (batas: {maks_bobot} byte)")
    print(f"Penyangga kerja RAM inferensi      : {penyangga_kerja_byte} byte (batas: {maks_buffer} byte)")
    print(f"SHA-256 firmware/src/model.rs      : {sha_rs}")
    print("\n=== DAMPAK KUANTISASI (Uji Beku B8-B10) ===")
    print(f"Python f32    : Macro-F1={met_f32['macro_f1']:.4f} | BalAcc={met_f32['balanced_accuracy']:.4f}")
    print(f"Simulasi int8 : Macro-F1={met_q['macro_f1']:.4f} | BalAcc={met_q['balanced_accuracy']:.4f}")
    print(f"Selisih skor maks vs f32 : {selisih_skor_maks:.6f} | Beda label: {beda_label}/{len(y_uji)}")


if __name__ == "__main__":
    main()