import numpy as np
from sklearn.preprocessing import StandardScaler


def buat_dan_terapkan_scaler(X_latih: np.ndarray, X_lain: list[np.ndarray]):
    """
    Menghitung parameter penskalaan (rata-rata dan simpangan baku)
    HANYA dari X_latih, lalu menerapkannya ke X_latih dan daftar X_lain.
    """
    scaler = StandardScaler()
    X_latih_skala = scaler.fit_transform(X_latih)
    hasil_lain = [scaler.transform(x) for x in X_lain]
    return scaler, X_latih_skala, hasil_lain


def uji_unit_tanpa_kebocoran():
    rng = np.random.default_rng(42)
    X_latih = rng.normal(loc=10.0, scale=2.0, size=(50, 4))
    # Buat data uji dengan nilai ekstrem yang sangat berbeda
    X_uji = rng.normal(loc=1000.0, scale=500.0, size=(50, 4))

    scaler_a, _, _ = buat_dan_terapkan_scaler(X_latih, [X_uji])
    scaler_b, _, _ = buat_dan_terapkan_scaler(X_latih, [])

    assert np.allclose(scaler_a.mean_, scaler_b.mean_), "BOCOR: mean berubah karena data uji!"
    assert np.allclose(scaler_a.scale_, scaler_b.scale_), "BOCOR: scale berubah karena data uji!"
    print("[LULUS T-VAL-03] Parameter penskalaan terbukti hanya bergantung pada lipatan latih.")


if __name__ == "__main__":
    uji_unit_tanpa_kebocoran()