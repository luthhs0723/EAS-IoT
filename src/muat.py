import json
import math
from collections import Counter, defaultdict
from pathlib import Path

NAMA_GAS = {
    1: "Etanol",
    2: "Etilena",
    3: "Amonia",
    4: "Asetaldehida",
    5: "Aseton",
    6: "Toluena",
}

JUMLAH_FITUR = 128


def muat_d2(direktori_raw: Path, simpan_ringkasan: Path | None = None):
    data = []
    baris_dibaca = 0
    baris_dibuang = 0
    alasan_buang = Counter()

    statistik_batch = {}
    distribusi_kelas_total = Counter()
    rentang_konsentrasi = defaultdict(lambda: [float("inf"), float("-inf")])

    for b in range(1, 11):
        kandidat = list(direktori_raw.rglob(f"batch{b}.dat"))
        if not kandidat:
            raise FileNotFoundError(
                f"Berkas batch{b}.dat tidak ditemukan di {direktori_raw}. "
                "Pastikan arsip D2 sudah diekstrak!"
            )
        berkas = kandidat[0]

        hitung_kelas_batch = Counter()
        baris_batch_valid = 0

        with berkas.open("r", encoding="utf-8") as f:
            for baris in f:
                baris = baris.strip()
                if not baris:
                    baris_dibuang += 1
                    alasan_buang["baris_kosong"] += 1
                    continue

                baris_dibaca += 1
                bagian = baris.split()

                # Bagian pertama berbentuk: "kelas;konsentrasi"
                try:
                    kelas_str, kons_str = bagian[0].split(";")
                    kelas = int(kelas_str)
                    konsentrasi = float(kons_str)
                except ValueError:
                    baris_dibuang += 1
                    alasan_buang["format_label_rusak"] += 1
                    continue

                if kelas not in NAMA_GAS or math.isnan(konsentrasi) or konsentrasi < 0:
                    baris_dibuang += 1
                    alasan_buang["label_atau_konsentrasi_tidak_sah"] += 1
                    continue

                fitur = [0.0] * JUMLAH_FITUR
                fitur_terisi = set()
                fitur_rusak = False

                for token in bagian[1:]:
                    try:
                        idx_str, val_str = token.split(":")
                        idx = int(idx_str)
                        val = float(val_str)
                    except ValueError:
                        fitur_rusak = True
                        break

                    if not (1 <= idx <= JUMLAH_FITUR) or math.isnan(val) or math.isinf(val):
                        fitur_rusak = True
                        break

                    fitur[idx - 1] = val
                    fitur_terisi.add(idx)

                if fitur_rusak or len(fitur_terisi) != JUMLAH_FITUR:
                    baris_dibuang += 1
                    alasan_buang["fitur_tidak_lengkap_atau_nan"] += 1
                    continue

                baris_batch_valid += 1
                hitung_kelas_batch[kelas] += 1
                distribusi_kelas_total[kelas] += 1
                rentang_konsentrasi[kelas][0] = min(rentang_konsentrasi[kelas][0], konsentrasi)
                rentang_konsentrasi[kelas][1] = max(rentang_konsentrasi[kelas][1], konsentrasi)

                data.append({
                    "batch": b,
                    "kelas": kelas,
                    "gas": NAMA_GAS[kelas],
                    "konsentrasi_ppmv": konsentrasi,
                    "fitur": fitur,
                })

        statistik_batch[f"B{b}"] = {
            "berkas": berkas.name,
            "jumlah_valid": baris_batch_valid,
            "per_kelas": {NAMA_GAS[k]: hitung_kelas_batch[k] for k in sorted(NAMA_GAS)},
        }

    ringkasan = {
        "total_baris_dibaca": baris_dibaca,
        "total_baris_valid": len(data),
        "total_baris_dibuang": baris_dibuang,
        "alasan_buang": dict(alasan_buang),
        "distribusi_kelas_total": {NAMA_GAS[k]: distribusi_kelas_total[k] for k in sorted(NAMA_GAS)},
        "rentang_konsentrasi_ppmv": {
            NAMA_GAS[k]: {"min": rentang_konsentrasi[k][0], "max": rentang_konsentrasi[k][1]}
            for k in sorted(NAMA_GAS)
        },
        "per_batch": statistik_batch,
    }

    if simpan_ringkasan is not None:
        simpan_ringkasan.parent.mkdir(parents=True, exist_ok=True)
        simpan_ringkasan.write_text(json.dumps(ringkasan, indent=2), encoding="utf-8")

    return data, ringkasan


if __name__ == "__main__":
    _, ringkasan = muat_d2(
        direktori_raw=Path("data/raw"),
        simpan_ringkasan=Path("hasil/ringkasan_muat_D2.json"),
    )
    print("=== HASIL HITUNGAN D2 ===")
    print(f"Total baris dibaca  : {ringkasan['total_baris_dibaca']}")
    print(f"Total baris valid   : {ringkasan['total_baris_valid']}")
    print(f"Total baris dibuang : {ringkasan['total_baris_dibuang']} {ringkasan['alasan_buang']}")
    print("\nDistribusi Kelas & Rentang Konsentrasi:")
    for gas, jumlah in ringkasan["distribusi_kelas_total"].items():
        r = ringkasan["rentang_konsentrasi_ppmv"][gas]
        print(f"  - {gas:13s}: {jumlah:5d} sampel | {r['min']:.1f} - {r['max']:.1f} ppmv")
    print("\nSebaran per Batch (B1-B10):")
    for b, info in ringkasan["per_batch"].items():
        print(f"  {b:3s} (total {info['jumlah_valid']:4d}): {info['per_kelas']}")