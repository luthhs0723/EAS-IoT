import subprocess
import sys
from pathlib import Path

if len(sys.argv) < 2:
    print("Pemakaian: python tools/tangkap_uji_offline.py <PORT_COM, mis. COM9>")
    sys.exit(1)

port = sys.argv[1]
baris_acuan = []
baris_waktu = []
ringkasan = []

cmd = ["espflash", "monitor", "-p", port, "--non-interactive"]
print(f"Menjalankan: {' '.join(cmd)} ...")

proc = subprocess.Popen(
    cmd,
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
    text=True,
    encoding="utf-8",
    errors="replace",
)

try:
    assert proc.stdout is not None
    for raw in proc.stdout:
        line = raw.strip()
        if not line:
            continue

        if line.startswith("CSV_ACUAN,"):
            baris_acuan.append(line.removeprefix("CSV_ACUAN,"))
        elif line.startswith("CSV_WAKTU,"):
            baris_waktu.append(line.removeprefix("CSV_WAKTU,"))
        else:
            print(line)
            if line.startswith("[RINGKASAN_") or line.startswith("[MULAI_") or line.startswith("=== ESP32-S3"):
                ringkasan.append(line)

        if "=== SELESAI UJI OFFLINE ===" in line:
            break
finally:
    proc.terminate()
    try:
        proc.wait(timeout=3)
    except subprocess.TimeoutExpired:
        proc.kill()

Path("hasil").mkdir(parents=True, exist_ok=True)
Path("hasil/uji_acuan_papan.csv").write_text("\n".join(baris_acuan) + "\n", encoding="utf-8")
Path("hasil/waktu_inferensi.csv").write_text("\n".join(baris_waktu) + "\n", encoding="utf-8")
Path("hasil/ringkasan_uji_papan.txt").write_text("\n".join(ringkasan) + "\n", encoding="utf-8")

print("\n=== TERSIMPAN ===")
print(f"hasil/uji_acuan_papan.csv : {max(0, len(baris_acuan)-1)} baris data")
print(f"hasil/waktu_inferensi.csv : {max(0, len(baris_waktu)-1)} baris data")
print("hasil/ringkasan_uji_papan.txt tersimpan.")