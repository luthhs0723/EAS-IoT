import hashlib
import json
from pathlib import Path
import numpy as np

from latih import jalankan_pelatihan


def hash_teks(path_berkas: Path) -> str:
    return hashlib.sha256(path_berkas.read_bytes()).hexdigest()


def ringkas_sebaran():
    met = json.loads(Path("hasil/metrik_D2.json").read_text(encoding="utf-8"))
    cv = met["nested_cv_luar"]

    f1_u = [x["utama"]["macro_f1"] for x in cv]
    f1_b = [x["baseline"]["macro_f1"] for x in cv]
    ba_u = [x["utama"]["balanced_accuracy"] for x in cv]
    ba_b = [x["baseline"]["balanced_accuracy"] for x in cv]

    print("\n=== SEBARAN NESTED CV (B1..B7, 6 lipatan luar) ===")
    print(f"Model Utama (MLP)       : Macro-F1 = {np.mean(f1_u):.4f} ± {np.std(f1_u, ddof=1):.4f} | BalAcc = {np.mean(ba_u):.4f} ± {np.std(ba_u, ddof=1):.4f}")
    print(f"Garis Dasar (LogReg)    : Macro-F1 = {np.mean(f1_b):.4f} ± {np.std(f1_b, ddof=1):.4f} | BalAcc = {np.mean(ba_b):.4f} ± {np.std(ba_b, ddof=1):.4f}")

    gab = met["uji_beku_gabungan"]
    print("\n=== HASIL UJI BEKU GABUNGAN (B8-B10) ===")
    print(f"Model Utama (MLP)       : Macro-F1 = {gab['utama']['macro_f1']:.4f} | BalAcc = {gab['utama']['balanced_accuracy']:.4f} | Acc = {gab['utama']['accuracy']:.4f}")
    print(f"Garis Dasar (LogReg)    : Macro-F1 = {gab['baseline']['macro_f1']:.4f} | BalAcc = {gab['baseline']['balanced_accuracy']:.4f} | Acc = {gab['baseline']['accuracy']:.4f}")


if __name__ == "__main__":
    print(">>> Jalan 1:")
    jalankan_pelatihan()
    h1 = hash_teks(Path("hasil/metrik_D2.json"))
    Path("hasil/metrik_D2_jalan1.json").write_bytes(Path("hasil/metrik_D2.json").read_bytes())

    print("\n>>> Jalan 2 (uji reproduktibilitas T-VAL-04):")
    jalankan_pelatihan()
    h2 = hash_teks(Path("hasil/metrik_D2.json"))
    Path("hasil/metrik_D2_jalan2.json").write_bytes(Path("hasil/metrik_D2.json").read_bytes())

    print(f"\nHash Jalan 1: {h1}")
    print(f"Hash Jalan 2: {h2}")
    if h1 == h2:
        print("[LULUS T-VAL-04] Kedua jalan identik 100% dengan seed yang sama.")
    else:
        print("[PERHATIAN] Hash berbeda; periksa sumber non-deterministik.")

    ringkas_sebaran()