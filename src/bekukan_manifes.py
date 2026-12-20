import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

ringkasan = json.loads(Path("hasil/ringkasan_muat_D2.json").read_text(encoding="utf-8"))
per_batch = ringkasan["per_batch"]

batch_latih = [1, 2, 3, 4, 5, 6, 7]
batch_uji = [8, 9, 10]

jumlah_latih = sum(per_batch[f"B{b}"]["jumlah_valid"] for b in batch_latih)
jumlah_uji = sum(per_batch[f"B{b}"]["jumlah_valid"] for b in batch_uji)

manifes = {
    "schema_version": "1.0",
    "dataset": "D2",
    "dataset_doi": "10.24432/C5MK6M",
    "protokol": "leave-one-batch-out-maju",
    "batch_latih": batch_latih,
    "batch_uji": batch_uji,
    "jumlah_baris_latih": jumlah_latih,
    "jumlah_baris_uji": jumlah_uji,
    "seed": 20262027,
    "dibekukan_pada": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    "catatan": "Jumlah baris dihitung dari hasil/ringkasan_muat_D2.json; B1-B7 pengembangan/CV arah maju, B8-B10 uji akhir beku."
}

out_json = Path("hasil/manifes_uji.json")
out_json.write_text(json.dumps(manifes, indent=2), encoding="utf-8")

sha = hashlib.sha256(out_json.read_bytes()).hexdigest()
Path("hasil/manifes_uji.json.sha256").write_text(f"{sha}  hasil/manifes_uji.json\n", encoding="utf-8")

print("Manifes dibekukan:", out_json)
print("SHA-256:", sha)