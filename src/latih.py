import json
from pathlib import Path

import joblib
import numpy as np
import yaml
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
)
from sklearn.neural_network import MLPClassifier

from muat import NAMA_GAS, muat_d2
from praproses import buat_dan_terapkan_scaler

# Rentang bulan per batch sesuai Tabel 4.3 panduan
BULAN_AKHIR_BATCH = {
    1: 2, 2: 10, 3: 13, 4: 15, 5: 16,
    6: 20, 7: 21, 8: 23, 9: 30, 10: 36,
}


def hitung_metrik(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    # Sesuai Bagian 6.2: bila ada kelas yang absen di satu batch uji (mis. Toluena di B3-B5),
    # hitung Macro-F1 hanya atas kelas yang hadir, dan catat kelas absennya secara eksplisit.
    kelas_hadir = sorted(int(k) for k in np.unique(y_true))
    kelas_absen = [NAMA_GAS[k + 1] for k in range(6) if k not in kelas_hadir]

    macro_f1 = float(f1_score(y_true, y_pred, labels=kelas_hadir, average="macro", zero_division=0))
    bal_acc = float(balanced_accuracy_score(y_true, y_pred))
    acc = float(accuracy_score(y_true, y_pred))

    laporan = classification_report(
        y_true,
        y_pred,
        labels=list(range(6)),
        target_names=[NAMA_GAS[i + 1] for i in range(6)],
        output_dict=True,
        zero_division=0,
    )
    return {
        "macro_f1": macro_f1,
        "balanced_accuracy": bal_acc,
        "accuracy": acc,
        "kelas_hadir": [NAMA_GAS[k + 1] for k in kelas_hadir],
        "kelas_absen": kelas_absen,
        "per_kelas": {
            NAMA_GAS[i + 1]: {
                "precision": float(laporan[NAMA_GAS[i + 1]]["precision"]),
                "recall": float(laporan[NAMA_GAS[i + 1]]["recall"]),
                "f1": float(laporan[NAMA_GAS[i + 1]]["f1-score"]),
                "support": int(laporan[NAMA_GAS[i + 1]]["support"]),
            }
            for i in range(6)
        },
    }


def ukuran_bobot_int8_byte(model) -> int:
    if hasattr(model, "coef_"):
        return int(model.coef_.size + model.intercept_.size)
    # MLPClassifier
    return int(sum(w.size for w in model.coefs_) + sum(b.size for b in model.intercepts_))


def buat_model_baseline(params: dict, seed: int):
    return LogisticRegression(
        C=params["C"],
        max_iter=params["max_iter"],
        random_state=seed,
    )


def buat_model_utama(params: dict, seed: int):
    return MLPClassifier(
        hidden_layer_sizes=tuple(params["hidden_layer_sizes"]),
        alpha=params["alpha"],
        activation="relu",
        solver="adam",
        early_stopping=False,  # Wajib False agar tidak ada random split internal lintas batch!
        max_iter=params["max_iter"],
        random_state=seed,
    )


def seleksi_hiperparameter_maju(
    X: np.ndarray,
    y: np.ndarray,
    batches: np.ndarray,
    daftar_batch_latih: list[int],
    kandidat_params: list[dict],
    pembuat_model,
    seed: int,
    maks_bobot_byte: int,
) -> dict:
    """Lingkar dalam (inner CV) menghormati urutan waktu/batch maju tanpa random split."""
    skor_kandidat = []

    for params in kandidat_params:
        lipatan_skor = []
        if len(daftar_batch_latih) >= 2:
            for idx_val in range(1, len(daftar_batch_latih)):
                b_tr = daftar_batch_latih[:idx_val]
                b_va = daftar_batch_latih[idx_val]
                mask_tr = np.isin(batches, b_tr)
                mask_va = batches == b_va

                _, X_tr_s, [X_va_s] = buat_dan_terapkan_scaler(X[mask_tr], [X[mask_va]])
                clf = pembuat_model(params, seed)
                clf.fit(X_tr_s, y[mask_tr])

                if ukuran_bobot_int8_byte(clf) > maks_bobot_byte:
                    lipatan_skor = [-1.0]
                    break

                pred = clf.predict(X_va_s)
                lipatan_skor.append(hitung_metrik(y[mask_va], pred)["macro_f1"])
        else:
            # Jika baru ada 1 batch (B1), pakai separuh awal untuk latih dan separuh akhir untuk validasi berurutan
            mask_b = batches == daftar_batch_latih[0]
            X_b, y_b = X[mask_b], y[mask_b]
            titik = len(X_b) // 2
            _, X_tr_s, [X_va_s] = buat_dan_terapkan_scaler(X_b[:titik], [X_b[titik:]])
            clf = pembuat_model(params, seed)
            clf.fit(X_tr_s, y_b[:titik])
            if ukuran_bobot_int8_byte(clf) > maks_bobot_byte:
                lipatan_skor = [-1.0]
            else:
                lipatan_skor.append(hitung_metrik(y_b[titik:], clf.predict(X_va_s))["macro_f1"])

        skor_kandidat.append((float(np.mean(lipatan_skor)), params))

    skor_kandidat.sort(key=lambda item: item[0], reverse=True)
    if skor_kandidat[0][0] < 0:
        raise MemoryError("Seluruh kandidat model melebihi anggaran memori bobot!")
    return skor_kandidat[0][1]


def jalankan_pelatihan():
    cfg = yaml.safe_load(Path("src/konfigurasi.yaml").read_text(encoding="utf-8"))
    manifes = json.loads(Path(cfg["data"]["manifes_uji"]).read_text(encoding="utf-8"))
    seed = int(cfg["seed"])
    maks_bobot_byte = int(cfg["anggaran_memori"]["maks_bobot_int8_byte"])

    data_list, _ = muat_d2(Path(cfg["data"]["direktori_raw"]))
    X = np.array([d["fitur"] for d in data_list], dtype=np.float32)
    # Gunakan indeks kelas 0..5 (Etanol=0 .. Toluena=5) sesuai kontrak label_idx MQTT
    y = np.array([d["kelas"] - 1 for d in data_list], dtype=np.int64)
    batches = np.array([d["batch"] for d in data_list], dtype=np.int64)

    batch_dev = manifes["batch_latih"]  # [1..7]
    batch_uji = manifes["batch_uji"]    # [8, 9, 10]

    kandidat_base = [
        {"C": c, "max_iter": cfg["model"]["garis_dasar"]["max_iter"]}
        for c in cfg["model"]["garis_dasar"]["kandidat_C"]
    ]
    kandidat_utama = [
        {"hidden_layer_sizes": h, "alpha": a, "max_iter": cfg["model"]["utama"]["max_iter"]}
        for h in cfg["model"]["utama"]["kandidat_hidden"]
        for a in cfg["model"]["utama"]["kandidat_alpha"]
    ]

    # 1. Validasi Silang Bersarang (Lingkar Luar pada B1..B7)
    hasil_cv = []
    for idx_luar in range(1, len(batch_dev)):
        b_latih_luar = batch_dev[:idx_luar]
        b_uji_luar = batch_dev[idx_luar]
        mask_tr = np.isin(batches, b_latih_luar)
        mask_va = batches == b_uji_luar

        # Lingkar dalam memilih hiperparameter tanpa melihat b_uji_luar
        p_base = seleksi_hiperparameter_maju(
            X, y, batches, b_latih_luar, kandidat_base, buat_model_baseline, seed, maks_bobot_byte
        )
        p_utama = seleksi_hiperparameter_maju(
            X, y, batches, b_latih_luar, kandidat_utama, buat_model_utama, seed, maks_bobot_byte
        )

        _, X_tr_s, [X_va_s] = buat_dan_terapkan_scaler(X[mask_tr], [X[mask_va]])

        m_base = buat_model_baseline(p_base, seed).fit(X_tr_s, y[mask_tr])
        m_utama = buat_model_utama(p_utama, seed).fit(X_tr_s, y[mask_tr])

        met_base = hitung_metrik(y[mask_va], m_base.predict(X_va_s))
        met_utama = hitung_metrik(y[mask_va], m_utama.predict(X_va_s))

        jarak_bulan = BULAN_AKHIR_BATCH[b_uji_luar] - BULAN_AKHIR_BATCH[b_latih_luar[-1]]
        hasil_cv.append({
            "lipatan": idx_luar,
            "tahap": "nested_cv_luar",
            "latih": f"B1-B{b_latih_luar[-1]}",
            "uji": f"B{b_uji_luar}",
            "jarak_batch": 1,
            "jarak_bulan": jarak_bulan,
            "hiperparameter_base": p_base,
            "hiperparameter_utama": p_utama,
            "baseline": met_base,
            "utama": met_utama,
        })

    # 2. Latih model final di seluruh batch_dev (B1-B7), uji pada himpunan uji beku (B8, B9, B10)
    best_p_base = seleksi_hiperparameter_maju(
        X, y, batches, batch_dev, kandidat_base, buat_model_baseline, seed, maks_bobot_byte
    )
    best_p_utama = seleksi_hiperparameter_maju(
        X, y, batches, batch_dev, kandidat_utama, buat_model_utama, seed, maks_bobot_byte
    )

    mask_dev = np.isin(batches, batch_dev)
    scaler_final, X_dev_s, _ = buat_dan_terapkan_scaler(X[mask_dev], [])

    model_base_final = buat_model_baseline(best_p_base, seed).fit(X_dev_s, y[mask_dev])
    model_utama_final = buat_model_utama(best_p_utama, seed).fit(X_dev_s, y[mask_dev])

    hasil_uji_beku = []
    semua_y_true = []
    semua_y_pred_utama = []
    semua_y_pred_base = []

    for offset, b_t in enumerate(batch_uji, start=1):
        mask_t = batches == b_t
        X_t_s = scaler_final.transform(X[mask_t])
        y_t = y[mask_t]

        pred_b = model_base_final.predict(X_t_s)
        pred_u = model_utama_final.predict(X_t_s)

        semua_y_true.append(y_t)
        semua_y_pred_base.append(pred_b)
        semua_y_pred_utama.append(pred_u)

        hasil_uji_beku.append({
            "lipatan": len(batch_dev) - 1 + offset,
            "tahap": "uji_beku",
            "latih": f"B1-B{batch_dev[-1]}",
            "uji": f"B{b_t}",
            "jarak_batch": b_t - batch_dev[-1],
            "jarak_bulan": BULAN_AKHIR_BATCH[b_t] - BULAN_AKHIR_BATCH[batch_dev[-1]],
            "baseline": hitung_metrik(y_t, pred_b),
            "utama": hitung_metrik(y_t, pred_u),
        })

    y_all_t = np.concatenate(semua_y_true)
    y_all_b = np.concatenate(semua_y_pred_base)
    y_all_u = np.concatenate(semua_y_pred_utama)

    cm_utama = confusion_matrix(y_all_t, y_all_u, labels=list(range(6)))
    cm_base = confusion_matrix(y_all_t, y_all_b, labels=list(range(6)))

    # Simpan artefak model & hasil
    joblib.dump({"scaler": scaler_final, "model": model_base_final, "params": best_p_base}, "hasil/model_baseline.pkl")
    joblib.dump({"scaler": scaler_final, "model": model_utama_final, "params": best_p_utama}, "hasil/model_utama.pkl")

    ringkasan_metrik = {
        "seed": seed,
        "anggaran_memori": cfg["anggaran_memori"],
        "ukuran_bobot_baseline_int8_byte": ukuran_bobot_int8_byte(model_base_final),
        "ukuran_bobot_utama_int8_byte": ukuran_bobot_int8_byte(model_utama_final),
        "hiperparameter_final_baseline": best_p_base,
        "hiperparameter_final_utama": best_p_utama,
        "nested_cv_luar": hasil_cv,
        "uji_beku_per_batch": hasil_uji_beku,
        "uji_beku_gabungan": {
            "baseline": hitung_metrik(y_all_t, y_all_b),
            "utama": hitung_metrik(y_all_t, y_all_u),
        },
    }
    Path("hasil/metrik_D2.json").write_text(json.dumps(ringkasan_metrik, indent=2), encoding="utf-8")

    # Simpan CSV per lipatan untuk gnuplot & pelaporan sebaran
    baris_csv = ["lipatan,tahap,latih,uji,jarak_batch,jarak_bulan,macro_f1_utama,bal_acc_utama,macro_f1_baseline,bal_acc_baseline"]
    for item in hasil_cv + hasil_uji_beku:
        baris_csv.append(
            f"{item['lipatan']},{item['tahap']},{item['latih']},{item['uji']},"
            f"{item['jarak_batch']},{item['jarak_bulan']},"
            f"{item['utama']['macro_f1']:.6f},{item['utama']['balanced_accuracy']:.6f},"
            f"{item['baseline']['macro_f1']:.6f},{item['baseline']['balanced_accuracy']:.6f}"
        )
    Path("hasil/skor_per_lipatan.csv").write_text("\n".join(baris_csv) + "\n", encoding="utf-8")

    # Simpan matriks kerancuan penuh 6x6 (Model Utama & Baseline)
    nama_kolom = ",".join(NAMA_GAS[i + 1] for i in range(6))
    baris_cm = [f"# Matriks Kerancuan Penuh Model Utama (uji beku B8-B10)\naktual\\prediksi,{nama_kolom}"]
    for i in range(6):
        baris_cm.append(f"{NAMA_GAS[i + 1]}," + ",".join(str(int(v)) for v in cm_utama[i]))
    baris_cm.append(f"\n# Matriks Kerancuan Penuh Garis Dasar Regresi Logistik (uji beku B8-B10)\naktual\\prediksi,{nama_kolom}")
    for i in range(6):
        baris_cm.append(f"{NAMA_GAS[i + 1]}," + ",".join(str(int(v)) for v in cm_base[i]))
    Path("hasil/matriks_kerancuan.csv").write_text("\n".join(baris_cm) + "\n", encoding="utf-8")

    print("=== PELATIHAN SELESAI ===")
    print(f"Ukuran bobot baseline (int8): {ringkasan_metrik['ukuran_bobot_baseline_int8_byte']} byte")
    print(f"Ukuran bobot utama    (int8): {ringkasan_metrik['ukuran_bobot_utama_int8_byte']} byte")
    print("\nRingkasan Nested CV (B1..B7) dan Uji Beku (B8..B10):")
    for item in hasil_cv + hasil_uji_beku:
        absen = item["utama"]["kelas_absen"]
        catatan_absen = f" | absen: {','.join(absen)}" if absen else ""
        print(
            f"  [{item['tahap']:14s}] {item['latih']} -> {item['uji']:3s} "
            f"(+{item['jarak_bulan']:2d} bln) | "
            f"Utama F1={item['utama']['macro_f1']:.4f} vs Base F1={item['baseline']['macro_f1']:.4f}{catatan_absen}"
        )


if __name__ == "__main__":
    jalankan_pelatihan()