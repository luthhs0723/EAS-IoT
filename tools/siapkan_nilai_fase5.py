import csv
import json
import re
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent.parent
HASIL = ROOT / "hasil"
OUT_NILAI = ROOT / "dok" / "nilai_fase5.tex"
OUT_TABEL = ROOT / "dok" / "tabel_data.tex"

# --- 1. Tabel Ringkasan Dataset D2 per Batch (dari ringkasan_muat_D2.json) ---
muat = json.loads((HASIL / "ringkasan_muat_D2.json").read_text(encoding="utf-8"))
baris_batch = []
urut_kelas = ["Etanol", "Etilena", "Amonia", "Asetaldehida", "Aseton", "Toluena"]
for b in [f"B{i}" for i in range(1, 11)]:
    info = muat["per_batch"][b]
    pk = info["per_kelas"]
    vals = " & ".join(str(pk[k]) for k in urut_kelas)
    baris_batch.append(
        f"    {b} (\\texttt{{{info['berkas']}}}) & {vals} & \\textbf{{{info['jumlah_valid']}}} \\\\"
    )
tot = muat["distribusi_kelas_total"]
tot_vals = " & ".join(f"\\textbf{{{tot[k]}}}" for k in urut_kelas)
baris_batch.append("    \\midrule")
baris_batch.append(
    f"    \\textbf{{Total Gabungan}} & {tot_vals} & \\textbf{{{muat['total_baris_valid']}}} \\\\"
)

# --- 2. Tabel Skor per Lipatan (dari skor_per_lipatan.csv) ---
baris_skor = []
with (HASIL / "skor_per_lipatan.csv").open("r", encoding="utf-8") as f:
    for row in csv.DictReader(f):
        tahap = "Nested CV" if row["tahap"] == "nested_cv_luar" else "Uji Beku"
        baris_skor.append(
            f"    {row['lipatan']} & {tahap} & {row['latih']} & {row['uji']} & +{row['jarak_bulan']} bln & "
            f"{float(row['macro_f1_baseline']):.4f} & {float(row['bal_acc_baseline']):.4f} & "
            f"{float(row['macro_f1_utama']):.4f} & {float(row['bal_acc_utama']):.4f} \\\\"
        )

OUT_TABEL.write_text(
    "% DIBANGKITKAN OTOMATIS OLEH tools/siapkan_nilai_fase5.py\n"
    "\\newcommand{\\isiTabelBatchDdua}{%\n" + "\n".join(baris_batch) + "\n}\n\n"
    "\\newcommand{\\isiTabelSkorLipatan}{%\n" + "\n".join(baris_skor) + "\n}\n",
    encoding="utf-8",
)

# --- 3. Matriks Kerancuan 6x6 & Metrik Per Kelas ---
lines = [ln.strip() for ln in (HASIL / "matriks_kerancuan.csv").read_text(encoding="utf-8").splitlines() if ln.strip()]
kelas_nama, cm_utama = [], []
mode_utama = False
for ln in lines:
    if ln.startswith("# Matriks Kerancuan Penuh Model Utama"):
        mode_utama = True
        continue
    if ln.startswith("# Matriks Kerancuan Penuh Garis Dasar"):
        break
    if not mode_utama:
        continue
    parts = [p.strip() for p in ln.split(",")]
    if parts[0].startswith("aktual"):
        kelas_nama = parts[1:]
    else:
        cm_utama.append([int(x) for x in parts[1:]])

n_cls = len(cm_utama)
total_sampel = sum(sum(r) for r in cm_utama)
benar_total = sum(cm_utama[i][i] for i in range(n_cls))
akurasi_utama = benar_total / total_sampel if total_sampel else 0.0

per_kelas = []
for i in range(n_cls):
    tp = cm_utama[i][i]
    support = sum(cm_utama[i])
    pred_tot = sum(cm_utama[r][i] for r in range(n_cls))
    prec = tp / pred_tot if pred_tot else 0.0
    rec = tp / support if support else 0.0
    f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
    per_kelas.append((kelas_nama[i], prec, rec, f1, support))

# --- 4. Ringkasan Uji Papan ---
papan_txt = (HASIL / "ringkasan_uji_papan.txt").read_text(encoding="utf-8")
m_acuan = re.search(r"total=(\d+)\s*\|\s*selisih_maks=([0-9.]+)\s*\|\s*selisih_rata=([0-9.]+)\s*\|\s*beda_label=(\d+)", papan_txt)
m_waktu = re.search(r"n=(\d+)\s*\|\s*min=(\d+)us\s*\|\s*median=(\d+)us\s*\|\s*p95=(\d+)us\s*\|\s*maks=(\d+)us\s*\|\s*dingin=(\d+)us", papan_txt)

