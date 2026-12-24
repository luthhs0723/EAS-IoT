import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HASIL = ROOT / "hasil"

print("=" * 72)
print("1. RINGKASAN DATA & MANIFES UJI BEKU")
print("=" * 72)
muat = json.loads((HASIL / "ringkasan_muat_D2.json").read_text(encoding="utf-8"))
manifes = json.loads((HASIL / "manifes_uji.json").read_text(encoding="utf-8"))
print(f"Total baris valid : {muat['total_baris_valid']} (dibuang: {muat['total_baris_dibuang']})")
print(f"Distribusi kelas  : {muat['distribusi_kelas_total']}")
print("Manifes uji beku  :", json.dumps(manifes, indent=2, ensure_ascii=False))

print("\n" + "=" * 72)
print("2. HASIL SKOR PER LIPATAN (NESTED CV B1-B7 & UJI BEKU B8-B10)")
print("=" * 72)
print(f"{'Lip':<4} {'Tahap':<15} {'Latih':<6} {'Uji':<4} {'Bln':<4} {'F1-Base':>8} {'Bal-Base':>8} {'F1-MLP':>8} {'Bal-MLP':>8}")
print("-" * 72)
with (HASIL / "skor_per_lipatan.csv").open("r", encoding="utf-8") as f:
    for r in csv.DictReader(f):
        print(
            f"{r['lipatan']:<4} {r['tahap']:<15} {r['latih']:<6} {r['uji']:<4} +{r['jarak_bulan']:<3} "
            f"{float(r['macro_f1_baseline']):>8.4f} {float(r['bal_acc_baseline']):>8.4f} "
            f"{float(r['macro_f1_utama']):>8.4f} {float(r['bal_acc_utama']):>8.4f}"
        )

print("\n" + "=" * 72)
print("3. RINGKASAN METRIK, HIPERPARAMETER & KUANTISASI INT8")
print("=" * 72)
metrik = json.loads((HASIL / "metrik_D2.json").read_text(encoding="utf-8"))
for k in ["seed", "hiperparameter_final_baseline", "hiperparameter_final_utama",
          "ukuran_bobot_baseline_int8_byte", "ukuran_bobot_utama_int8_byte",
          "nested_cv_luar", "uji_beku_gabungan"]:
    if k in metrik:
        print(f"{k}:", json.dumps(metrik[k], ensure_ascii=False))

kuant = json.loads((HASIL / "ringkasan_kuantisasi.json").read_text(encoding="utf-8"))
print("\nRingkasan kuantisasi int8:")
print(json.dumps(kuant, indent=2, ensure_ascii=False))

print("\n" + "=" * 72)
print("4. MATRIKS KERANCUAN 6x6 (UJI BEKU B8-B10)")
print("=" * 72)
print((HASIL / "matriks_kerancuan.csv").read_text(encoding="utf-8").strip())