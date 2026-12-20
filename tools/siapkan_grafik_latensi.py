import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
waktu_csv = ROOT / "hasil" / "waktu_inferensi.csv"
out_dat = ROOT / "dok" / "dat" / "latensi_cdf.dat"
out_dat.parent.mkdir(parents=True, exist_ok=True)

nilai = []
with waktu_csv.open("r", encoding="utf-8") as f:
    reader = csv.DictReader(f)
    kolom = None
    for row in reader:
        if kolom is None:
            for k in row.keys():
                if any(kata in k.lower() for kata in ("us", "waktu", "latensi")):
                    kolom = k
                    break
            if kolom is None:
                kolom = list(row.keys())[-1]
        try:
            nilai.append(float(row[kolom]))
        except (ValueError, TypeError):
            pass

nilai.sort()
n = len(nilai)
with out_dat.open("w", encoding="utf-8") as f:
    f.write("# latensi_us cdf_persen\n")
    for idx, v in enumerate(nilai, start=1):
        f.write(f"{v:.2f} {(idx / n) * 100.0:.4f}\n")

print(f"Selesai: {out_dat} ({n} baris)")