# --- 5. Ringkasan Replay >= 30 menit ---
r_rows = list(csv.DictReader((HASIL / "replay_hasil.csv").open("r", encoding="utf-8")))
r_inf = len(r_rows)
r_benar = sum(int(r["benar"]) for r in r_rows)
r_akur = (r_benar / r_inf * 100.0) if r_inf else 0.0
r_lats = [int(r["latensi_us"]) for r in r_rows]

raw_bytes = (HASIL / "replay_raw.log").read_bytes()
raw_text = raw_bytes.decode("utf-16-le" if b"\x00" in raw_bytes[:200] else "utf-8", errors="replace")
heaps, rssis, slots, fws = [], [], [], []
for m in re.finditer(r"\[AZURE\]\s+Health\s+#\d+:\s+slot=(\S+)\s+fw=(\S+)\s+heap=(\d+)\s+rssi=(-?\d+)dBm", raw_text):
    slots.append(m.group(1))
    fws.append(m.group(2))
    heaps.append(int(m.group(3)))
    rssis.append(int(m.group(4)))

out = ["% DIBANGKITKAN OTOMATIS OLEH tools/siapkan_nilai_fase5.py"]
out.append(f"\\newcommand{{\\akurasiBekuUtama}}{{{akurasi_utama*100:.2f}}}")
kode_cls = ["Et", "El", "Am", "Ad", "As", "Tl"]
for i, k1 in enumerate(kode_cls):
    for j, k2 in enumerate(kode_cls):
        out.append(f"\\newcommand{{\\cmU{k1}{k2}}}{{{cm_utama[i][j]}}}")
    _, prec, rec, f1, sup = per_kelas[i]
    out.append(f"\\newcommand{{\\pkPrec{k1}}}{{{prec:.4f}}}")
    out.append(f"\\newcommand{{\\pkRec{k1}}}{{{rec:.4f}}}")
    out.append(f"\\newcommand{{\\pkFsat{k1}}}{{{f1:.4f}}}")
    out.append(f"\\newcommand{{\\pkSup{k1}}}{{{sup}}}")

w_p95 = int(m_waktu.group(4))
out.extend([
    f"\\newcommand{{\\papanAcuanTotal}}{{{m_acuan.group(1)}}}",
    f"\\newcommand{{\\papanAcuanMaks}}{{{m_acuan.group(2)}}}",
    f"\\newcommand{{\\papanAcuanRata}}{{{m_acuan.group(3)}}}",
    f"\\newcommand{{\\papanAcuanBeda}}{{{m_acuan.group(4)}}}",
    f"\\newcommand{{\\papanWaktuN}}{{{m_waktu.group(1)}}}",
    f"\\newcommand{{\\papanWaktuMin}}{{{m_waktu.group(2)}}}",
    f"\\newcommand{{\\papanWaktuMed}}{{{m_waktu.group(3)}}}",
    f"\\newcommand{{\\papanWaktuPsembilan}}{{{w_p95}}}",
    f"\\newcommand{{\\papanWaktuPsembilanMs}}{{{w_p95/1000.0:.3f}}}",
    f"\\newcommand{{\\papanWaktuMaks}}{{{m_waktu.group(5)}}}",
    f"\\newcommand{{\\papanWaktuDingin}}{{{m_waktu.group(6)}}}",
    f"\\newcommand{{\\replayTotalInf}}{{{r_inf}}}",
    f"\\newcommand{{\\replayTotalHealth}}{{{len(heaps)}}}",
    f"\\newcommand{{\\replayBenar}}{{{r_benar}}}",
    f"\\newcommand{{\\replayAkurasi}}{{{r_akur:.2f}}}",
    f"\\newcommand{{\\replayLatMin}}{{{min(r_lats)}}}",
    f"\\newcommand{{\\replayLatMed}}{{{median(r_lats):.1f}}}",
    f"\\newcommand{{\\replayLatMaks}}{{{max(r_lats)}}}",
    f"\\newcommand{{\\replayHeap}}{{{f'{min(heaps):,}'.replace(',', '.')}}}",
    f"\\newcommand{{\\replayRssiMin}}{{{min(rssis)}}}",
    f"\\newcommand{{\\replayRssiMaks}}{{{max(rssis)}}}",
    f"\\newcommand{{\\replaySlot}}{{{slots[-1]}}}",
    f"\\newcommand{{\\replayFw}}{{{fws[-1]}}}",
])

OUT_NILAI.write_text("\n".join(out) + "\n", encoding="utf-8")
print(f"Selesai: {OUT_NILAI.name} & {OUT_TABEL.name}")