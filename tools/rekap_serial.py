$kodeRekam = @'
import sys
import time
from datetime import datetime
from pathlib import Path
import serial

if len(sys.argv) < 2:
    raise SystemExit("Pemakaian: python tools\\rekam_serial.py T-OTA-01 [COM12]")

nama = sys.argv[1]
port = sys.argv[2] if len(sys.argv) >= 3 else "COM12"
out_path = Path("hasil") / f"ota_status_{nama}.log"
out_path.parent.mkdir(parents=True, exist_ok=True)

print(f"Merekam {port} -> {out_path} (Tekan Ctrl+C untuk berhenti)")
ser = serial.Serial()
ser.port = port
ser.baudrate = 115200
ser.timeout = 0.5
ser.dtr = False
ser.rts = False
ser.open()

try:
    with out_path.open("w", encoding="utf-8") as f:
        while True:
            raw = ser.readline()
            if not raw:
                continue
            teks = raw.decode("utf-8", errors="replace").rstrip("\r\n")
            ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
            baris = f"[{ts}] {teks}"
            print(baris)
            f.write(baris + "\n")
            f.flush()
except KeyboardInterrupt:
    print(f"\nSelesai direkam ke {out_path}")
finally:
    ser.close()
'@
[System.IO.File]::WriteAllText("$PWD\tools\rekam_serial.py", $kodeRekam)