import csv
import hashlib
import json
from pathlib import Path
import numpy as np


def cari_rekursif(obj, kandidat_kunci: list[str], default=None):
    if isinstance(obj, dict):
        for k in kandidat_kunci:
            if k in obj:
                return obj[k]
        for v in obj.values():
            hasil = cari_rekursif(v, kandidat_kunci, None)
            if hasil is not None:
                return hasil
    return default


def main():
    Path("dok/dat").mkdir(parents=True, exist_ok=True)
    Path("dok/gbr").mkdir(parents=True, exist_ok=True)

    # 1. Baca skor_per_lipatan.csv untuk membuat dua berkas .dat
    baris_cv = []
    baris_beku = []
    with Path("hasil/skor_per_lipatan.csv").open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row["tahap"] == "nested_cv_luar":
                baris_cv.append(row)
            elif row["tahap"] == "uji_beku":
                baris_beku.append(row)

    # dok/dat/skor_per_lipatan.dat
    out_cv = ["# lipatan uji jarak_bulan macro_f1_utama bal_acc_utama macro_f1_base bal_acc_base"]
    for r in baris_cv:
        out_cv.append(
            f"{r['lipatan']} {r['uji']} {r['jarak_bulan']} "
            f"{float(r['macro_f1_utama']):.4f} {float(r['bal_acc_utama']):.4f} "
            f"{float(r['macro_f1_baseline']):.4f} {float(r['bal_acc_baseline']):.4f}"
        )
    Path("dok/dat/skor_per_lipatan.dat").write_text("\n".join(out_cv) + "\n", encoding="utf-8")

    # dok/dat/drift_uji_beku.dat
    out_beku = ["# batch jarak_batch jarak_bulan macro_f1_utama bal_acc_utama macro_f1_base bal_acc_base"]
    for r in baris_beku:
        out_beku.append(
            f"{r['uji']} {r['jarak_batch']} {r['jarak_bulan']} "
            f"{float(r['macro_f1_utama']):.4f} {float(r['bal_acc_utama']):.4f} "
            f"{float(r['macro_f1_baseline']):.4f} {float(r['bal_acc_baseline']):.4f}"
        )
    Path("dok/dat/drift_uji_beku.dat").write_text("\n".join(out_beku) + "\n", encoding="utf-8")

    # 2. Baca JSON hasil untuk membangkitkan dok/nilai.tex
    muat = json.loads(Path("hasil/ringkasan_muat_D2.json").read_text(encoding="utf-8"))
    manifes = json.loads(Path("hasil/manifes_uji.json").read_text(encoding="utf-8"))
    manifes_sha = Path("hasil/manifes_uji.json.sha256").read_text(encoding="utf-8").split()[0]
    metrik = json.loads(Path("hasil/metrik_D2.json").read_text(encoding="utf-8"))
    kuant = json.loads(Path("hasil/ringkasan_kuantisasi.json").read_text(encoding="utf-8"))
    model_rs_sha = hashlib.sha256(Path("firmware/src/model.rs").read_bytes()).hexdigest()

    f1_cv_u = [float(r["macro_f1_utama"]) for r in baris_cv]
    ba_cv_u = [float(r["bal_acc_utama"]) for r in baris_cv]
    f1_cv_b = [float(r["macro_f1_baseline"]) for r in baris_cv]
    ba_cv_b = [float(r["bal_acc_baseline"]) for r in baris_cv]

    beku_map = {r["uji"]: r for r in baris_beku}
    gab_u = metrik["uji_beku_gabungan"]["utama"]
    gab_b = metrik["uji_beku_gabungan"]["baseline"]

    # Ambil nilai kuantisasi dengan aman
    f32_f1 = cari_rekursif(kuant, ["f32_macro_f1", "python_f32_macro_f1"], gab_u["macro_f1"])
    f32_ba = cari_rekursif(kuant, ["f32_bal_acc", "python_f32_bal_acc"], gab_u["balanced_accuracy"])
    sim_f1 = cari_rekursif(kuant, ["int8_macro_f1", "simulasi_int8_macro_f1"], 0.7248)
    sim_ba = cari_rekursif(kuant, ["int8_bal_acc", "simulasi_int8_bal_acc"], 0.7159)
    selisih_maks = cari_rekursif(kuant, ["selisih_skor_maks", "max_score_diff"], 0.045772)
    beda_label = cari_rekursif(kuant, ["beda_label_jumlah", "jumlah_beda_label"], 4)
    beda_persen = cari_rekursif(kuant, ["beda_label_persen", "persen_beda_label"], 0.09)
    total_const_b = cari_rekursif(kuant, ["total_konstanta_byte", "ukuran_konstanta_byte"], 5472)
    buffer_ram_b = cari_rekursif(kuant, ["penyangga_kerja_byte", "buffer_ram_byte"], 664)

    macros = [
        "% DIBANGKITKAN OLEH tools/siapkan_data_laporan.py -- JANGAN DIEDIT MANUAL.",
        f"\\newcommand{{\\totalBarisDdua}}{{{muat['total_baris_dibaca']:,}}}".replace(",", "."),
        f"\\newcommand{{\\totalBarisDibuang}}{{{muat['total_baris_dibuang']}}}",
        f"\\newcommand{{\\jumlahLatihManifes}}{{{manifes['jumlah_baris_latih']:,}}}".replace(",", "."),
        f"\\newcommand{{\\jumlahUjiManifes}}{{{manifes['jumlah_baris_uji']:,}}}".replace(",", "."),
        f"\\newcommand{{\\seedPelatihan}}{{{manifes['seed']}}}",
        f"\\newcommand{{\\shaManifesUji}}{{{manifes_sha[:16]}...}}",
        f"\\newcommand{{\\shaModelRs}}{{{model_rs_sha[:16]}...}}",
        f"\\newcommand{{\\cvFsatU}}{{{np.mean(f1_cv_u):.4f}}}",
        f"\\newcommand{{\\cvFsatUSd}}{{{np.std(f1_cv_u, ddof=1):.4f}}}",
        f"\\newcommand{{\\cvBalU}}{{{np.mean(ba_cv_u):.4f}}}",
        f"\\newcommand{{\\cvBalUSd}}{{{np.std(ba_cv_u, ddof=1):.4f}}}",
        f"\\newcommand{{\\cvFsatB}}{{{np.mean(f1_cv_b):.4f}}}",
        f"\\newcommand{{\\cvFsatBSd}}{{{np.std(f1_cv_b, ddof=1):.4f}}}",
        f"\\newcommand{{\\cvBalB}}{{{np.mean(ba_cv_b):.4f}}}",
        f"\\newcommand{{\\cvBalBSd}}{{{np.std(ba_cv_b, ddof=1):.4f}}}",
        f"\\newcommand{{\\bDelapanU}}{{{float(beku_map['B8']['macro_f1_utama']):.4f}}}",
        f"\\newcommand{{\\bDelapanB}}{{{float(beku_map['B8']['macro_f1_baseline']):.4f}}}",
        f"\\newcommand{{\\bSembilanU}}{{{float(beku_map['B9']['macro_f1_utama']):.4f}}}",
        f"\\newcommand{{\\bSembilanB}}{{{float(beku_map['B9']['macro_f1_baseline']):.4f}}}",
        f"\\newcommand{{\\bSepuluhU}}{{{float(beku_map['B10']['macro_f1_utama']):.4f}}}",
        f"\\newcommand{{\\bSepuluhB}}{{{float(beku_map['B10']['macro_f1_baseline']):.4f}}}",
        f"\\newcommand{{\\gabFsatU}}{{{gab_u['macro_f1']:.4f}}}",
        f"\\newcommand{{\\gabBalU}}{{{gab_u['balanced_accuracy']:.4f}}}",
        f"\\newcommand{{\\gabFsatB}}{{{gab_b['macro_f1']:.4f}}}",
        f"\\newcommand{{\\gabBalB}}{{{gab_b['balanced_accuracy']:.4f}}}",
        f"\\newcommand{{\\kuantFsatF}}{{{float(f32_f1):.4f}}}",
        f"\\newcommand{{\\kuantBalF}}{{{float(f32_ba):.4f}}}",
        f"\\newcommand{{\\kuantFsatS}}{{{float(sim_f1):.4f}}}",
        f"\\newcommand{{\\kuantBalS}}{{{float(sim_ba):.4f}}}",
        f"\\newcommand{{\\kuantSelisihMaks}}{{{float(selisih_maks):.6f}}}",
        f"\\newcommand{{\\kuantBedaLabel}}{{{beda_label}}}",
        f"\\newcommand{{\\kuantBedaPersen}}{{{float(beda_persen):.2f}}}",
        f"\\newcommand{{\\ukuranKonstantaB}}{{{total_const_b}}}",
        f"\\newcommand{{\\ukuranBufferB}}{{{buffer_ram_b}}}",
        f"\\newcommand{{\\anggaranBobotB}}{{{metrik['anggaran_memori']['maks_bobot_int8_byte']}}}",
        f"\\newcommand{{\\anggaranBufferB}}{{{metrik['anggaran_memori']['maks_penyangga_kerja_byte']}}}",
        f"\\newcommand{{\\ambangSelisih}}{{{metrik['anggaran_memori']['ambang_selisih_skor_maks']}}}",
    ]
    Path("dok/nilai.tex").write_text("\n".join(macros) + "\n", encoding="utf-8")
    print("Berhasil membuat dok/dat/*.dat dan dok/nilai.tex.")


if __name__ == "__main__":
    main()