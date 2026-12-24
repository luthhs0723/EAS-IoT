import json
import sys
from pathlib import Path

import joblib
import numpy as np
import yaml

sys.path.insert(0, str(Path("src").resolve()))
sys.path.insert(0, str(Path("tools").resolve()))
from ekspor_bobot import inferensi_simulasi_int8, kuantisasi_simetris_int8
from muat import muat_d2


def main():
    cfg = yaml.safe_load(Path("src/konfigurasi.yaml").read_text(encoding="utf-8"))
    manifes = json.loads(Path(cfg["data"]["manifes_uji"]).read_text(encoding="utf-8"))

    bundel = joblib.load("hasil/model_utama.pkl")
    scaler, model = bundel["scaler"], bundel["model"]

    w1_t = model.coefs_[0].T.astype(np.float32)
    b1 = model.intercepts_[0].astype(np.float32)
    w2_t = model.coefs_[1].T.astype(np.float32)
    b2 = model.intercepts_[1].astype(np.float32)
    w1_q, w1_skala = kuantisasi_simetris_int8(w1_t)
    w2_q, w2_skala = kuantisasi_simetris_int8(w2_t)

    data_list, _ = muat_d2(Path(cfg["data"]["direktori_raw"]))
    indeks_uji = [i for i, d in enumerate(data_list) if d["batch"] in manifes["batch_uji"]]
    X_uji = np.array([data_list[i]["fitur"] for i in indeks_uji], dtype=np.float32)
    y_uji = np.array([data_list[i]["kelas"] - 1 for i in indeks_uji], dtype=np.int64)

    terpilih = []
    terpilih_set = set()

    def tambah_indeks(idx_lokal: int, tag: str):
        if idx_lokal not in terpilih_set:
            terpilih_set.add(idx_lokal)
            terpilih.append((idx_lokal, tag))

    # 1. Kasus batas ekstrem: baris yang mengandung nilai fitur minimum & maksimum global
    idx_min = int(np.unravel_index(np.argmin(X_uji), X_uji.shape)[0])
    idx_max = int(np.unravel_index(np.argmax(X_uji), X_uji.shape)[0])
    tambah_indeks(idx_min, "ekstrem_min")
    tambah_indeks(idx_max, "ekstrem_max")

    # 2. Sampel dari setiap kelas (prioritas kelas paling jarang, mis. Amonia/Toluena)
    rng = np.random.default_rng(int(cfg["seed"]))
    for kelas in range(6):
        kandidat_k = np.where(y_uji == kelas)[0]
        kuota = 20 if kelas in (2, 5) else 15  # 20 untuk Amonia & Toluena, 15 untuk lainnya
        pilihan = rng.choice(kandidat_k, size=min(kuota, len(kandidat_k)), replace=False)
        for idx_k in pilihan:
            tambah_indeks(int(idx_k), f"sampel_kelas_{kelas}")

    # 3. Lengkapi hingga tepat 100 vektor acuan jika masih kurang
    sisa_kandidat = [i for i in range(len(X_uji)) if i not in terpilih_set]
    tambahan = rng.choice(sisa_kandidat, size=max(0, 100 - len(terpilih)), replace=False)
    for idx_s in tambahan:
        tambah_indeks(int(idx_s), "tambahan_uji")

    indeks_terpilih = [item[0] for item in terpilih[:100]]
    tag_terpilih = [item[1] for item in terpilih[:100]]
    X_sel = X_uji[indeks_terpilih]
    y_sel = y_uji[indeks_terpilih]

    prob_f32 = model.predict_proba(scaler.transform(X_sel)).astype(np.float32)
    prob_q, pred_q = inferensi_simulasi_int8(
        X_sel, scaler.mean_, scaler.scale_, w1_q, w1_skala, b1, w2_q, w2_skala, b2
    )

    # Simpan ke hasil/vektor_acuan.csv
    header_f = ",".join(f"f{i+1}" for i in range(128))
    header_pf = ",".join(f"prob_f32_{i}" for i in range(6))
    header_pq = ",".join(f"prob_q_{i}" for i in range(6))
    baris_csv = [f"no,indeks_global,batch,tag_kasus,label_asli,pred_f32,pred_int8,{header_f},{header_pf},{header_pq}"]

    for no, (idx_lokal, tag) in enumerate(zip(indeks_terpilih, tag_terpilih)):
        idx_global = indeks_uji[idx_lokal]
        batch_num = data_list[idx_global]["batch"]
        f_str = ",".join(f"{float(v):.6f}" for v in X_sel[no])
        pf_str = ",".join(f"{float(v):.6f}" for v in prob_f32[no])
        pq_str = ",".join(f"{float(v):.6f}" for v in prob_q[no])
        pred_f32_val = int(np.argmax(prob_f32[no]))
        baris_csv.append(
            f"{no},{idx_global},{batch_num},{tag},{int(y_sel[no])},{pred_f32_val},{int(pred_q[no])},{f_str},{pf_str},{pq_str}"
        )

    out_csv = Path("hasil/vektor_acuan.csv")
    out_csv.write_text("\n".join(baris_csv) + "\n", encoding="utf-8")

    # Bangkitkan juga firmware/src/vektor_acuan.rs untuk mode uji serial di ESP32-S3
    vektor_rust_rows = []
    keluaran_rust_rows = []
    label_rust_rows = []
    for no in range(len(X_sel)):
        fitur_str = ", ".join(f"{float(v):.6e}" for v in X_sel[no])
        skor_str = ", ".join(f"{float(v):.6e}" for v in prob_q[no])
        vektor_rust_rows.append(f"    [{fitur_str}]")
        keluaran_rust_rows.append(f"    [{skor_str}]")
        label_rust_rows.append(str(int(pred_q[no])))

    rust_acuan = (
        "// DIBANGKITKAN OLEH tools/buat_vektor_acuan.py -- JANGAN DIEDIT MANUAL.\n"
        "// Sumber: hasil/vektor_acuan.csv\n"
        "use crate::model::{JUMLAH_FITUR, JUMLAH_KELAS};\n\n"
        f"pub const JUMLAH_ACUAN: usize = {len(X_sel)};\n\n"
        "pub const VEKTOR_UJI: [[f32; JUMLAH_FITUR]; JUMLAH_ACUAN] = [\n"
        + ",\n".join(vektor_rust_rows)
        + "\n];\n\n"
        "pub const KELUARAN_ACUAN: [[f32; JUMLAH_KELAS]; JUMLAH_ACUAN] = [\n"
        + ",\n".join(keluaran_rust_rows)
        + "\n];\n\n"
        f"pub const LABEL_ACUAN: [usize; JUMLAH_ACUAN] = [{', '.join(label_rust_rows)}];\n"
    )
    Path("firmware/src/vektor_acuan.rs").write_text(rust_acuan, encoding="utf-8")

    print(f"SUKSES: {len(X_sel)} vektor acuan tersimpan ke {out_csv} dan firmware/src/vektor_acuan.rs.")


if __name__ == "__main__":
    main()