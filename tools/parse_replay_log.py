import csv
import re
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent.parent
log_path = ROOT / "hasil" / "replay_raw.log"
csv_path = ROOT / "hasil" / "replay_hasil.csv"

raw = log_path.read_bytes()
if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
    text = raw.decode("utf-16", errors="replace")
elif b"\x00" in raw[:200]:
    text = raw.decode("utf-16-le", errors="replace")
else:
    text = raw.decode("utf-8", errors="replace")

re_inf = re.compile(
    r"\[AZURE\]\s+Inf\s+#(\d+)\s+\|\s+([^|]+?)\s+\|\s+asli=(\S+)\s+pred=(\S+)\s+\(p=([0-9.]+)\)\s+lat=(\d+)us"
)
re_health = re.compile(
    r"\[AZURE\]\s+Health\s+#(\d+):\s+slot=(\S+)\s+fw=(\S+)\s+heap=(\d+)\s+rssi=(-?\d+)dBm"
)

inf_rows = []
health_rows = []

for line in text.splitlines():
    m_i = re_inf.search(line)
    if m_i:
        inf_rows.append({
            "seq_inf": int(m_i.group(1)),
            "sumber": m_i.group(2).strip(),
            "asli": m_i.group(3),
            "pred": m_i.group(4),
            "prob": float(m_i.group(5)),
            "latensi_us": int(m_i.group(6)),
            "benar": int(m_i.group(3) == m_i.group(4)),
        })
        continue
    m_h = re_health.search(line)
    if m_h:
        health_rows.append({
            "seq_health": int(m_h.group(1)),
            "slot": m_h.group(2),
            "fw": m_h.group(3),
            "heap": int(m_h.group(4)),
            "rssi_dbm": int(m_h.group(5)),
        })

with csv_path.open("w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(
        f,
        fieldnames=["seq_inf", "sumber", "asli", "pred", "prob", "latensi_us", "benar"],
    )
    writer.writeheader()
    writer.writerows(inf_rows)

print(f"Sumber log   : {log_path.name}")
print(f"Tersimpan    : {csv_path}")
print(f"Total Inf    : {len(inf_rows)}")
print(f"Total Health : {len(health_rows)}")
if inf_rows:
    lats = [r["latensi_us"] for r in inf_rows]
    akurasi = sum(r["benar"] for r in inf_rows) / len(inf_rows) * 100
    print(f"Akurasi tepat: {sum(r['benar'] for r in inf_rows)}/{len(inf_rows)} ({akurasi:.2f}%)")
    print(f"Latensi (us) : min={min(lats)}, median={median(lats):.1f}, maks={max(lats)}")
if health_rows:
    heaps = [r["heap"] for r in health_rows]
    rssis = [r["rssi_dbm"] for r in health_rows]
    print(f"Heap (byte)  : min={min(heaps)}, maks={max(heaps)}")
    print(f"RSSI (dBm)   : min={min(rssis)}, maks={max(rssis)}")