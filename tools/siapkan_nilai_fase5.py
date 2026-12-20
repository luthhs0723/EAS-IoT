import csv
import re
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent.parent
HASIL = ROOT / "hasil"
OUT_TEX = ROOT / "dok" / "nilai_fase5.tex"

# --- A. Parse matriks_kerancuan.csv untuk Model Utama (blok pertama) ---
kelas_nama = []
cm_utama = []
cm_path = HASIL / "matriks_kerancuan.csv"
with cm_path.open("r", encoding="utf-8") as f:
    lines = [ln.strip() for ln in f if ln.strip()]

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

# --- B. Parse ringkasan_uji_papan.txt ---
papan_txt = (HASIL / "ringkasan_uji_papan.txt").read_text(encoding="utf-8")
m_acuan = re.search(
    r"total=(\d+)\s*\|\s*selisih_maks=([0-9.]+)\s*\|\s*selisih_rata=([0-9.]+)\s*\|\s*beda_label=(\d+)",
    papan_txt,
)
m_waktu = re.search(
    r"n=(\d+)\s*\|\s*min=(\d+)us\s*\|\s*median=(\d+)us\s*\|\s*p95=(\d+)us\s*\|\s*maks=(\d+)us\s*\|\s*dingin=(\d+)us",
    papan_txt,
)

acuan_total = m_acuan.group(1) if m_acuan else "NA"
acuan_maks = m_acuan.group(2) if m_acuan else "NA"
acuan_rata = m_acuan.group(3) if m_acuan else "NA"
acuan_beda = m_acuan.group(4) if m_acuan else "NA"

w_n = m_waktu.group(1) if m_waktu else "NA"
w_min = m_waktu.group(2) if m_waktu else "NA"
w_med = m_waktu.group(3) if m_waktu else "NA"
w_p95 = m_waktu.group(4) if m_waktu else "NA"
w_maks = m_waktu.group(5) if m_waktu else "NA"
w_dingin = m_waktu.group(6) if m_waktu else "NA"
w_p95_ms = f"{int(w_p95)/1000.0:.3f}" if m_waktu else "NA"

# --- C. Parse replay_hasil.csv & replay_raw.log ---
replay_csv = HASIL / "replay_hasil.csv"
r_rows = list(csv.DictReader(replay_csv.open("r", encoding="utf-8")))
r_inf = len(r_rows)
r_benar = sum(int(r["benar"]) for r in r_rows)
r_akur = (r_benar / r_inf * 100.0) if r_inf else 0.0
r_lats = [int(r["latensi_us"]) for r in r_rows]
r_lat_min = min(r_lats) if r_lats else 0
r_lat_med = f"{median(r_lats):.1f}" if r_lats else "0"
r_lat_maks = max(r_lats) if r_lats else 0

raw_bytes = (HASIL / "replay_raw.log").read_bytes()
raw_text = raw_bytes.decode("utf-16-le" if b"\x00" in raw_bytes[:200] else "utf-8", errors="replace")
heaps, rssis, slots, fws = [], [], [], []
for m in re.finditer(r"\[AZURE\]\s+Health\s+#\d+:\s+slot=(\S+)\s+fw=(\S+)\s+heap=(\d+)\s+rssi=(-?\d+)dBm", raw_text):
    slots.append(m.group(1))
    fws.append(m.group(2))
    heaps.append(int(m.group(3)))
    rssis.append(int(m.group(4)))

r_health = len(heaps)
r_heap = f"{min(heaps):,}".replace(",", ".") if heaps else "NA"
r_rssi_min = min(rssis) if rssis else "NA"
r_rssi_maks = max(rssis) if rssis else "NA"
r_slot = slots[-1] if slots else "NA"
r_fw = fws[-1] if fws else "NA"

# --- D. Tulis dok/nilai_fase5.tex ---
lines_out = ["% DIBANGKITKAN OTOMATIS OLEH tools/siapkan_nilai_fase5.py -- JANGAN DIEDIT MANUAL."]
lines_out.append(f"\\newcommand{{\\akurasiBekuUtama}}{{{akurasi_utama*100:.2f}}}")

# Sel matriks kerancuan 6x6 model utama
kode_cls = ["Et", "El", "Am", "Ad", "As", "Tl"]
for i, k1 in enumerate(kode_cls):
    for j, k2 in enumerate(kode_cls):
        lines_out.append(f"\\newcommand{{\\cmU{k1}{k2}}}{{{cm_utama[i][j]}}}")
    _, prec, rec, f1, sup = per_kelas[i]
    lines_out.append(f"\\newcommand{{\\pkPrec{k1}}}{{{prec:.4f}}}")
    lines_out.append(f"\\newcommand{{\\pkRec{k1}}}{{{rec:.4f}}}")
    lines_out.append(f"\\newcommand{{\\pkFsat{k1}}}{{{f1:.4f}}}")
    lines_out.append(f"\\newcommand{{\\pkSup{k1}}}{{{sup}}}")

lines_out.extend([
    f"\\newcommand{{\\papanAcuanTotal}}{{{acuan_total}}}",
    f"\\newcommand{{\\papanAcuanMaks}}{{{acuan_maks}}}",
    f"\\newcommand{{\\papanAcuanRata}}{{{acuan_rata}}}",
    f"\\newcommand{{\\papanAcuanBeda}}{{{acuan_beda}}}",
    f"\\newcommand{{\\papanWaktuN}}{{{w_n}}}",
    f"\\newcommand{{\\papanWaktuMin}}{{{w_min}}}",
    f"\\newcommand{{\\papanWaktuMed}}{{{w_med}}}",
    f"\\newcommand{{\\papanWaktuPsembilan}}{{{w_p95}}}",
    f"\\newcommand{{\\papanWaktuPsembilanMs}}{{{w_p95_ms}}}",
    f"\\newcommand{{\\papanWaktuMaks}}{{{w_maks}}}",
    f"\\newcommand{{\\papanWaktuDingin}}{{{w_dingin}}}",
    f"\\newcommand{{\\replayTotalInf}}{{{r_inf}}}",
    f"\\newcommand{{\\replayTotalHealth}}{{{r_health}}}",
    f"\\newcommand{{\\replayBenar}}{{{r_benar}}}",
    f"\\newcommand{{\\replayAkurasi}}{{{r_akur:.2f}}}",
    f"\\newcommand{{\\replayLatMin}}{{{r_lat_min}}}",
    f"\\newcommand{{\\replayLatMed}}{{{r_lat_med}}}",
    f"\\newcommand{{\\replayLatMaks}}{{{r_lat_maks}}}",
    f"\\newcommand{{\\replayHeap}}{{{r_heap}}}",
    f"\\newcommand{{\\replayRssiMin}}{{{r_rssi_min}}}",
    f"\\newcommand{{\\replayRssiMaks}}{{{r_rssi_maks}}}",
    f"\\newcommand{{\\replaySlot}}{{{r_slot}}}",
    f"\\newcommand{{\\replayFw}}{{{r_fw}}}",
])

OUT_TEX.write_text("\n".join(lines_out) + "\n", encoding="utf-8")
print(f"Tersimpan: {OUT_TEX} ({len(lines_out)-1} makro)")