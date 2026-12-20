import hashlib
from pathlib import Path

DIREKTORI_RAW = Path("data/raw")
BERKAS_CHECKSUM = Path("data/checksums.sha256")


def hitung_sha256(path_berkas: Path) -> str:
    h = hashlib.sha256()
    with path_berkas.open("rb") as f:
        for potongan in iter(lambda: f.read(65536), b""):
            h.update(potongan)
    return h.hexdigest()


def buat_checksum():
    target = sorted(
        p for p in DIREKTORI_RAW.rglob("*")
        if p.is_file() and p.suffix in {".zip", ".dat"}
    )
    if not target:
        raise FileNotFoundError("Tidak ada berkas .zip atau .dat di folder data/raw/")

    baris = []
    for p in target:
        digest = hitung_sha256(p)
        relatif = p.as_posix()
        baris.append(f"{digest}  {relatif}")
        print(f"[HASH] {digest[:16]}...  {relatif} ({p.stat().st_size} byte)")

    BERKAS_CHECKSUM.write_text("\n".join(baris) + "\n", encoding="utf-8")
    print(f"\nTersimpan ke {BERKAS_CHECKSUM} ({len(baris)} berkas).")


def verifikasi_checksum(putaran: int):
    print(f"\n--- Pemeriksaan ulang ke-{putaran} ---")
    isi = BERKAS_CHECKSUM.read_text(encoding="utf-8").strip().splitlines()
    semua_cocok = True
    for baris in isi:
        hash_lama, path_str = baris.split(None, 1)
        hash_baru = hitung_sha256(Path(path_str))
        status = "COCOK" if hash_lama == hash_baru else "BEDA!"
        if hash_lama != hash_baru:
            semua_cocok = False
        print(f"  [{status}] {path_str}")
    if not semua_cocok:
        raise ValueError("Ada hash yang tidak cocok!")


if __name__ == "__main__":
    buat_checksum()
    verifikasi_checksum(1)
    verifikasi_checksum(2)
    print("\nSUKSES: Seluruh hash cocok pada 2 kali pemeriksaan (T-DAT-01 lulus).")